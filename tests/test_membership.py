import unittest
from datetime import date, datetime, timezone
from unittest.mock import patch

from tests.postgres_fixture import PostgreSQLTest, backend


class PhilippineDateTests(unittest.TestCase):
    def test_manila_date_changes_at_1600_utc(self):
        for hour, expected in [(15, date(2026, 12, 10)), (16, date(2026, 12, 11))]:
            moment = datetime(2026, 12, 10, hour, 0, tzinfo=timezone.utc)
            with self.subTest(hour=hour), patch.object(backend, "datetime") as clock:
                clock.now.side_effect = moment.astimezone
                self.assertEqual(backend.philippines_today(), expected)


class MembershipTests(PostgreSQLTest):
    def setUp(self):
        super().setUp()
        self.user("staff", "STAFF")
        self.today = self.enterContext(patch.object(backend, "philippines_today", return_value=date(2026, 12, 11)))
        self.assertEqual(self.login().status_code, 200)

    def register(self, code="U-100", status="ACTIVE", start="2026-12-11", end="2026-12-11"):
        return self.request("POST", "/api/members", json={
            "member_code": code, "full_name": "Synthetic Member",
            "membership_start": start, "membership_end": end, "account_status": status,
        })

    def assign_card(self, member_id, uid="AA:BB:CC:01"):
        response = self.request("POST", f"/api/members/{member_id}/assign-rfid", json={"uid": uid})
        self.assertEqual(response.status_code, 200)

    def test_search_filter_and_inclusive_dates(self):
        for code, status, start, end in [
            ("TEST_1", "ACTIVE", "2026-12-11", "2026-12-11"),
            ("TEST-2", "ACTIVE", "2026-12-12", None),
            ("TEST-3", "ACTIVE", None, "2026-12-10"),
            ("TEST-4", "INACTIVE", None, None),
        ]:
            self.assertEqual(self.register(code, status, start, end).status_code, 201)
        all_members = self.request("GET", "/api/members").json["members"]
        self.assertEqual([m["effective_status"] for m in all_members],
                         ["ACTIVE", "PENDING", "EXPIRED", "INACTIVE"])
        self.assertEqual(len(self.request("GET", "/api/members?search=test_").json["members"]), 1)
        pending = self.request("GET", "/api/members?status=PENDING").json["members"]
        self.assertEqual([m["member_code"] for m in pending], ["TEST-2"])

    def test_validation_duplicate_and_renewal_preserve_identity(self):
        self.assertEqual(self.register(start="2026-02-29").status_code, 400)
        self.assertEqual(self.register(start="2026-12-12").status_code, 400)
        self.assertEqual(self.register(status="unknown").status_code, 400)
        member_id = self.register().json["id"]
        self.assertEqual(self.register().status_code, 409)
        path = f"/api/members/{member_id}"
        self.assertEqual(self.request("PUT", path, json={"membership_end": "2026-12-10"}).status_code, 400)
        self.assertEqual(self.request("PUT", path, json={"full_name": ["bad"]}).status_code, 400)
        self.assertEqual(self.request("PUT", path, json={
            "full_name": "Updated Synthetic Name", "membership_end": "2027-01-11",
        }).status_code, 200)
        member = self.request("GET", "/api/members").json["members"][0]
        self.assertEqual((member["id"], member["member_code"], member["membership_start"],
                          member["membership_end"], member["full_name"]),
                         (member_id, "U-100", "2026-12-11", "2027-01-11", "Updated Synthetic Name"))

    def test_future_expired_and_inactive_members_cannot_enter(self):
        for index, status, start, end, expected in [
            (1, "ACTIVE", "2026-12-12", None, "PENDING"),
            (2, "ACTIVE", None, "2026-12-10", "EXPIRED"),
            (3, "INACTIVE", None, None, "INACTIVE"),
        ]:
            with self.subTest(expected=expected):
                member_id = self.register(str(index), status, start, end).json["id"]
                uid = f"AA:BB:CC:{index:02X}"
                self.assign_card(member_id, uid)
                response = self.scan(uid)
                self.assertEqual(response.status_code, 403)
                self.assertEqual(response.json["member"]["membership_status"], expected)
                self.assertEqual(response.json["occupancy"], 0)

    def test_open_visit_checkout_can_follow_membership_expiration(self):
        member_id = self.register().json["id"]
        self.assign_card(member_id)
        first = self.scan("AA:BB:CC:01").json
        self.assertEqual((first["result"], first["occupancy"]), ("CHECK_IN", 1))
        self.today.return_value = date(2026, 12, 12)
        with self.connect() as conn:
            conn.execute("UPDATE rfid_scan_events SET scanned_at=NOW()-INTERVAL '10 seconds'")
        second = self.scan("AA:BB:CC:01").json
        self.assertEqual((second["result"], second["visit_id"], second["occupancy"]),
                         ("CHECK_OUT", first["visit_id"], 0))
        self.assertEqual(second["member"]["membership_status"], "EXPIRED")
