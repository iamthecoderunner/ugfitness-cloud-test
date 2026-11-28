import getpass
import os
import psycopg
from dotenv import load_dotenv
from werkzeug.security import generate_password_hash

load_dotenv()

def get_connection():
    return psycopg.connect(
        host=os.environ["DBHOST"],
        dbname=os.environ.get("DBNAME", "postgres"),
        user=os.environ["DBUSER"],
        password=os.environ["DBPASSWORD"],
        sslmode=os.environ.get("SSLMODE", "require"),
    )

username = input("Admin username: ").strip()
full_name = input("Admin full name: ").strip()
password = getpass.getpass("Admin password: ")
confirm = getpass.getpass("Confirm password: ")

if not username or not full_name or not password:
    raise SystemExit("All fields are required.")
if password != confirm:
    raise SystemExit("Passwords do not match.")
if len(password) < 10:
    raise SystemExit("Use at least 10 characters.")

password_hash = generate_password_hash(password)

with get_connection() as conn:
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO users (username,password_hash,full_name,role,active)
            VALUES (%s,%s,%s,'ADMIN',TRUE)
            ON CONFLICT (username) DO NOTHING
            RETURNING id;
            """,
            (username, password_hash, full_name),
        )

        if cur.fetchone() is None:
            raise SystemExit("Username already exists. Choose a new administrator username.")

print("Admin account ready.")
