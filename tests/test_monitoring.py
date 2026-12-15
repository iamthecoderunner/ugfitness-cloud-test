from datetime import datetime, timedelta
from unittest.mock import patch
from zoneinfo import ZoneInfo

from tests.postgres_fixture import PostgreSQLTest


class MonitoringTests(PostgreSQLTest):
    def test_crowd_thresholds_require_management_and_update_consistently(self):
        self.user("staff", "STAFF")
        self.user("management", "MANAGEMENT")
        self.login()
        bands = {"low_max": 0, "moderate_max": 1}
        self.assertEqual(self.request("PUT", "/api/settings/crowd", json=bands).status_code, 403)
        self.login("management")
        for bad in ({"low_max": 2, "moderate_max": 2}, {"low_max": False, "moderate_max": 5},
                    {"low_max": 1.5, "moderate_max": 2}, ["bad"]):
            self.assertEqual(self.request("PUT", "/api/settings/crowd", json=bad).status_code, 400)
        self.assertEqual(self.request("PUT", "/api/settings/crowd", json=bands).status_code, 200)
        self.assertEqual(self.request("GET", "/api/settings/crowd").json, {"status": "ok", **bands})
        member = self.request("POST", "/api/members", json={"full_name": "Synthetic", "member_code": "M-01"})
        self.request("POST", f"/api/members/{member.json['id']}/assign-rfid", json={"uid": "FA:01:01:01"})
        self.scan("FA:01:01:01")
        live = self.request("GET", "/api/dashboard/live").json
        floor = self.request("GET", "/api/floor").json
        self.assertEqual((live["occupancy"], live["crowd_status"], live["thresholds"]),
                         (1, "MODERATE", bands))
        self.assertEqual((floor["people"], floor["crowd"]), (1, "Moderate"))

    def test_heartbeat_authorization_and_node_status(self):
        data = {"node_code": "RFID-01", "firmware_version": "synthetic-test"}
        self.assertEqual(self.request("POST", "/api/node-heartbeat", json=data).status_code, 401)
        self.assertEqual(self.device_request("/api/node-heartbeat", {"node_code": "unknown"}).status_code, 404)
        self.assertEqual(self.device_request("/api/node-heartbeat", {"node_code": "RFID-01", "firmware_version": []})
                         .status_code, 400)
        self.assertEqual(self.device_request("/api/node-heartbeat", data).status_code, 200)
        self.user("staff", "STAFF")
        self.login()

        def reader():
            return next(node for node in self.request("GET", "/api/nodes").json["nodes"]
                        if node["node_code"] == "RFID-01")

        self.assertEqual((reader()["node_status"], reader()["firmware_version"]), ("ONLINE", "synthetic-test"))
        with self.connect() as conn:
            conn.execute("UPDATE iot_nodes SET last_seen_at=NOW()-INTERVAL '2 minutes' WHERE node_code='RFID-01'")
        self.assertEqual(reader()["node_status"], "STALE")
        with self.connect() as conn:
            conn.execute("UPDATE iot_nodes SET last_seen_at=NOW()-INTERVAL '5 minutes' WHERE node_code='RFID-01'")
        self.assertEqual(reader()["node_status"], "OFFLINE")
        with self.connect() as conn:
            conn.execute("UPDATE iot_nodes SET enabled=false WHERE node_code='RFID-01'")
        self.assertEqual(self.device_request("/api/node-heartbeat", data).status_code, 404)
        self.assertEqual(self.scan("FA:01:01:02").status_code, 403)
        self.assertEqual(reader()["node_status"], "DISABLED")

    def test_alert_contract_acknowledgment_and_no_duplicate_open_advisories(self):
        self.assertEqual(self.request("GET", "/api/alerts").status_code, 401)
        self.user("staff", "STAFF")
        self.login()
        self.assertEqual(self.request("GET", "/api/alerts").json, {"status": "ok", "alerts": []})
        payload = {"node_code": "COMFORT-01", "temperature_c": 31, "humidity": 75}
        for _ in range(2):
            self.assertEqual(self.device_request("/api/comfort-reading", payload).status_code, 201)
        response = self.request("GET", "/api/alerts").json
        self.assertEqual(response["status"], "ok")
        self.assertEqual(len(response["alerts"]), 2)
        self.assertEqual(set(response["alerts"][0]), {"id", "severity", "message", "created_at"})
        alert = response["alerts"][0]
        path = f"/api/alerts/{alert['id']}/ack"
        self.assertEqual(self.request("POST", path, csrf=False).status_code, 403)
        self.assertEqual(self.request("POST", path).status_code, 200)
        self.assertEqual(self.request("POST", path).status_code, 200)
        self.assertEqual(self.request("POST", "/api/alerts/10000/ack").status_code, 404)
        with self.connect() as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM audit_logs WHERE action='ALERT_ACK'").fetchone()[0], 1)
        self.assertEqual(len(self.request("GET", "/api/alerts").json["alerts"]), 1)

    def test_comfort_history_averages_only_observed_intervals(self):
        self.user("staff", "STAFF")
        self.login()
        self.assertIsNone(self.request("GET", "/api/comfort/latest").json["reading"])
        wrong = {"node_code": "COMFORT-01", "temperature_c": True, "humidity": 60}
        self.assertEqual(self.device_request("/api/comfort-reading", wrong).status_code, 400)
        with self.connect() as conn:
            for minutes, celsius, humidity in [(180, 24, 50), (179, 26, 60), (60, 28, 52), (500, 29, 62)]:
                conn.execute("""
                    INSERT INTO comfort_readings (node_id, temperature_c, humidity_percent, recorded_at)
                    SELECT id, %s, %s, date_trunc('hour', NOW()) - %s * INTERVAL '1 minute'
                    FROM iot_nodes WHERE node_code='COMFORT-01';
                    """, (celsius, humidity, minutes))
        latest = self.request("GET", "/api/comfort/latest").json
        self.assertEqual((latest["temperature_c"], latest["temperature_f"], latest["humidity"]), (28, 82.4, 52))
        observations = self.request("GET", "/api/comfort/history?hours=6&limit=3").json["readings"]
        self.assertEqual([row["temperature_c"] for row in observations], [24, 26, 28])
        means = self.request("GET", "/api/comfort/history?hours=6&bucket_minutes=15").json["readings"]
        self.assertEqual([(row["temperature_c"], row["humidity"]) for row in means], [(25, 55), (28, 52)])
        self.assertEqual([row["sample_count"] for row in means], [2, 1])
        limited = self.request("GET", "/api/comfort/history?hours=6&bucket_minutes=15&limit=1").json
        self.assertEqual(limited["readings"], means[-1:])
        self.assertTrue(limited["window"]["truncated"])
        self.assertEqual(self.request("GET", "/api/comfort/history?bucket_minutes=3").status_code, 400)
        self.assertEqual(self.request("GET", "/api/activity/recent?limit=bad").status_code, 400)

    def test_history_preserves_extreme_samples_and_averages_with_a_missing_minute(self):
        self.user("staff", "STAFF")
        self.login()
        with self.connect() as conn:
            with conn.cursor() as cursor:
                cursor.executemany("""
                    INSERT INTO comfort_readings (node_id, temperature_c, humidity_percent, recorded_at)
                    SELECT id, %s, %s, date_trunc('minute', NOW()) - INTERVAL '10 minutes'
                        + %s * INTERVAL '1 second'
                    FROM iot_nodes WHERE node_code='COMFORT-01';
                    """, [(-20, 0, 0), (79.98, 100, 30), (80, 100, 125), (24, 70, -21600)])
        response = self.request("GET", "/api/comfort/history?hours=6&bucket_minutes=1")
        self.assertEqual(response.status_code, 200)
        rows = response.json["readings"]
        self.assertEqual([(r["temperature_c"], r["humidity"]) for r in rows], [(29.99, 50), (80, 100)])
        oldest, newest = (datetime.fromisoformat(row["recorded_at"]) for row in rows)
        self.assertEqual(newest - oldest, timedelta(minutes=2))
        raw = self.request("GET", "/api/comfort/history?hours=6").json["readings"]
        self.assertEqual([(r["temperature_c"], r["humidity"]) for r in raw], [(-20, 0), (79.98, 100), (80, 100)])

    def test_effective_advisories_match_ingest_and_authenticated_history(self):
        for path in ("/api/comfort/latest", "/api/comfort/history"):
            self.assertEqual(self.request("GET", path).status_code, 401)
        self.user("staff", "STAFF")
        self.login()
        with self.connect() as conn:
            conn.execute("""INSERT INTO system_settings (key, value)
                          VALUES ('comfort_temperature_c', '31.75'), ('comfort_humidity_percent', '78.5');""")

        expected = {"temperature_c": 31.75, "humidity_percent": 78.5}
        empty = self.request("GET", "/api/comfort/latest").json
        self.assertIsNone(empty["reading"])
        self.assertEqual(empty["advisory_thresholds"], expected)
        reading = {"node_code": "COMFORT-01", "temperature_c": 31.74, "humidity": 78.49}
        self.assertEqual(self.device_request("/api/comfort-reading", reading).status_code, 201)
        self.assertFalse(self.request("GET", "/api/alerts").json["alerts"])
        reading.update(temperature_c=31.7499, humidity=78.4999)
        self.assertEqual(self.device_request("/api/comfort-reading", reading).status_code, 201)
        self.assertEqual(len(self.request("GET", "/api/alerts").json["alerts"]), 2)
        latest = self.request("GET", "/api/comfort/latest").json
        self.assertEqual((latest["temperature_c"], latest["humidity"]), (31.75, 78.5))
        self.assertEqual(latest["advisory_thresholds"], expected)
        self.assertGreaterEqual(latest["sample_age_seconds"], 0)
        history = self.request("GET", "/api/comfort/history?hours=1&bucket_minutes=1").json
        self.assertEqual(history["advisory_thresholds"], expected)
        self.assertEqual(sum(row["sample_count"] for row in history["readings"]), 2)
        window = history["window"]
        self.assertFalse(window["truncated"])
        self.assertEqual(datetime.fromisoformat(window["end"]) - datetime.fromisoformat(window["start"]),
                         timedelta(hours=1))
        with self.connect() as conn:
            conn.execute("UPDATE system_settings SET value='invalid' WHERE key='comfort_temperature_c';")
        latest = self.request("GET", "/api/comfort/latest").json
        self.assertEqual(latest["advisory_thresholds"], {"temperature_c": None, "humidity_percent": 78.5})

    def test_attendance_uses_recorded_visits_and_philippine_day_boundaries(self):
        path = "/api/dashboard/attendance"
        self.assertEqual(self.request("GET", path).status_code, 401)
        self.user("staff", "STAFF")
        self.login()
        member = self.request("POST", "/api/members", json={
            "member_code": "ATTENDANCE-FIXTURE", "full_name": "Private attendance fixture",
        }).json["id"]
        as_of = datetime(2026, 4, 6, 10, 0, tzinfo=ZoneInfo("Asia/Manila"))
        with self.connect() as conn, conn.cursor() as cursor:
            cursor.execute("INSERT INTO walkins (full_name) VALUES ('Private walk-in fixture') RETURNING id;")
            walkin = cursor.fetchone()[0]
            cursor.executemany("""
                INSERT INTO visits (member_id, walkin_id, visit_status, check_in_at, check_out_at)
                VALUES (%s, %s, 'CLOSED', %s, %s::timestamptz + INTERVAL '5 minutes');
            """, [
                (member, None, timestamp, timestamp) for timestamp in (
                    "2026-03-29T15:59:59+00:00", "2026-04-04T16:00:00+00:00", "2026-04-05T15:59:59+00:00",
                    as_of.isoformat(),
                )
            ])
            cursor.execute("INSERT INTO visits (walkin_id, check_in_at) VALUES (%s, %s);",
                           (walkin, "2026-04-05T16:00:00+00:00"))

        with patch("app.datetime", wraps=datetime) as clock:
            clock.now.return_value = as_of
            result = self.request("GET", path)
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.headers["Cache-Control"], "no-store")
        self.assertEqual(result.json["as_of"], as_of.isoformat())
        self.assertEqual(result.json["time_zone"], "Asia/Manila")
        days = result.json["days"]
        self.assertEqual(len(days), 8)
        self.assertEqual(days[0], {"date": "2026-03-30", "check_ins": 0, "complete": True,
                                   "member_check_ins": 0, "walkin_check_ins": 0})
        self.assertEqual(days[-2:], [
            {"date": "2026-04-05", "check_ins": 2, "complete": True, "member_check_ins": 2, "walkin_check_ins": 0},
            {"date": "2026-04-06", "check_ins": 1, "complete": False, "member_check_ins": 0, "walkin_check_ins": 1},
        ])
        self.assertEqual(sum(day["check_ins"] for day in days), 3)
        self.assertNotIn("Private", result.get_data(as_text=True))

        public = self.request("GET", "/api/floor?view=remote").json
        self.assertNotIn("days", public)
        self.assertNotIn("advisory_thresholds", public)

    def test_remote_floor_omits_reader_feedback_and_private_identity(self):
        self.user("staff", "STAFF")
        self.login()
        member = self.request("POST", "/api/members", json={
            "member_code": "PRIVATE-CODE", "full_name": "Private Synthetic Member",
        }).json
        uid = "F0:A0:B0:C0"
        self.assertEqual(self.request("POST", f"/api/members/{member['id']}/assign-rfid",
                                      json={"uid": uid}).status_code, 200)
        self.assertEqual(self.scan(uid).json["result"], "CHECK_IN")
        self.assertEqual(self.device_request("/api/comfort-reading", {
            "node_code": "COMFORT-01", "temperature_c": 23.5, "humidity": 56.5,
        }).status_code, 201)
        public = self.request("GET", "/api/floor?view=remote")
        self.assertEqual(set(public.json), {
            "people", "crowd", "celsius", "humidity", "sample_label", "recorded_at", "sample_age_seconds",
        })
        self.assertEqual((public.json["people"], public.json["celsius"], public.json["humidity"]),
                         (1, 23.5, 56.5))
        self.assertGreaterEqual(public.json["sample_age_seconds"], 0)
        self.assertIsNotNone(public.json["recorded_at"])
        board = self.request("GET", "/api/floor")
        self.assertEqual(board.json["feedback"], "Check-in recorded")
        self.assertEqual(set(board.json), {"people", "crowd", "celsius", "humidity", "sample_label", "feedback"})
        for value in ("Private Synthetic Member", "PRIVATE-CODE", uid):
            self.assertNotIn(value, public.get_data(as_text=True))
            self.assertNotIn(value, board.get_data(as_text=True))

        with_context = "/api/floor?view=remote&context=1"
        healthy = self.request("GET", with_context)
        self.assertEqual(healthy.json["reporting"], {"reader": True, "sensor": True})
        with self.connect() as conn:
            conn.execute("UPDATE iot_nodes SET last_seen_at=NOW()-INTERVAL '2 minutes' WHERE node_code='RFID-01'")
            conn.execute("UPDATE iot_nodes SET enabled=false WHERE node_code='COMFORT-01'")
        interrupted = self.request("GET", with_context)
        self.assertEqual(interrupted.status_code, 200)
        self.assertEqual(interrupted.json["reporting"], {"reader": False, "sensor": False})
        self.assertEqual(set(interrupted.json), set(public.json) | {"reporting"})
        self.assertEqual((interrupted.json["people"], interrupted.json["celsius"]), (1, 23.5))
        self.assertLess(interrupted.json["sample_age_seconds"], 60)
        for value in ("RFID-01", "COMFORT-01", "Private Synthetic Member", "PRIVATE-CODE", uid):
            self.assertNotIn(value, interrupted.get_data(as_text=True))
