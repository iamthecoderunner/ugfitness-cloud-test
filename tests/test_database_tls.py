import os
import socket
import unittest
from unittest.mock import patch

import psycopg
from psycopg.conninfo import conninfo_to_dict

from tests.postgres_fixture import backend


class DatabaseConfigurationTests(unittest.TestCase):
    settings = {"DBHOST": "localhost", "DBUSER": "fixture", "DBPASSWORD": "fixture"}

    def test_missing_settings_weak_modes_and_non_tcp_hosts_fail_closed(self):
        changes = (
            {"DBHOST": ""},
            {"DBUSER": ""},
            {"DBPASSWORD": ""},
            {"DBHOST": "/tmp"},
            {"DBHOST": "@local"},
            {"DBHOST": "localhost,other"},
            {"SSLMODE": "require"},
            {"SSLMODE": "disable"},
            {"PGSSLROOTCERT": ""},
            {"PGSSLROOTCERT": "relative.pem"},
            {"PGSSLROOTCERT": "/nonexistent/fixture-ca.pem"},
        )
        for settings in changes:
            with self.subTest(settings=settings), patch.dict(
                os.environ, self.settings | settings, clear=True
            ), patch.object(backend.psycopg, "connect") as connect:
                with self.assertRaises(backend.DatabaseConfigurationError):
                    backend.get_connection()
                client = backend.app.test_client()
                self.assertEqual(client.get("/api/ready").status_code, 503)
                self.assertEqual(client.get("/api/floor").status_code, 503)
                connect.assert_not_called()

    def test_connection_failure_is_reported_without_connection_details(self):
        # Keeping a loopback port bound without listening makes the refusal deterministic.
        with socket.socket() as port:
            port.bind(("127.0.0.1", 0))
            settings = self.settings | {
                "DBHOST": "127.0.0.1",
                "DBPORT": str(port.getsockname()[1]),
            }
            with patch.dict(os.environ, settings, clear=True):
                with self.assertRaises(psycopg.OperationalError):
                    backend.get_connection()
                client = backend.app.test_client()
                self.assertEqual(client.get("/api/ready").status_code, 503)
                response = client.get("/api/floor")
                self.assertEqual(response.status_code, 503)
                self.assertEqual(response.json["message"], "Database temporarily unavailable.")


class DatabaseTlsIntegrationTests(unittest.TestCase):
    def setUp(self):
        dsn = os.environ.get("UG_TEST_TLS_DATABASE_URL")
        if not dsn:
            self.skipTest("Set UG_TEST_TLS_DATABASE_URL to a verified loopback PostgreSQL TLS fixture.")
        values = conninfo_to_dict(dsn)
        if (
            values.get("host") != "localhost"
            or values.get("dbname") != "ugfitness_test"
            or not values.get("port")
            or values.get("sslmode") != "verify-full"
            or not values.get("sslrootcert")
            or values.get("sslrootcert") == "system"
            or values.get("hostaddr")
            or values.get("service")
            or any(address[4][0] not in {"127.0.0.1", "::1"}
                   for address in socket.getaddrinfo("localhost", None))
        ):
            raise ValueError("Use a loopback PostgreSQL fixture with an explicit port and test CA.")
        self.settings = {
            "DBHOST": values["host"],
            "DBPORT": values["port"],
            "DBNAME": values["dbname"],
            "DBUSER": values["user"],
            "DBPASSWORD": values["password"],
            "PGSSLROOTCERT": values["sslrootcert"],
        }

    def assert_verified_connection(self, settings):
        with patch.dict(os.environ, settings, clear=True), backend.get_connection() as conn:
            self.assertEqual(conn.info.get_parameters()["sslmode"], "verify-full")
            self.assertTrue(conn.execute(
                "SELECT ssl FROM pg_stat_ssl WHERE pid = pg_backend_pid();"
            ).fetchone()[0])

    def test_trusted_certificate_and_matching_hostname(self):
        self.assert_verified_connection(self.settings | {"SSLMODE": "verify-full"})

    def test_system_trust_with_fixture_root(self):
        self.assert_verified_connection(self.settings | {
            "PGSSLROOTCERT": "system",
            "SSL_CERT_FILE": self.settings["PGSSLROOTCERT"],
        })

    def test_wrong_hostname_and_untrusted_root_are_rejected(self):
        cases = (
            ({"DBHOST": "127.0.0.1"}, "does not match host name"),
            ({"PGSSLROOTCERT": "system"}, "certificate verify failed"),
        )
        for overrides, error in cases:
            with self.subTest(overrides=overrides), patch.dict(
                os.environ, self.settings | overrides, clear=True
            ):
                with self.assertRaisesRegex(psycopg.OperationalError, error):
                    backend.get_connection()
                self.assertEqual(backend.app.test_client().get("/api/ready").status_code, 503)
