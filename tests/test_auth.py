import unittest
from unittest.mock import patch

import psycopg

from recover_admin import RecoveryError, connection_settings, find_admin, private_password, reset_password
from tests.postgres_fixture import PostgreSQLTest, backend


class RecoveryInputTests(unittest.TestCase):
    def test_host_and_database_must_match_exact_configuration(self):
        env = {"DBHOST": "isolated.example", "DBNAME": "demo", "DBUSER": "operator",
               "DBPASSWORD": "fixture-secret", "SSLMODE": "disable"}
        settings = connection_settings("isolated.example", "demo", 5432, env)
        self.assertEqual(settings["sslmode"], "verify-full")
        for target in [("other.example", "demo", 5432), ("isolated.example", "other", 5432),
                       ("isolated.example", "demo", 5433)]:
            with self.subTest(target=target), self.assertRaises(RecoveryError):
                connection_settings(*target, env)

    def test_password_confirmation_and_minimum_length(self):
        for responses in [("long synthetic password", "different password"),
                          ("too short", "too short")]:
            with self.subTest(responses=responses), patch("recover_admin.getpass.getpass", side_effect=responses):
                with self.assertRaises(RecoveryError):
                    private_password()


class AuthTests(PostgreSQLTest):
    def setUp(self):
        super().setUp()
        self.user("staff", "STAFF")
        self.admin_id = self.user("admin", "ADMIN")
        self.user("disabled", "ADMIN", active=False)

    def test_anonymous_and_failed_login(self):
        self.assertEqual(self.request("GET", "/api/dashboard/live").status_code, 401)
        failures = [self.login("staff", "wrong"), self.login("missing"), self.login("disabled")]
        self.assertTrue(all(r.status_code == 401 for r in failures))
        self.assertEqual(failures[0].json, failures[1].json)
        self.assertEqual(failures[0].json, failures[2].json)
        self.assertEqual(self.request("POST", "/api/auth/login", json=[1]).status_code, 400)

    def test_session_logout_and_role_restrictions(self):
        login = self.login()
        self.assertEqual(login.status_code, 200)
        self.assertIn("Secure", login.headers["Set-Cookie"])
        self.assertIn("HttpOnly", login.headers["Set-Cookie"])
        self.assertEqual(self.request("GET", "/api/audit/recent").status_code, 403)
        self.assertEqual(self.request("POST", "/api/auth/logout").status_code, 200)
        self.assertEqual(self.request("GET", "/api/auth/me").status_code, 401)
        self.assertEqual(self.login("admin").status_code, 200)
        self.assertEqual(self.request("GET", "/api/audit/recent").status_code, 200)

    def test_cookie_and_bearer_expire(self):
        token = self.login().json["token"]
        with patch("itsdangerous.timed.time.time", return_value=4_102_444_800):
            self.assertEqual(self.request("GET", "/api/auth/me").status_code, 401)
            response = self.request("GET", "/api/auth/me", headers={"Authorization": f"Bearer {token}"})
            self.assertEqual(response.status_code, 401)

    def test_cookie_writes_require_csrf_and_explicit_bearer_uses_its_own_authentication(self):
        login = self.login()
        payload = {"member_code": "CSRF-1", "full_name": "Synthetic Member"}
        for headers in ({}, {"X-CSRF-Token": "invalid"}):
            response = self.request("POST", "/api/members", json=payload, csrf=False, headers=headers)
            self.assertEqual(response.status_code, 403)
        self.assertEqual(self.request("POST", "/api/members", json=payload, csrf=False,
                                     headers={"Authorization": "Bearer invalid"}).status_code, 401)
        self.assertEqual(self.request("GET", "/api/members").json["members"], [])
        self.assertEqual(self.request("POST", "/api/members", json=payload).status_code, 201)
        token = login.json["token"]
        bearer = {"Authorization": f"Bearer {token}"}
        self.assertEqual(self.request("POST", "/api/members", csrf=False, headers=bearer, json={
            **payload, "member_code": "BEARER-1",
        }).status_code, 201)
        self.assertNotIn("csrf_token", self.request("GET", "/api/auth/me", headers=bearer).json)
        self.assertEqual(self.request("GET", "/api/auth/me",
                                     headers={"Authorization": "Bearer invalid"}).status_code, 401)
        self.assertEqual(self.request("POST", "/api/auth/logout", csrf=False).status_code, 403)
        self.assertEqual(self.request("POST", "/api/auth/logout").status_code, 200)

    def test_request_size_and_response_security(self):
        self.assertEqual(self.request("POST", "/api/auth/login", data={
            "username": "staff", "password": self.password,
        }).status_code, 400)
        large = self.request("POST", "/api/auth/login", json={"password": "x" * 70_000})
        self.assertEqual(large.status_code, 413)
        for path in ("/", "/floor"):
            response = self.request("GET", path)
            self.assertIn("frame-ancestors 'none'", response.headers["Content-Security-Policy"])
            self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
        login = self.login()
        self.assertEqual(login.headers["Cache-Control"], "no-store")
        self.assertEqual(self.request("GET", "/api/dashboard/live").headers["Cache-Control"], "no-store")

    def test_recovery_changes_only_target_and_revokes_credentials(self):
        token = self.login("admin").json["token"]
        staff = backend.app.test_client()
        staff.post("/api/auth/login", json={"username": "staff", "password": self.password},
                   base_url=self.base_url)
        new_password = "New synthetic recovery password 25"
        with self.connect(autocommit=True) as conn:
            account_id, revision = find_admin(conn, "admin")
            original = conn.execute("SELECT id, username, role, active FROM users ORDER BY id").fetchall()
            reset_password(conn, "admin", account_id, revision, new_password)
            self.assertEqual(conn.execute("SELECT id, username, role, active FROM users ORDER BY id").fetchall(),
                             original)
            audit = conn.execute("SELECT action, entity_id, details FROM audit_logs").fetchone()
            self.assertEqual(audit[:2], ("ADMIN_PASSWORD_RECOVERY", self.admin_id))
            self.assertNotIn(new_password, audit[2])
            with self.assertRaises(RecoveryError):
                reset_password(conn, "admin", account_id, revision, "Another fixture password")
        self.assertEqual(self.request("GET", "/api/auth/me").status_code, 401)
        self.assertEqual(self.request("GET", "/api/auth/me",
                                     headers={"Authorization": f"Bearer {token}"}).status_code, 401)
        self.assertEqual(staff.get("/api/auth/me", base_url=self.base_url).status_code, 200)
        self.assertEqual(self.login("admin").status_code, 401)
        self.assertEqual(self.login("admin", new_password).status_code, 200)

    def test_recovery_rejects_existing_ineligible_and_unknown_accounts(self):
        with self.connect(autocommit=True) as conn:
            for username in ("staff", "disabled", "not-found"):
                with self.subTest(username=username), self.assertRaises(RecoveryError):
                    find_admin(conn, username)
            account_id, revision = find_admin(conn, "admin")
            with self.assertRaises(RecoveryError):
                reset_password(conn, "admin", account_id, revision, self.password)
            self.assertEqual(conn.execute("SELECT count(*) FROM audit_logs").fetchone()[0], 0)

    def test_disabled_account_denies_existing_cookie_and_bearer(self):
        token = self.login("admin").json["token"]
        with self.connect() as conn:
            conn.execute("UPDATE users SET active=false WHERE id=%s", (self.admin_id,))
        self.assertEqual(self.request("GET", "/api/auth/me").status_code, 401)
        self.assertEqual(self.request("GET", "/api/auth/me",
                                     headers={"Authorization": f"bearer {token}"}).status_code, 401)

    def test_existing_cookie_and_bearer_follow_the_current_role(self):
        token = self.login("admin").json["token"]
        with self.connect() as conn:
            conn.execute("UPDATE users SET role='STAFF' WHERE id=%s", (self.admin_id,))
        for headers in ({}, {"Authorization": f"Bearer {token}"}):
            self.assertEqual(self.request("GET", "/api/auth/me", headers=headers).json["user"]["role"], "STAFF")
            self.assertEqual(self.request("GET", "/api/audit/recent", headers=headers).status_code, 403)

    def test_recovery_refuses_a_password_changed_without_timestamp_update(self):
        with self.connect(autocommit=True) as conn:
            account_id, revision = find_admin(conn, "admin")
            changed = backend.generate_password_hash("New synthetic password from another operator")
            conn.execute("UPDATE users SET password_hash=%s WHERE id=%s", (changed, account_id))
            with self.assertRaises(RecoveryError):
                reset_password(conn, "admin", account_id, revision, "Different synthetic recovery password")
            self.assertEqual(conn.execute("SELECT count(*) FROM audit_logs").fetchone()[0], 0)

    def test_recovery_rolls_back_if_audit_write_fails(self):
        with self.connect(autocommit=True) as conn:
            account_id, revision = find_admin(conn, "admin")
            conn.execute("DROP TABLE audit_logs")
            with self.assertRaises(psycopg.errors.UndefinedTable):
                reset_password(conn, "admin", account_id, revision, "New synthetic recovery password")
        self.assertEqual(self.login("admin").status_code, 200)
