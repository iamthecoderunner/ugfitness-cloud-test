"""Read-only catalog checks and transactional index migration for the release."""

import ast
from dataclasses import dataclass
from pathlib import Path
import re

from psycopg import sql

ROOT = Path(__file__).resolve().parent
MIGRATION = ROOT / "migrations" / "001_operational_indexes.sql"
UNIQUENESS = {
    "users": "username",
    "members": "member_code",
    "rfid_credentials": "uid",
    "iot_nodes": "node_code",
    "system_settings": "key",
}


class ReleaseError(Exception):
    pass


@dataclass(frozen=True)
class Index:
    table: str
    columns: tuple[str, ...]
    predicate: str = ""
    unique: bool = True
    method: str = "btree"
    valid: bool = True


@dataclass(frozen=True)
class DatabaseReport:
    version: int
    active_admins: int
    inverted_memberships: int
    unrecognized_active_uids: int
    unapplied_indexes: tuple[str, ...]


def declared_columns():
    source = ast.parse((ROOT / "init_schema.py").read_text())
    tables = {}
    for node in ast.walk(source):
        if not isinstance(node, ast.Constant) or not isinstance(node.value, str):
            continue
        table = re.match(r"\s*CREATE TABLE IF NOT EXISTS (\w+) \(", node.value)
        if table is None:
            continue
        columns = re.findall(
            r"^\s*(\w+) (BIGSERIAL|BIGINT|VARCHAR\(\d+\)|TEXT|DATE\b|BOOLEAN|TIMESTAMPTZ|NUMERIC\(\d+,\d+\))",
            node.value, re.M,
        )
        tables[table[1]] = {
            name: kind.lower().replace("bigserial", "bigint").replace("varchar", "character varying")
            .replace("timestamptz", "timestamp with time zone")
            for name, kind in columns
        }
    if not tables or any(not columns for columns in tables.values()):
        raise ReleaseError("Could not read the checked-in database schema.")
    return tables


def predicate_key(predicate):
    parts = re.split(r"('(?:''|[^'])*')", predicate or "")
    return "".join(
        part if index % 2 else re.sub(
            r"[()\s]", "", part.lower().replace("::text", "").replace("::character varying", "")
        )
        for index, part in enumerate(parts)
    )


def declared_indexes():
    text = MIGRATION.read_text()
    pattern = r"CREATE (UNIQUE )?INDEX IF NOT EXISTS (\w+) ON (\w+)\(([^)]+)\)(?: WHERE ([^;]+))?;"
    indexes = {
        name: Index(table, tuple(key.strip() for key in columns.split(",")), predicate_key(predicate), bool(unique))
        for unique, name, table, columns, predicate in re.findall(pattern, " ".join(text.split()))
    }
    if not indexes or len(indexes) != text.count(";"):
        raise ReleaseError("Could not read the reviewed index-only migration.")
    return indexes


def table_indexes(conn, schema):
    rows = conn.execute("""
        SELECT idx.relname, tbl.relname, ARRAY(
            SELECT pg_get_indexdef(i.indexrelid, key, true) ||
                CASE i.indoption[key-1] & 3
                    WHEN 1 THEN ' DESC NULLS LAST'
                    WHEN 2 THEN ' NULLS FIRST'
                    WHEN 3 THEN ' DESC'
                    ELSE ''
                END
            FROM generate_series(1, i.indnkeyatts) AS key ORDER BY key
        ), pg_get_expr(i.indpred, i.indrelid), i.indisunique, am.amname,
        i.indisvalid AND i.indisready AND i.indislive AND (i.indimmediate OR NOT i.indisunique)
        FROM pg_index i
        JOIN pg_class idx ON idx.oid=i.indexrelid
        JOIN pg_class tbl ON tbl.oid=i.indrelid
        JOIN pg_namespace n ON n.oid=idx.relnamespace
        JOIN pg_am am ON am.oid=idx.relam
        WHERE n.nspname=%s;
        """, (schema,)).fetchall()
    return {
        name: Index(table, tuple(columns), predicate_key(predicate), unique, method, valid)
        for name, table, columns, predicate, unique, method, valid in rows
    }


def check_database(conn, database, schema="public", *, require_migration=False):
    current_db, current_schema, version = conn.execute("""
        SELECT current_database(), current_schema(), current_setting('server_version_num')::integer;
        """).fetchone()
    if (current_db, current_schema) != (database, schema):
        raise ReleaseError("The connected database or schema differs from the selected target.")
    if version < 140000:
        raise ReleaseError("The candidate requires PostgreSQL 14 or newer.")

    tables = declared_columns()
    rows = conn.execute("""
        SELECT c.relname, a.attname, format_type(a.atttypid, a.atttypmod)
        FROM pg_attribute a
        JOIN pg_class c ON c.oid=a.attrelid
        JOIN pg_namespace n ON n.oid=c.relnamespace
        WHERE n.nspname=%s AND a.attnum>0 AND NOT a.attisdropped;
        """, (schema,)).fetchall()
    columns = {(table, name): kind for table, name, kind in rows}
    for table, expected in tables.items():
        for name, kind in expected.items():
            if columns.get((table, name)) != kind:
                raise ReleaseError(f"Schema mismatch for {table}.{name}.")

    actual_indexes = table_indexes(conn, schema)
    for table, column in UNIQUENESS.items():
        if Index(table, (column,)) not in actual_indexes.values():
            raise ReleaseError(f"Missing usable unique index for {table}.{column}.")
    for owner in ("member", "walkin"):
        column = owner + "_id"
        expected = Index("visits", (column,), predicate_key(f"visit_status = 'OPEN' AND {column} IS NOT NULL"))
        if expected not in actual_indexes.values():
            raise ReleaseError(f"Missing usable open-visit uniqueness for {column}.")

    missing = []
    for name, index in declared_indexes().items():
        if name not in actual_indexes:
            missing.append(name)
        elif actual_indexes[name] != index:
            raise ReleaseError(f"Existing index {name} differs from the reviewed migration.")
    if require_migration and missing:
        raise ReleaseError("Run the confirmed index migration before deploying.")

    duplicate_members, duplicate_walkins, ambiguous_uids, inverted, unrecognized = conn.execute("""
        SELECT
          (SELECT count(*) FROM (
              SELECT member_id FROM rfid_credentials
              WHERE card_type='PERMANENT' AND status='ACTIVE' AND member_id IS NOT NULL
              GROUP BY member_id HAVING count(*) > 1
          ) duplicates),
          (SELECT count(*) FROM (
              SELECT assigned_walkin_id FROM rfid_credentials
              WHERE card_type='TEMPORARY' AND status='ASSIGNED' AND assigned_walkin_id IS NOT NULL
              GROUP BY assigned_walkin_id HAVING count(*) > 1
          ) duplicates),
          (SELECT count(*) FROM (
              SELECT replace(uid, ':', '') FROM rfid_credentials
              WHERE replace(uid, ':', '') ~ '^([0-9A-F]{8}|[0-9A-F]{14}|[0-9A-F]{20})$'
              GROUP BY 1 HAVING count(*) > 1
          ) aliases),
          (SELECT count(*) FROM members WHERE membership_start > membership_end),
          (SELECT count(*) FROM rfid_credentials
           WHERE status IN ('ACTIVE','AVAILABLE','ASSIGNED')
             AND uid !~ '^([0-9A-F]{8}|[0-9A-F]{14}|[0-9A-F]{20}|[0-9A-F]{2}((:[0-9A-F]{2}){3}|(:[0-9A-F]{2}){6}|(:[0-9A-F]{2}){9}))$');
        """).fetchone()
    if duplicate_members or duplicate_walkins or ambiguous_uids:
        raise ReleaseError(
            f"RFID conflicts require review. Duplicate member assignments {duplicate_members}, "
            f"duplicate walk-in assignments {duplicate_walkins}, ambiguous UIDs {ambiguous_uids}."
        )

    nodes = set(conn.execute("SELECT node_code,node_type FROM iot_nodes WHERE enabled").fetchall())
    if not {("RFID-01", "RFID"), ("COMFORT-01", "COMFORT")} <= nodes:
        raise ReleaseError("The expected enabled RFID and comfort nodes are missing.")
    bands = dict(conn.execute(
        "SELECT key,value FROM system_settings WHERE key IN ('crowd_low_max','crowd_moderate_max')"
    ).fetchall())
    try:
        valid_bands = 0 <= int(bands.get("crowd_low_max", 5)) < int(bands.get("crowd_moderate_max", 10))
    except ValueError:
        valid_bands = False
    if not valid_bands:
        raise ReleaseError("Crowd thresholds are invalid.")
    admins = conn.execute("SELECT count(*) FROM users WHERE role='ADMIN' AND active").fetchone()[0]
    return DatabaseReport(version, admins, inverted, unrecognized, tuple(missing))


def apply_migration(conn, database, schema="public"):
    with conn.transaction():
        conn.execute("SET LOCAL lock_timeout = '5s'")
        conn.execute("SET LOCAL statement_timeout = '120s'")
        conn.execute(sql.SQL("LOCK TABLE {}.rfid_credentials IN SHARE MODE").format(sql.Identifier(schema)))
        report = check_database(conn, database, schema)
        if report.unapplied_indexes:
            conn.execute(MIGRATION.read_text())
        return check_database(conn, database, schema, require_migration=True)
