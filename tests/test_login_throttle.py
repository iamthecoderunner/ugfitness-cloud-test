from multiprocessing import get_context
from unittest.mock import patch

import psycopg
from psycopg.conninfo import make_conninfo

from tests.postgres_fixture import PostgreSQLTest, backend


def run_login_worker(dsn, fence, replies):
    with patch.object(backend, "get_connection", lambda: psycopg.connect(dsn)):
        client = backend.app.test_client()
        statuses = []
        for attempt in range(4):
            fence.wait(timeout=10)
            response = client.post("/api/auth/login", base_url="https://localhost", json={
                "username": "staff", "password": "invalid fixture password",
            }, headers={"X-Forwarded-For": f"192.0.2.{attempt + 1}"})
            statuses.append(response.status_code)
        replies.put(statuses)


class LoginThrottleTests(PostgreSQLTest):
    def setUp(self):
        super().setUp()
        self.user("staff", "STAFF")
        self.user("disabled", "STAFF", active=False)
        self.user("other", "STAFF")

    def assert_throttled(self, response):
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.json["status"], "error")
        self.assertTrue(0 < int(response.headers["Retry-After"]) <= 300)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.assertNotIn("Set-Cookie", response.headers)

    def test_cooldown_is_identical_for_active_unknown_and_disabled_usernames(self):
        outcomes = []
        for username, password in (("staff", "invalid"), ("unknown", "invalid"), ("disabled", self.password)):
            responses = [self.login(username, password) for _ in range(6)]
            self.assertEqual([item.status_code for item in responses], [401] * 5 + [429])
            self.assert_throttled(responses[-1])
            outcomes.append([item.json for item in responses])
        self.assertEqual(outcomes[0], outcomes[1])
        self.assertEqual(outcomes[0], outcomes[2])
        with self.connect() as conn:
            self.assertEqual(conn.execute("""
                SELECT octet_length(username_key), failure_count FROM login_failures;
            """).fetchall(), [(32, 5)] * 3)
        self.assertEqual(self.login("other").status_code, 200)

    def test_expiry_and_blocked_requests_that_do_not_extend_the_window(self):
        for _ in range(5):
            self.assertEqual(self.login(password="invalid").status_code, 401)
        with self.connect() as conn:
            expiry = conn.execute("SELECT expires_at FROM login_failures;").fetchone()[0]
        self.assert_throttled(self.login(" staff "))
        with self.connect() as conn:
            self.assertEqual(conn.execute("SELECT expires_at FROM login_failures;").fetchone()[0], expiry)
            conn.execute("UPDATE login_failures SET expires_at=clock_timestamp()-interval '1 second';")
        self.assertEqual(self.login().status_code, 200)
        self.assertEqual(self.request("GET", "/api/auth/me").status_code, 200)

    def test_success_clears_failures_and_a_new_failure_cleans_expired_buckets(self):
        for _ in range(4):
            self.assertEqual(self.login(password="invalid").status_code, 401)
        self.assertEqual(self.login().status_code, 200)
        self.assertEqual(self.login(password="invalid").status_code, 401)
        with self.connect() as conn:
            self.assertEqual(conn.execute("SELECT failure_count FROM login_failures;").fetchone()[0], 1)
            conn.execute("UPDATE login_failures SET expires_at=clock_timestamp()-interval '1 second';")
        self.assertEqual(self.login("unknown", "invalid").status_code, 401)
        with self.connect() as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM login_failures;").fetchone()[0], 1)

    def test_independent_workers_serialize_first_and_concurrent_failures(self):
        with self.connect() as conn:
            dsn = make_conninfo(conn.info.dsn, password=conn.info.password)
        context = get_context("spawn")
        fence = context.Barrier(2)
        replies = context.Queue()
        workers = [context.Process(target=run_login_worker, args=(dsn, fence, replies)) for _ in range(2)]
        try:
            for worker in workers:
                worker.start()
            results = replies.get(timeout=15) + replies.get(timeout=15)
            self.assertCountEqual(results, [401] * 5 + [429] * 3)
            for worker in workers:
                worker.join(timeout=5)
                self.assertEqual(worker.exitcode, 0)
        finally:
            for worker in workers:
                if worker.is_alive():
                    worker.terminate()
                    worker.join(timeout=5)
            replies.close()
        with self.connect() as conn:
            self.assertEqual(conn.execute("SELECT failure_count FROM login_failures;").fetchone()[0], 5)

    def test_throttling_keeps_existing_session_and_bearer_valid(self):
        token = self.login().json["token"]
        visitor = backend.app.test_client()
        for attempt in range(6):
            response = visitor.post("/api/auth/login", base_url=self.base_url, json={
                "username": "staff", "password": "invalid",
            }, headers={"X-Forwarded-For": f"192.0.2.{attempt + 1}"})
        self.assert_throttled(response)
        self.assertEqual(self.request("GET", "/api/auth/me").status_code, 200)
        self.assertEqual(visitor.get("/api/auth/me", base_url=self.base_url, headers={
            "Authorization": f"Bearer {token}",
        }).status_code, 200)

    def test_incompatible_input_does_not_create_a_counter_or_log_the_password(self):
        with self.assertNoLogs(backend.app.logger, level="ERROR"):
            response = self.login(password="synthetic\ud800")
        self.assertEqual(response.status_code, 400)
        self.assertNotIn("synthetic", response.get_data(as_text=True))
        with self.connect() as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM login_failures;").fetchone()[0], 0)
