import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from time import monotonic, sleep
from unittest.mock import patch

from tests.postgres_fixture import (
    SYNTHETIC_DEVICE_KEYS,
    SYNTHETIC_DEVICE_SETTINGS,
    PostgreSQLTest,
    backend,
)


class RFIDTests(PostgreSQLTest):
    uid = "FA:CE:00:01"

    def setUp(self):
        super().setUp()
        self.user("staff", "STAFF")
        self.assertEqual(self.login().status_code, 200)

    def register_card(self):
        response = self.request("POST", "/api/rfid/temp-cards", json={"uid": self.uid})
        self.assertEqual(response.status_code, 201)
        return response.json["id"]

    def walkin(self, name="Synthetic Walk-in"):
        return self.request("POST", "/api/walkins", json={"full_name": name, "temp_uid": self.uid})

    def expire_scan_cooldown(self):
        with self.connect() as conn:
            conn.execute("UPDATE rfid_scan_events SET scanned_at=NOW()-INTERVAL '10 seconds'")

    def assert_occupancy(self, expected):
        live = self.request("GET", "/api/dashboard/live").json
        floor = self.request("GET", "/api/floor").json
        self.assertEqual((live["occupancy"], len(live["occupants"]), floor["people"]), (expected,) * 3)

    def test_unregistered_invalid_inactive_and_unassigned_cards(self):
        self.assertEqual(self.scan("garbage").status_code, 400)
        response = self.scan(self.uid)
        self.assertEqual((response.status_code, response.json["result"]), (404, "UNKNOWN_CARD"))
        self.register_card()
        self.expire_scan_cooldown()
        self.assertEqual(self.scan(self.uid).json["result"], "TEMP_CARD_UNASSIGNED")
        with self.connect() as conn:
            conn.execute("UPDATE rfid_credentials SET status='INACTIVE' WHERE uid=%s", (self.uid,))
        self.expire_scan_cooldown()
        self.assertEqual(self.scan(self.uid).json["result"], "CARD_INACTIVE")
        self.assertEqual(self.walkin().status_code, 409)
        self.assert_occupancy(0)

    def test_installed_reader_wire_format_accepts_all_mfrc522_uid_lengths(self):
        for uid in ("FA:CE:00:01", "FA:CE:00:00:00:00:02", "FA:CE:00:00:00:00:00:00:00:03"):
            with self.subTest(uid=uid):
                result = self.scan(uid)
                self.assertEqual((result.status_code, result.json["result"], result.json["uid"]),
                                 (404, "UNKNOWN_CARD", uid))
        self.assert_occupancy(0)

    def test_walkin_checkout_releases_card_and_reuse_keeps_history(self):
        self.register_card()
        duplicate = self.request("POST", "/api/rfid/temp-cards", json={"uid": "face0001"})
        self.assertEqual(duplicate.status_code, 409)
        first_id = self.walkin().json["walkin_id"]
        self.assertEqual(self.walkin("Duplicate").status_code, 409)
        first = self.scan("fa-ce 00:01").json
        self.assertEqual((first["result"], first["walkin"]["id"]), ("CHECK_IN", first_id))
        self.assertEqual(self.scan(self.uid).json["status"], "ignored")
        self.assert_occupancy(1)
        self.expire_scan_cooldown()
        last = self.scan(self.uid).json
        self.assertEqual((last["result"], last["visit_id"]), ("CHECK_OUT", first["visit_id"]))
        self.assert_occupancy(0)
        second_id = self.walkin("Second Synthetic Walk-in").json["walkin_id"]
        self.assertNotEqual(first_id, second_id)
        self.expire_scan_cooldown()
        self.assertEqual(self.scan(self.uid).json["walkin"]["id"], second_id)
        self.assert_occupancy(1)
        with self.connect() as conn:
            visits = conn.execute(
                "SELECT walkin_id, visit_status, exit_method FROM visits ORDER BY id"
            ).fetchall()
        self.assertEqual(visits, [(first_id, "CLOSED", "RFID"), (second_id, "OPEN", None)])

    def test_legacy_compact_card_is_preserved_and_ambiguous_aliases_are_rejected(self):
        compact = self.uid.replace(":", "")
        with self.connect() as conn:
            conn.execute("""INSERT INTO rfid_credentials (uid, card_type, status)
                VALUES (%s, 'TEMPORARY', 'AVAILABLE')""", (compact,))
        duplicate = self.request("POST", "/api/rfid/temp-cards", json={"uid": self.uid})
        self.assertEqual(duplicate.status_code, 409)
        self.assertEqual(self.walkin().status_code, 201)
        self.assertEqual(self.scan(self.uid).json["result"], "CHECK_IN")
        with self.connect() as conn:
            self.assertEqual(conn.execute("SELECT uid FROM rfid_credentials").fetchone()[0], compact)
            conn.execute("""INSERT INTO rfid_credentials (uid, card_type, status)
                VALUES (%s, 'TEMPORARY', 'AVAILABLE')""", (self.uid,))
        self.expire_scan_cooldown()
        self.assertEqual(self.scan(self.uid).json["result"], "CARD_CONFLICT")
        self.assertEqual(self.walkin().status_code, 409)
        self.assert_occupancy(1)

    def test_manual_checkout_requires_reason_releases_card_and_audits_once(self):
        card_id = self.register_card()
        walkin_id = self.walkin().json["walkin_id"]
        visit_id = self.scan(self.uid).json["visit_id"]
        path = f"/api/visits/{visit_id}/force-checkout"
        self.assertEqual(self.request("POST", path, json={"reason": "  "}).status_code, 400)
        release_path = f"/api/rfid/temp-cards/{card_id}/release"
        self.assertEqual(self.request("POST", release_path, json={
            "walkin_id": walkin_id, "reason": "Test",
        }).status_code, 409)
        self.assert_occupancy(1)
        self.expire_scan_cooldown()
        reason = {"reason": "Synthetic missed checkout"}
        self.assertEqual(self.request("POST", path, json=reason).status_code, 200)
        self.assertEqual(self.request("POST", path, json=reason).status_code, 409)
        self.assertEqual(self.scan(self.uid).json["status"], "ignored")
        self.assert_occupancy(0)
        with self.connect() as conn:
            self.assertEqual(conn.execute("SELECT status, assigned_walkin_id FROM rfid_credentials").fetchone(),
                             ("AVAILABLE", None))
            self.assertEqual(conn.execute("SELECT action, reason FROM visit_corrections").fetchall(),
                             [("FORCE_CHECK_OUT", reason["reason"])])
            self.assertEqual(conn.execute("SELECT count(*) FROM audit_logs WHERE action='VISIT_FORCE_CHECKOUT'")
                             .fetchone()[0], 1)

    def test_release_unused_retains_walkin_and_writes_audit(self):
        card_id = self.register_card()
        walkin_id = self.walkin().json["walkin_id"]
        path = f"/api/rfid/temp-cards/{card_id}/release"
        self.assertEqual(self.request("POST", path, json={"reason": ["bad"]}).status_code, 400)
        self.assertEqual(self.request("POST", path, json={"reason": "Walk-in canceled"}).status_code, 400)
        self.assertEqual(self.request("POST", path, json={
            "walkin_id": walkin_id, "reason": "Walk-in canceled",
        }).status_code, 200)
        self.assertEqual(self.walkin("Next visitor").status_code, 201)
        with self.connect() as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM walkins").fetchone()[0], 2)
            self.assertEqual(conn.execute("SELECT count(*) FROM visits").fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT count(*) FROM audit_logs WHERE action='TEMP_CARD_RELEASE'")
                             .fetchone()[0], 1)

    def test_stale_release_cannot_unassign_a_reused_card(self):
        card_id = self.register_card()
        first_id = self.walkin().json["walkin_id"]
        path = f"/api/rfid/temp-cards/{card_id}/release"
        request = {"walkin_id": first_id, "reason": "Synthetic cancellation"}
        self.assertEqual(self.request("POST", path, json=request).status_code, 200)
        second_id = self.walkin("Next visitor").json["walkin_id"]
        self.assertEqual(self.request("POST", path, json=request).status_code, 409)
        self.assertEqual(self.scan(self.uid).json["walkin"]["id"], second_id)
        self.assert_occupancy(1)

    def test_correction_of_legacy_visit_suppresses_scan_of_replacement_card(self):
        member_id = self.request(
            "POST", "/api/members", json={"full_name": "Fixture", "member_code": "LEGACY-REPLACEMENT"}
        ).json["id"]
        path = f"/api/members/{member_id}/assign-rfid"
        self.assertEqual(self.request("POST", path, json={"uid": self.uid}).status_code, 200)
        visit_id = self.scan(self.uid).json["visit_id"]
        replacement = "FA:CE:00:02"
        with self.connect() as conn:
            # The baseline allowed replacing a card while an older visit remained open.
            conn.execute("UPDATE rfid_credentials SET status='INACTIVE', member_id=NULL WHERE uid=%s",
                         (self.uid,))
            conn.execute("""INSERT INTO rfid_credentials(uid, card_type, status, member_id)
                VALUES (%s, 'PERMANENT', 'ACTIVE', %s)""", (replacement, member_id))
        self.assertEqual(self.request("POST", f"/api/visits/{visit_id}/force-checkout",
                                      json={"reason": "Synthetic correction"}).status_code, 200)
        self.assertEqual(self.scan(replacement).json["status"], "ignored")
        self.assert_occupancy(0)

    def test_rfid_checkout_and_staff_correction_leave_one_closed_walkin_visit(self):
        self.register_card()
        self.walkin()
        visit_id = self.scan(self.uid).json["visit_id"]
        self.expire_scan_cooldown()
        token = self.login().json["token"]
        fence = Barrier(2, timeout=5)

        def scan():
            fence.wait()
            with backend.app.test_client() as client:
                return client.post("/api/rfid-scan", base_url=self.base_url,
                                   json={"uid": self.uid, "node_code": "RFID-01"},
                                   headers={"X-Device-Key": SYNTHETIC_DEVICE_KEYS["RFID-01"]}).json

        def correct():
            fence.wait()
            with backend.app.test_client() as client:
                return client.post(f"/api/visits/{visit_id}/force-checkout", base_url=self.base_url,
                                   json={"reason": "Concurrent staff correction"},
                                   headers={"Authorization": f"Bearer {token}"}).status_code

        with patch.dict(os.environ, SYNTHETIC_DEVICE_SETTINGS), ThreadPoolExecutor(2) as pool:
            scan_result, correction = pool.submit(scan), pool.submit(correct)
            outcome = (scan_result.result().get("result"), correction.result())
        self.assertIn(outcome, [("CHECK_OUT", 409), (None, 200)])
        self.assert_occupancy(0)
        with self.connect() as conn:
            self.assertEqual(conn.execute("SELECT visit_status FROM visits").fetchall(), [("CLOSED",)])
            self.assertEqual(conn.execute("SELECT status, assigned_walkin_id FROM rfid_credentials").fetchone(),
                             ("AVAILABLE", None))

    def test_manual_checkout_rolls_back_when_audit_fails(self):
        self.register_card()
        self.walkin()
        visit_id = self.scan(self.uid).json["visit_id"]
        with self.connect() as conn:
            conn.execute("DROP TABLE audit_logs")
        with self.assertLogs("app", level="ERROR") as logs:
            response = self.request("POST", f"/api/visits/{visit_id}/force-checkout",
                                    json={"reason": "Rollback check"})
        self.assertEqual(response.status_code, 500)
        self.assertNotIn("audit_logs", response.get_data(as_text=True))
        self.assertNotIn("Rollback check", " ".join(logs.output))
        self.assert_occupancy(1)
        with self.connect() as conn:
            self.assertEqual(conn.execute("SELECT status FROM rfid_credentials").fetchone()[0], "ASSIGNED")
            self.assertEqual(conn.execute("SELECT count(*) FROM visit_corrections").fetchone()[0], 0)

    def test_simultaneous_scans_on_two_readers_do_not_toggle_twice(self):
        self.register_card()
        self.walkin()
        with self.connect() as conn:
            conn.execute("INSERT INTO iot_nodes (node_code, node_type) VALUES ('RFID-TEST','RFID')")
        fence = Barrier(2, timeout=5)

        def scan(node):
            with backend.app.test_client() as client:
                fence.wait()
                return client.post("/api/rfid-scan", base_url=self.base_url,
                                   json={"uid": self.uid, "node_code": node},
                                   headers={"X-Device-Key": SYNTHETIC_DEVICE_KEYS[node]}).json

        with patch.dict(os.environ, SYNTHETIC_DEVICE_SETTINGS), ThreadPoolExecutor(2) as pool:
            results = list(pool.map(scan, ["RFID-01", "RFID-TEST"]))
        self.assertCountEqual([r["status"] for r in results], ["ok", "ignored"])
        self.assertEqual([r.get("result") for r in results if r["status"] == "ok"], ["CHECK_IN"])
        self.assert_occupancy(1)

    def test_concurrent_assignment_accepts_only_one_walkin(self):
        self.register_card()
        token = self.login().json["token"]
        fence = Barrier(2, timeout=5)

        def assign(name):
            with backend.app.test_client() as client:
                fence.wait()
                return client.post("/api/walkins", base_url=self.base_url,
                                   json={"full_name": name, "temp_uid": self.uid},
                                   headers={"Authorization": f"Bearer {token}"}).status_code

        with ThreadPoolExecutor(2) as pool:
            self.assertCountEqual(list(pool.map(assign, ["Fixture A", "Fixture B"])), [201, 409])
        with self.connect() as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM walkins").fetchone()[0], 1)

    def test_permanent_replacement_preserves_history_and_blocks_open_visit(self):
        member_id = self.request("POST", "/api/members", json={"full_name": "Fixture", "member_code": "F-1"}).json["id"]
        path = f"/api/members/{member_id}/assign-rfid"
        self.assertEqual(self.request("POST", path, json={"uid": self.uid}).status_code, 200)
        visit = self.scan(self.uid).json
        replacement = {"uid": "FA:CE:00:02"}
        self.assertEqual(self.request("POST", path, json=replacement).status_code, 409)
        self.expire_scan_cooldown()
        self.assertEqual(self.scan(self.uid).json["result"], "CHECK_OUT")
        self.assertEqual(self.request("POST", path, json=replacement).status_code, 200)
        self.expire_scan_cooldown()
        self.assertEqual(self.scan(self.uid).json["result"], "CARD_INACTIVE")
        self.assertEqual(self.scan(replacement["uid"]).json["result"], "CHECK_IN")
        with self.connect() as conn:
            original = conn.execute("SELECT member_id, visit_status FROM visits WHERE id=%s",
                                    (visit["visit_id"],)).fetchone()
        self.assertEqual(original, (member_id, "CLOSED"))

    def test_scan_observes_a_concurrent_account_deactivation(self):
        member = self.request("POST", "/api/members", json={
            "full_name": "Fixture", "member_code": "DEACTIVATION",
        }).json["id"]
        assigned = self.request("POST", f"/api/members/{member}/assign-rfid", json={"uid": self.uid})
        self.assertEqual(assigned.status_code, 200)

        def scan():
            with backend.app.test_client() as client:
                return client.post("/api/rfid-scan", base_url=self.base_url,
                                   json={"uid": self.uid, "node_code": "RFID-01"},
                                   headers={"X-Device-Key": SYNTHETIC_DEVICE_KEYS["RFID-01"]})

        with patch.dict(os.environ, SYNTHETIC_DEVICE_SETTINGS), ThreadPoolExecutor(1) as pool:
            with self.connect(autocommit=True) as editor, self.connect(autocommit=True) as observer:
                with editor.transaction():
                    # Take the same lock that the member-update endpoint takes.
                    editor.execute("SELECT id FROM members WHERE id=%s FOR UPDATE", (member,))
                    editor.execute("UPDATE members SET account_status='INACTIVE' WHERE id=%s", (member,))
                    pending = pool.submit(scan)
                    deadline = monotonic() + 5
                    while not observer.execute(
                        "SELECT EXISTS (SELECT 1 FROM pg_stat_activity WHERE %s = ANY(pg_blocking_pids(pid)))",
                        (editor.info.backend_pid,),
                    ).fetchone()[0]:
                        if monotonic() >= deadline:
                            self.fail("The RFID request did not reach the member lock.")
                        sleep(0.01)
                response = pending.result(timeout=5)
        self.assertEqual((response.status_code, response.json.get("result")), (403, "MEMBER_INACTIVE"))
        self.assert_occupancy(0)
