import os
import unittest
from contextlib import contextmanager
from unittest.mock import patch
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict

with patch.dict(os.environ, {
    "APP_SECRET_KEY": "ugfitness-regression-only-signing-key",
    "PYTHON_DOTENV_DISABLED": "1",
}, clear=True):
    import app as backend
    from init_schema import initialize_schema


SYNTHETIC_DEVICE_KEYS = {
    "RFID-01": "synthetic-rfid-01-fixture-key-unused-outside-tests",
    "RFID-TEST": "synthetic-rfid-test-fixture-key-unused-outside-tests",
    "COMFORT-01": "synthetic-comfort-01-fixture-key-test-only",
}
SYNTHETIC_DEVICE_SETTINGS = {
    f"DEVICE_API_KEY_{node.replace('-', '_')}": key for node, key in SYNTHETIC_DEVICE_KEYS.items()
}


@contextmanager
def isolated_database():
    dsn = os.environ.get("UG_TEST_DATABASE_URL")
    if not dsn:
        raise unittest.SkipTest("Set UG_TEST_DATABASE_URL to an isolated PostgreSQL database.")
    settings = conninfo_to_dict(dsn)
    if (
        settings.get("host") not in {"127.0.0.1", "::1"}
        or settings.get("dbname") != "ugfitness_test"
        or not settings.get("port")
        or settings.get("service")
        or settings.get("hostaddr")
        or os.environ.get("PGHOSTADDR")
    ):
        raise ValueError("The test database must be ugfitness_test on an explicit loopback port.")
    schema = "test_" + uuid4().hex
    settings["connect_timeout"] = 5
    settings["options"] = ""
    with psycopg.connect(**settings, autocommit=True) as administrative:
        administrative.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))

        def connect(*, autocommit=False):
            return psycopg.connect(
                **{**settings, "options": f"-c search_path={schema}"},
                autocommit=autocommit,
            )

        try:
            with connect() as conn:
                initialize_schema(conn)
            yield connect
        finally:
            administrative.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


class PostgreSQLTest(unittest.TestCase):
    password = "Synthetic Fixture Password 23"
    base_url = "https://localhost"

    def setUp(self):
        self.connect = self.enterContext(isolated_database())
        self.enterContext(patch.object(backend, "get_connection", self.connect))
        self.enterContext(patch.dict(backend.app.config, {"TESTING": True}))
        self.enterContext(patch.dict(os.environ, {"NODE_ONLINE_SECONDS": "60", "NODE_STALE_SECONDS": "180"}))
        self.client = backend.app.test_client()
        self.csrf_token = None

    def user(self, username, role, active=True):
        # Use a cheaper hash for fixtures. The recovery test exercises production hashing.
        with self.connect() as conn:
            return conn.execute(
                """INSERT INTO users (username, password_hash, full_name, role, active)
                VALUES (%s, %s, %s, %s, %s) RETURNING id""",
                (username, backend.generate_password_hash(self.password, "pbkdf2:sha256:1000"),
                 username.title(), role, active),
            ).fetchone()[0]

    def request(self, method, path, *, csrf=True, **kwargs):
        if csrf and self.csrf_token and method in {"POST", "PUT", "PATCH", "DELETE"}:
            kwargs["headers"] = {"X-CSRF-Token": self.csrf_token, **kwargs.get("headers", {})}
        return self.client.open(path, method=method, base_url=self.base_url, **kwargs)

    def login(self, username="staff", password=None):
        response = self.request("POST", "/api/auth/login", json={
            "username": username,
            "password": self.password if password is None else password,
        })
        if response.status_code == 200:
            self.csrf_token = response.json["csrf_token"]
        return response

    def device_request(self, path, data):
        key = SYNTHETIC_DEVICE_KEYS.get(data.get("node_code"), SYNTHETIC_DEVICE_KEYS["RFID-01"])
        with patch.dict(os.environ, SYNTHETIC_DEVICE_SETTINGS):
            return self.request("POST", path, json=data, headers={"X-Device-Key": key})

    def scan(self, uid, node_code="RFID-01"):
        return self.device_request("/api/rfid-scan", {"uid": uid, "node_code": node_code})
