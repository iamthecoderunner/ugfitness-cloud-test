from pathlib import Path

import psycopg

from tests.postgres_fixture import PostgreSQLTest


MIGRATION = Path(__file__).resolve().parents[1] / "migrations" / "001_operational_indexes.sql"
LOGIN_MIGRATION = MIGRATION.with_name("002_login_failures.sql")


class MigrationTests(PostgreSQLTest):
    def test_login_migration_preserves_accounts_and_is_required_for_readiness(self):
        self.user("legacy-staff", "STAFF")
        with self.connect() as conn:
            original = conn.execute("SELECT * FROM users;").fetchall()
            conn.execute("DROP TABLE login_failures;")
        self.assertEqual(self.request("GET", "/api/ready").status_code, 503)
        with self.assertRaises(psycopg.errors.DivisionByZero), self.connect() as conn:
            conn.execute(LOGIN_MIGRATION.read_text())
            conn.execute("SELECT 1/0;")
        with self.connect() as conn:
            self.assertIsNone(conn.execute("SELECT to_regclass('login_failures');").fetchone()[0])
            conn.execute(LOGIN_MIGRATION.read_text())
            conn.execute(LOGIN_MIGRATION.read_text())
            self.assertEqual(conn.execute("SELECT * FROM users;").fetchall(), original)
            self.assertIsNotNone(conn.execute("SELECT to_regclass('ix_login_failures_expiry');").fetchone()[0])
        self.assertEqual(self.request("GET", "/api/ready").status_code, 200)
        self.assertEqual(self.login("legacy-staff").status_code, 200)

    def test_additive_indexes_keep_existing_cards_and_visits(self):
        with self.connect() as conn:
            conn.execute("DROP INDEX uq_active_permanent_member_card, uq_assigned_temp_walkin_card")
            member_id = conn.execute(
                "INSERT INTO members (member_code, full_name) VALUES ('LEGACY', 'Synthetic') RETURNING id"
            ).fetchone()[0]
            card_id = conn.execute(
                """INSERT INTO rfid_credentials (uid, card_type, status, member_id)
                VALUES ('FA:00:00:01','PERMANENT','ACTIVE',%s) RETURNING id""", (member_id,),
            ).fetchone()[0]
            conn.execute("INSERT INTO visits (member_id, credential_id) VALUES (%s,%s)", (member_id, card_id))
            original = conn.execute("SELECT * FROM visits").fetchall()
            conn.execute(MIGRATION.read_text())
            conn.execute(MIGRATION.read_text())
            self.assertEqual(conn.execute("SELECT * FROM visits").fetchall(), original)
            self.assertEqual(conn.execute("SELECT id, uid, member_id FROM rfid_credentials").fetchone(),
                             (card_id, "FA:00:00:01", member_id))

    def test_legacy_duplicate_assignments_fail_migration_without_removing_rows(self):
        with self.connect() as conn:
            conn.execute("DROP INDEX uq_active_permanent_member_card")
            member_id = conn.execute(
                "INSERT INTO members (member_code, full_name) VALUES ('LEGACY', 'Synthetic') RETURNING id"
            ).fetchone()[0]
            for uid in ("FA:00:00:01", "FA:00:00:02"):
                conn.execute(
                    """INSERT INTO rfid_credentials (uid, card_type, status, member_id)
                    VALUES (%s,'PERMANENT','ACTIVE',%s)""", (uid, member_id),
                )
        with self.assertRaises(psycopg.errors.UniqueViolation), self.connect() as conn:
            conn.execute(MIGRATION.read_text())
        with self.connect() as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM rfid_credentials").fetchone()[0], 2)
            self.assertIsNone(conn.execute("SELECT to_regclass('uq_active_permanent_member_card')").fetchone()[0])
