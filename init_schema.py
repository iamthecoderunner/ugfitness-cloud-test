import os
from pathlib import Path
import psycopg
from dotenv import load_dotenv

load_dotenv()

def get_connection():
    return psycopg.connect(
        host=os.environ["DBHOST"],
        dbname=os.environ.get("DBNAME", "postgres"),
        user=os.environ["DBUSER"],
        password=os.environ["DBPASSWORD"],
        sslmode=os.environ.get("SSLMODE", "require"),
    )

def initialize_schema(conn):
    with conn.cursor() as cur:
        cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id BIGSERIAL PRIMARY KEY,
            username VARCHAR(80) UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            full_name VARCHAR(150) NOT NULL,
            role VARCHAR(30) NOT NULL CHECK (role IN ('ADMIN','MANAGEMENT','STAFF')),
            active BOOLEAN NOT NULL DEFAULT TRUE,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        """)

        cur.execute("""
        CREATE TABLE IF NOT EXISTS members (
            id BIGSERIAL PRIMARY KEY,
            member_code VARCHAR(50) UNIQUE NOT NULL,
            full_name VARCHAR(150) NOT NULL,
            membership_start DATE,
            membership_end DATE,
            account_status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE'
                CHECK (account_status IN ('ACTIVE','INACTIVE')),
            contact_number VARCHAR(30),
            notes TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        """)

        cur.execute("""
        CREATE TABLE IF NOT EXISTS walkins (
            id BIGSERIAL PRIMARY KEY,
            full_name VARCHAR(150) NOT NULL,
            contact_number VARCHAR(30),
            notes TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        """)

        cur.execute("""
        CREATE TABLE IF NOT EXISTS rfid_credentials (
            id BIGSERIAL PRIMARY KEY,
            uid VARCHAR(50) UNIQUE NOT NULL,
            card_type VARCHAR(20) NOT NULL CHECK (card_type IN ('PERMANENT','TEMPORARY')),
            status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE'
                CHECK (status IN ('ACTIVE','AVAILABLE','ASSIGNED','INACTIVE')),
            member_id BIGINT REFERENCES members(id) ON DELETE SET NULL,
            assigned_walkin_id BIGINT REFERENCES walkins(id) ON DELETE SET NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        """)

        cur.execute("""
        CREATE TABLE IF NOT EXISTS iot_nodes (
            id BIGSERIAL PRIMARY KEY,
            node_code VARCHAR(50) UNIQUE NOT NULL,
            node_type VARCHAR(30) NOT NULL CHECK (node_type IN ('RFID','COMFORT')),
            location VARCHAR(150),
            firmware_version VARCHAR(50),
            enabled BOOLEAN NOT NULL DEFAULT TRUE,
            last_seen_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        """)

        cur.execute("""
        CREATE TABLE IF NOT EXISTS visits (
            id BIGSERIAL PRIMARY KEY,
            member_id BIGINT REFERENCES members(id) ON DELETE SET NULL,
            walkin_id BIGINT REFERENCES walkins(id) ON DELETE SET NULL,
            credential_id BIGINT REFERENCES rfid_credentials(id) ON DELETE SET NULL,
            check_in_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            check_out_at TIMESTAMPTZ,
            visit_status VARCHAR(20) NOT NULL DEFAULT 'OPEN'
                CHECK (visit_status IN ('OPEN','CLOSED')),
            entry_method VARCHAR(20) NOT NULL DEFAULT 'RFID'
                CHECK (entry_method IN ('RFID','MANUAL')),
            exit_method VARCHAR(20)
                CHECK (exit_method IS NULL OR exit_method IN ('RFID','MANUAL')),
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            CHECK (
                (member_id IS NOT NULL AND walkin_id IS NULL)
                OR
                (member_id IS NULL AND walkin_id IS NOT NULL)
            )
        );
        """)

        cur.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS uq_open_visit_member
        ON visits(member_id)
        WHERE visit_status='OPEN' AND member_id IS NOT NULL;
        """)

        cur.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS uq_open_visit_walkin
        ON visits(walkin_id)
        WHERE visit_status='OPEN' AND walkin_id IS NOT NULL;
        """)

        cur.execute("""
        CREATE TABLE IF NOT EXISTS rfid_scan_events (
            id BIGSERIAL PRIMARY KEY,
            node_id BIGINT REFERENCES iot_nodes(id) ON DELETE SET NULL,
            uid VARCHAR(50) NOT NULL,
            result_code VARCHAR(50) NOT NULL,
            message TEXT,
            scanned_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        """)

        cur.execute("""
        CREATE TABLE IF NOT EXISTS comfort_readings (
            id BIGSERIAL PRIMARY KEY,
            node_id BIGINT REFERENCES iot_nodes(id) ON DELETE SET NULL,
            temperature_c NUMERIC(6,2) NOT NULL,
            humidity_percent NUMERIC(6,2) NOT NULL
                CHECK (humidity_percent >= 0 AND humidity_percent <= 100),
            recorded_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        """)

        cur.execute("""
        CREATE TABLE IF NOT EXISTS visit_corrections (
            id BIGSERIAL PRIMARY KEY,
            visit_id BIGINT REFERENCES visits(id) ON DELETE SET NULL,
            user_id BIGINT REFERENCES users(id) ON DELETE SET NULL,
            action VARCHAR(50) NOT NULL,
            reason TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        """)

        cur.execute("""
        CREATE TABLE IF NOT EXISTS alerts (
            id BIGSERIAL PRIMARY KEY,
            alert_type VARCHAR(50) NOT NULL,
            severity VARCHAR(20) NOT NULL DEFAULT 'INFO'
                CHECK (severity IN ('INFO','WARNING','CRITICAL')),
            message TEXT NOT NULL,
            acknowledged BOOLEAN NOT NULL DEFAULT FALSE,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            acknowledged_at TIMESTAMPTZ
        );
        """)

        cur.execute("""
        CREATE TABLE IF NOT EXISTS audit_logs (
            id BIGSERIAL PRIMARY KEY,
            user_id BIGINT REFERENCES users(id) ON DELETE SET NULL,
            action VARCHAR(100) NOT NULL,
            entity_type VARCHAR(50),
            entity_id BIGINT,
            details TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        """)

        cur.execute("""
        CREATE TABLE IF NOT EXISTS system_settings (
            key VARCHAR(100) PRIMARY KEY,
            value TEXT NOT NULL,
            description TEXT,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        """)

        cur.execute("""
        INSERT INTO system_settings (key, value, description)
        VALUES
            ('crowd_low_max','5','Prototype default; management-configurable'),
            ('crowd_moderate_max','10','Prototype default; management-configurable')
        ON CONFLICT (key) DO NOTHING;
        """)

        cur.execute("""
        INSERT INTO iot_nodes (node_code,node_type,location)
        VALUES
            ('RFID-01','RFID','Reception / Entrance'),
            ('COMFORT-01','COMFORT','Selected Monitoring Zone')
        ON CONFLICT (node_code) DO NOTHING;
        """)

        migrations = Path(__file__).with_name("migrations")
        for filename in ("001_operational_indexes.sql", "002_login_failures.sql"):
            cur.execute((migrations / filename).read_text(encoding="utf-8"))

if __name__ == "__main__":
    with get_connection() as conn:
        initialize_schema(conn)
    print("Database schema initialized / upgraded successfully.")
