import os
from unittest.mock import patch

from tests.postgres_fixture import SYNTHETIC_DEVICE_KEYS, SYNTHETIC_DEVICE_SETTINGS, PostgreSQLTest


class DeviceAuthTests(PostgreSQLTest):
    rfid_key = SYNTHETIC_DEVICE_KEYS["RFID-01"]
    comfort_key = SYNTHETIC_DEVICE_KEYS["COMFORT-01"]
    legacy_key = "synthetic-retired-shared-key"
    endpoints = {
        "heartbeat": "/api/node-heartbeat",
        "comfort": "/api/comfort-reading",
        "scan": "/api/rfid-scan",
    }

    def report(self, operation, node, key):
        return self.request("POST", self.endpoints[operation], json={
            "node_code": node,
            "temperature_c": 25,
            "humidity": 60,
            "uid": "FA:CE:06:01",
        }, headers={} if key is None else {"X-Device-Key": key})

    def assert_no_reports(self):
        with self.connect() as conn:
            for table in ("comfort_readings", "rfid_scan_events"):
                self.assertEqual(conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0], 0)
            self.assertEqual(conn.execute(
                "SELECT count(*) FROM iot_nodes WHERE last_seen_at IS NOT NULL;"
            ).fetchone()[0], 0)

    def test_each_node_uses_existing_payloads_and_allowed_operations(self):
        with patch.dict(os.environ, SYNTHETIC_DEVICE_SETTINGS, clear=True):
            for node, key in (("RFID-01", self.rfid_key), ("COMFORT-01", self.comfort_key)):
                heartbeat = self.report("heartbeat", node, key)
                self.assertEqual(heartbeat.status_code, 200)
                self.assertEqual(heartbeat.json["node_code"], node)
            self.assertEqual(self.report("comfort", "COMFORT-01", self.comfort_key).status_code, 201)
            scan = self.report("scan", "RFID-01", self.rfid_key)
            self.assertEqual((scan.status_code, scan.json["result"]), (404, "UNKNOWN_CARD"))
            self.assertEqual(self.report("scan", "COMFORT-01", self.comfort_key).status_code, 400)
            self.assertEqual(self.report("comfort", "RFID-01", self.rfid_key).status_code, 400)

    def test_cross_node_missing_invalid_and_unknown_credentials_have_no_side_effects(self):
        cases = (
            ("heartbeat", "RFID-01", self.comfort_key),
            ("heartbeat", "COMFORT-01", self.rfid_key),
            ("comfort", "COMFORT-01", self.rfid_key),
            ("scan", "RFID-01", self.comfort_key),
            ("scan", "RFID-01", None),
            ("scan", "RFID-01", "synthetic-invalid-key"),
            ("heartbeat", "DOES-NOT-EXIST", self.rfid_key),
        )
        with patch.dict(os.environ, SYNTHETIC_DEVICE_SETTINGS, clear=True):
            for operation, node, key in cases:
                with self.subTest(operation=operation, node=node):
                    response = self.report(operation, node, key)
                    self.assertEqual(response.status_code, 401)
                    self.assertEqual(response.json, {"status": "error", "message": "Unauthorized device"})
        self.assert_no_reports()

    def test_disabled_nodes_cannot_report_with_valid_keys(self):
        with self.connect() as conn:
            conn.execute("UPDATE iot_nodes SET enabled=FALSE;")
        with patch.dict(os.environ, SYNTHETIC_DEVICE_SETTINGS, clear=True):
            self.assertEqual(self.report("heartbeat", "RFID-01", self.rfid_key).status_code, 404)
            self.assertEqual(self.report("heartbeat", "COMFORT-01", self.comfort_key).status_code, 404)
            self.assertEqual(self.report("scan", "RFID-01", self.rfid_key).status_code, 403)
            self.assertEqual(self.report("comfort", "COMFORT-01", self.comfort_key).status_code, 403)
        self.assert_no_reports()

    def test_legacy_transition_is_explicit_and_excludes_configured_nodes(self):
        with patch.dict(os.environ, {"DEVICE_API_KEY": self.legacy_key}, clear=True):
            self.assertEqual(self.report("heartbeat", "RFID-01", self.legacy_key).status_code, 401)
            os.environ["DEVICE_LEGACY_NODES"] = "RFID-01, COMFORT-01"
            self.assertEqual(self.report("heartbeat", "RFID-01", self.legacy_key).status_code, 200)
            self.assertEqual(self.report("heartbeat", "COMFORT-01", self.legacy_key).status_code, 200)
            self.assertEqual(self.report("heartbeat", "RFID-TEST", self.legacy_key).status_code, 401)

            os.environ["DEVICE_API_KEY_RFID_01"] = self.rfid_key
            self.assertEqual(self.report("heartbeat", "RFID-01", self.legacy_key).status_code, 401)
            self.assertEqual(self.report("heartbeat", "RFID-01", self.rfid_key).status_code, 200)
            self.assertEqual(self.report("comfort", "COMFORT-01", self.legacy_key).status_code, 201)

            os.environ["DEVICE_LEGACY_NODES"] = ""
            os.environ["DEVICE_API_KEY_COMFORT_01"] = self.comfort_key
            for node in ("RFID-01", "COMFORT-01"):
                self.assertEqual(self.report("heartbeat", node, self.legacy_key).status_code, 401)
            self.assertEqual(self.report("comfort", "COMFORT-01", self.comfort_key).status_code, 201)

    def test_revoke_and_replace_one_key_without_affecting_the_other(self):
        replacement = "synthetic-replacement-rfid-key-test-only"
        with patch.dict(os.environ, SYNTHETIC_DEVICE_SETTINGS | {
            "DEVICE_API_KEY": self.legacy_key,
            "DEVICE_LEGACY_NODES": "RFID-01",
        }, clear=True):
            os.environ["DEVICE_API_KEY_RFID_01"] = ""
            self.assertEqual(self.report("heartbeat", "RFID-01", self.rfid_key).status_code, 401)
            self.assertEqual(self.report("heartbeat", "RFID-01", self.legacy_key).status_code, 401)
            self.assertEqual(self.report("comfort", "COMFORT-01", self.comfort_key).status_code, 201)
            os.environ["DEVICE_API_KEY_RFID_01"] = replacement
            self.assertEqual(self.report("heartbeat", "RFID-01", self.rfid_key).status_code, 401)
            self.assertEqual(self.report("heartbeat", "RFID-01", replacement).status_code, 200)
            self.assertEqual(self.report("comfort", "COMFORT-01", self.comfort_key).status_code, 201)

    def test_ambiguous_keys_and_malformed_allowlist_fail_closed(self):
        with patch.dict(os.environ, {
            "DEVICE_API_KEY_RFID_01": self.rfid_key,
            "DEVICE_API_KEY_COMFORT_01": self.rfid_key,
        }, clear=True):
            for node in ("RFID-01", "COMFORT-01"):
                self.assertEqual(self.report("heartbeat", node, self.rfid_key).status_code, 401)
            del os.environ["DEVICE_API_KEY_COMFORT_01"]
            os.environ["DEVICE_API_KEY"] = self.rfid_key
            os.environ["DEVICE_LEGACY_NODES"] = "COMFORT-01"
            for node in ("RFID-01", "COMFORT-01"):
                self.assertEqual(self.report("heartbeat", node, self.rfid_key).status_code, 401)
            os.environ["DEVICE_API_KEY"] = self.legacy_key
            os.environ["DEVICE_LEGACY_NODES"] = "COMFORT-01,*"
            self.assertEqual(self.report("heartbeat", "COMFORT-01", self.legacy_key).status_code, 401)
        self.assert_no_reports()
