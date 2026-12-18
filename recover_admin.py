"""Reset the password of an existing active administrator from a private terminal."""

import argparse
import getpass
import os
from pathlib import Path
import sys
import warnings

import psycopg
from dotenv import dotenv_values
from werkzeug.security import check_password_hash, generate_password_hash


class RecoveryError(Exception):
    pass


def private_database_values(path):
    try:
        if not path.is_file():
            raise RecoveryError("Select the approved private database .env file.")
        values = dotenv_values(path, interpolate=False)
    except (OSError, UnicodeError):
        raise RecoveryError("Could not read the approved private database .env file.") from None
    if not values.get("DBUSER") or not values.get("DBPASSWORD"):
        raise RecoveryError("The private database .env must contain DBUSER and DBPASSWORD.")
    return {key: values[key] for key in ("DBHOST", "DBNAME", "DBPORT", "DBUSER", "DBPASSWORD") if key in values}


def connection_settings(host, database, port, env):
    target = (env.get("DBHOST"), env.get("DBNAME"), env.get("DBPORT", "5432"))
    if target != (host, database, str(port)) or env.get("PGHOSTADDR") or env.get("PGSERVICE"):
        raise RecoveryError("The selected host, database, and port must match the configured target.")
    if not host or "," in host or not database or not 1 <= port <= 65535:
        raise RecoveryError("Specify a single database host and a valid port.")
    user = env.get("DBUSER") or env.get("PGUSER")
    if not user:
        raise RecoveryError("Configure DBUSER or PGUSER privately for the authorized database login.")

    settings = {
        "host": host,
        "dbname": database,
        "port": port,
        "user": user,
        "sslmode": "verify-full",
        "sslrootcert": env.get("PGSSLROOTCERT", "system"),
        "gssencmode": "disable",
        "connect_timeout": 5,
    }
    if env.get("DBPASSWORD"):
        settings["password"] = env["DBPASSWORD"]
    if host.startswith("/") or host in {"127.0.0.1", "::1", "localhost"}:
        if env.get("SSLMODE") == "disable":
            settings["sslmode"] = "disable"
            del settings["sslrootcert"]
    return settings


def find_admin(conn, username):
    row = conn.execute(
        "SELECT id, role, active, xmin::text FROM users WHERE username=%s;",
        (username,),
    ).fetchone()
    if not row or row[1] != "ADMIN" or not row[2]:
        raise RecoveryError("Recovery requires an existing active administrator with that exact username.")
    return row[0], row[3]


def private_password():
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        password = getpass.getpass("New administrator password: ")
        confirmation = getpass.getpass("Confirm new password: ")
    if password != confirmation:
        raise RecoveryError("Passwords do not match.")
    if not 15 <= len(password) <= 1024 or not password.strip():
        raise RecoveryError("Use a password of 15 to 1024 characters.")
    return password


def reset_password(conn, username, account_id, row_version, password):
    password_hash = generate_password_hash(password)
    with conn.transaction():
        row = conn.execute(
            """
            SELECT password_hash FROM users
            WHERE id=%s AND username=%s AND role='ADMIN' AND active AND xmin::text=%s
            FOR UPDATE;
            """,
            (account_id, username, row_version),
        ).fetchone()
        if not row:
            raise RecoveryError("The administrator changed during recovery. Confirm the account again.")
        if check_password_hash(row[0], password):
            raise RecoveryError("Enter a different password from the current one.")
        conn.execute(
            "UPDATE users SET password_hash=%s, updated_at=clock_timestamp() WHERE id=%s;",
            (password_hash, account_id),
        )
        conn.execute(
            """
            INSERT INTO audit_logs (action, entity_type, entity_id, details)
            VALUES ('ADMIN_PASSWORD_RECOVERY', 'user', %s, 'Database login: ' || session_user);
            """,
            (account_id,),
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", required=True, help="Exact DBHOST used by the intended application")
    parser.add_argument("--database", required=True, help="Exact DBNAME used by the intended application")
    parser.add_argument("--port", type=int, default=5432)
    parser.add_argument("--username", required=True, help="Exact existing administrator username")
    parser.add_argument("--database-env", type=Path, help="Approved private database .env file")
    args = parser.parse_args()
    if not sys.stdin.isatty() or not sys.stderr.isatty():
        raise SystemExit("Run recovery interactively in a private terminal.")
    if not 1 <= len(args.username) <= 80 or "\0" in args.username:
        raise SystemExit("Specify a valid existing administrator username.")

    try:
        env = os.environ
        if args.database_env is not None:
            env = {**os.environ, **private_database_values(args.database_env)}
        settings = connection_settings(args.host, args.database, args.port, env)
        with psycopg.connect(**settings, autocommit=True) as conn:
            account_id, row_version = find_admin(conn, args.username)
            confirmation = f"RESET {args.host}:{args.port}/{args.database} #{account_id}"
            print(f"Administrator {args.username!r} (ID {account_id})")
            if input(f"Type {confirmation!r} to continue: ") != confirmation:
                raise RecoveryError("Recovery confirmation did not match.")
            reset_password(conn, args.username, account_id, row_version, private_password())
    except RecoveryError as exc:
        raise SystemExit(str(exc)) from None
    except (EOFError, KeyboardInterrupt, getpass.GetPassWarning):
        raise SystemExit("Recovery canceled. A private terminal is required.") from None
    except psycopg.Error:
        raise SystemExit("Recovery could not finish. Verify the database target, permissions and audit schema.") from None

    print(f"Password reset recorded for administrator ID {account_id}. Sign in with the new password.")


if __name__ == "__main__":
    main()
