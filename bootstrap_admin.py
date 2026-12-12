"""Initialize a named administrator on an authorized, initialized database."""

import getpass
import os
import sys

import psycopg
from dotenv import load_dotenv
from werkzeug.security import generate_password_hash

from recover_admin import RecoveryError, private_password


def get_connection():
    return psycopg.connect(
        host=os.environ["DBHOST"],
        dbname=os.environ.get("DBNAME", "postgres"),
        user=os.environ["DBUSER"],
        password=os.environ["DBPASSWORD"],
        sslmode=os.environ.get("SSLMODE", "require"),
        connect_timeout=5,
    )


def main():
    if not sys.stdin.isatty() or not sys.stderr.isatty():
        raise SystemExit("Run administrator setup in a private terminal.")
    load_dotenv()
    try:
        username = input("Administrator username: ").strip()
        full_name = input("Administrator full name: ").strip()
        if not 1 <= len(username) <= 80 or not 1 <= len(full_name) <= 150:
            raise RecoveryError("Enter a username and full name within their allowed lengths.")
        password_hash = generate_password_hash(private_password())
        with get_connection() as conn:
            account = conn.execute(
                """
                INSERT INTO users (username, password_hash, full_name, role, active)
                VALUES (%s, %s, %s, 'ADMIN', TRUE)
                ON CONFLICT (username) DO NOTHING
                RETURNING id;
                """,
                (username, password_hash, full_name),
            ).fetchone()
            if not account:
                raise RecoveryError("That username exists. Use the authorized recovery tool for an active administrator.")
    except RecoveryError as exc:
        raise SystemExit(str(exc)) from None
    except (EOFError, KeyboardInterrupt, getpass.GetPassWarning):
        raise SystemExit("Administrator setup canceled.") from None
    except (KeyError, psycopg.Error):
        raise SystemExit("Administrator setup failed. Check the authorized database configuration.") from None
    print("Administrator account created.")


if __name__ == "__main__":
    main()
