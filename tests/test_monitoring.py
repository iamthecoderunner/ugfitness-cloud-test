from tests.postgres_fixture import PostgreSQLTest


class MonitoringTests(PostgreSQLTest):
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
