from contextlib import nullcontext, redirect_stdout
from datetime import datetime, timedelta, timezone
from io import StringIO
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4
from zipfile import ZipFile

from psycopg import sql

import cloud_release as release
from package_release import deployment_files, package_release
from release_schema import ReleaseError, apply_migration, check_database, check_login_migration
from tests.postgres_fixture import PostgreSQLTest, backend


class ReleaseDatabaseTests(PostgreSQLTest):
    def test_read_only_preflight_and_repeatable_index_migration(self):
        with self.connect(autocommit=True) as conn:
            schema = conn.execute("SELECT current_schema()").fetchone()[0]
            conn.execute("DROP INDEX uq_active_permanent_member_card, ix_comfort_readings_node_time")
            with conn.transaction():
                conn.execute("SET TRANSACTION READ ONLY")
                self.assertEqual(conn.execute("SHOW transaction_read_only").fetchone()[0], "on")
                report = check_database(conn, "ugfitness_test", schema)
                self.assertCountEqual(report.unapplied_indexes, (
                    "uq_active_permanent_member_card", "ix_comfort_readings_node_time",
                ))
                with self.assertRaisesRegex(ReleaseError, "confirmed index migration"):
                    check_database(conn, "ugfitness_test", schema, require_migration=True)
            self.assertEqual(apply_migration(conn, "ugfitness_test", schema).unapplied_indexes, ())
            self.assertEqual(apply_migration(conn, "ugfitness_test", schema).unapplied_indexes, ())

    def test_wrong_existing_index_cannot_be_skipped_by_name(self):
        with self.connect(autocommit=True) as conn:
            schema = conn.execute("SELECT current_schema()").fetchone()[0]
            conn.execute("DROP INDEX ix_rfid_scan_uid_time")
            conn.execute("CREATE INDEX ix_rfid_scan_uid_time ON rfid_scan_events(uid, scanned_at)")
            with self.assertRaisesRegex(ReleaseError, "ix_rfid_scan_uid_time differs"):
                apply_migration(conn, "ugfitness_test", schema)
            conn.execute("DROP INDEX ix_rfid_scan_uid_time")
            conn.execute("CREATE INDEX ix_rfid_scan_uid_time ON rfid_scan_events(uid, scanned_at DESC)")
            conn.execute("DROP INDEX uq_open_visit_member")
            conn.execute("""CREATE UNIQUE INDEX uq_open_visit_member ON visits(member_id)
                WHERE visit_status='open' AND member_id IS NOT NULL""")
            with self.assertRaisesRegex(ReleaseError, "open-visit uniqueness for member_id"):
                check_database(conn, "ugfitness_test", schema)

    def test_preflight_rejects_a_legacy_incompatible_column(self):
        with self.connect(autocommit=True) as conn:
            schema = conn.execute("SELECT current_schema()").fetchone()[0]
            conn.execute("ALTER TABLE members ALTER COLUMN membership_end TYPE text")
            with self.assertRaisesRegex(ReleaseError, r"Schema mismatch for members\.membership_end"):
                check_database(conn, "ugfitness_test", schema)

    def test_alias_conflict_blocks_migration_without_removing_data(self):
        with self.connect(autocommit=True) as conn:
            schema = conn.execute("SELECT current_schema()").fetchone()[0]
            conn.execute("DROP INDEX ix_rfid_scan_uid_time")
            for uid in ("FA:CE:00:01", "FACE0001"):
                conn.execute("INSERT INTO rfid_credentials(uid,card_type) VALUES (%s,'TEMPORARY')", (uid,))
            with self.assertRaisesRegex(ReleaseError, "ambiguous UIDs 1"):
                apply_migration(conn, "ugfitness_test", schema)
            self.assertIsNone(conn.execute("SELECT to_regclass('ix_rfid_scan_uid_time')").fetchone()[0])
            self.assertEqual(conn.execute("SELECT count(*) FROM rfid_credentials").fetchone()[0], 2)

    def test_failed_migration_verification_rolls_back_created_indexes(self):
        with self.connect(autocommit=True) as conn:
            schema = conn.execute("SELECT current_schema()").fetchone()[0]
            conn.execute("DROP INDEX ix_rfid_scan_uid_time, ix_comfort_readings_node_time")
            # A relation using the final index's name causes CREATE INDEX IF NOT EXISTS to skip it.
            conn.execute("CREATE TABLE ix_comfort_readings_node_time (id integer)")
            conn.execute("INSERT INTO rfid_scan_events(uid,result_code) VALUES ('FA:CE:00:99','UNKNOWN_CARD')")
            scans = conn.execute("SELECT * FROM rfid_scan_events").fetchall()
            with self.assertRaisesRegex(ReleaseError, "confirmed index migration"):
                apply_migration(conn, "ugfitness_test", schema)
            self.assertIsNone(conn.execute("SELECT to_regclass('ix_rfid_scan_uid_time')").fetchone()[0])
            self.assertEqual(conn.execute("SELECT * FROM rfid_scan_events").fetchall(), scans)
            conn.execute("DROP TABLE ix_comfort_readings_node_time")
            self.assertEqual(apply_migration(conn, "ugfitness_test", schema).unapplied_indexes, ())
            self.assertEqual(apply_migration(conn, "ugfitness_test", schema).unapplied_indexes, ())
            self.assertEqual(conn.execute("SELECT * FROM rfid_scan_events").fetchall(), scans)


class LoginMigrationGateTests(PostgreSQLTest):
    def check(self, conn, role=None):
        with conn.transaction():
            conn.execute("SET TRANSACTION READ ONLY")
            schema, owner, read_only = conn.execute("""
                SELECT current_schema(), current_user, current_setting('transaction_read_only');
            """).fetchone()
            self.assertEqual(read_only, "on")
            check_login_migration(conn, schema, owner if role is None else role)

    def test_approved_migration_passes_read_only(self):
        with self.connect(autocommit=True) as conn:
            self.check(conn)

    def test_release_read_database_runs_gate_in_its_read_only_transaction(self):
        with self.connect() as conn:
            schema, role = conn.execute("SELECT current_schema(), current_user").fetchone()

        def check_isolated_database(conn, database, **kwargs):
            return check_database(conn, "ugfitness_test", schema, **kwargs)

        def check_isolated_role(conn, target_schema, target_role):
            self.assertEqual((target_schema, target_role), ("public", role))
            self.assertEqual(conn.execute("SHOW transaction_read_only").fetchone()[0], "on")
            check_login_migration(conn, schema, target_role)

        def connect(*, read_only, database_env):
            self.assertTrue(read_only)
            return self.connect(autocommit=True)

        with patch.object(release, "database_connection", side_effect=connect), patch.object(
            release, "check_database", side_effect=check_isolated_database,
        ), patch.object(release, "check_login_migration", side_effect=check_isolated_role) as gate, redirect_stdout(StringIO()):
            release.read_database(require_migration=True, app_db_role=role)
        gate.assert_called_once()

    def test_missing_table_and_missing_expiry_index_are_blocked(self):
        with self.connect(autocommit=True) as conn:
            conn.execute("DROP INDEX ix_login_failures_expiry")
            with self.assertRaisesRegex(ReleaseError, "valid ix_login_failures_expiry"):
                self.check(conn)
            conn.execute("DROP TABLE login_failures")
            with self.assertRaisesRegex(ReleaseError, "login_failures table is missing"):
                self.check(conn)

    def test_incompatible_column_is_blocked(self):
        with self.connect(autocommit=True) as conn:
            conn.execute("ALTER TABLE login_failures ALTER COLUMN failure_count TYPE integer")
            with self.assertRaisesRegex(ReleaseError, "columns differ"):
                self.check(conn)

    def test_incompatible_or_unvalidated_constraint_is_blocked(self):
        with self.connect(autocommit=True) as conn:
            conn.execute("ALTER TABLE login_failures DROP CONSTRAINT login_failures_failure_count_check")
            conn.execute("ALTER TABLE login_failures ADD CHECK (failure_count > 1)")
            with self.assertRaisesRegex(ReleaseError, "constraints differ"):
                self.check(conn)
            conn.execute("ALTER TABLE login_failures DROP CONSTRAINT login_failures_failure_count_check")
            conn.execute("ALTER TABLE login_failures ADD CHECK (failure_count > 0) NOT VALID")
            with self.assertRaisesRegex(ReleaseError, "constraints differ"):
                self.check(conn)

    def test_invalid_or_wrong_expiry_index_is_blocked(self):
        with self.connect(autocommit=True) as conn:
            # Set PostgreSQL's validity flag only in the disposable superuser fixture.
            conn.execute("""
                UPDATE pg_index SET indisvalid=false
                WHERE indexrelid='ix_login_failures_expiry'::regclass;
            """)
            with self.assertRaisesRegex(ReleaseError, "valid ix_login_failures_expiry"):
                self.check(conn)
            conn.execute("DROP INDEX ix_login_failures_expiry")
            conn.execute("CREATE INDEX ix_login_failures_expiry ON login_failures (failure_count)")
            with self.assertRaisesRegex(ReleaseError, "valid ix_login_failures_expiry"):
                self.check(conn)

    def test_selected_application_role_requires_every_privilege(self):
        role = "fixture_app_" + uuid4().hex
        identifier = sql.Identifier(role)
        with self.connect(autocommit=True) as conn:
            schema = conn.execute("SELECT current_schema()").fetchone()[0]
            with self.assertRaisesRegex(ReleaseError, "role does not exist"):
                self.check(conn, role)
            conn.execute(sql.SQL("CREATE ROLE {} NOLOGIN").format(identifier))
            try:
                conn.execute(sql.SQL("GRANT SELECT, INSERT, UPDATE ON login_failures TO {}").format(identifier))
                with self.assertRaisesRegex(ReleaseError, "requires USAGE"):
                    self.check(conn, role)
                conn.execute(sql.SQL("GRANT USAGE ON SCHEMA {} TO {}").format(sql.Identifier(schema), identifier))
                with self.assertRaisesRegex(ReleaseError, "lacks DELETE"):
                    self.check(conn, role)
                conn.execute(sql.SQL("GRANT DELETE ON login_failures TO {}").format(identifier))
                self.check(conn, role)
            finally:
                conn.execute(sql.SQL("DROP OWNED BY {}").format(identifier))
                conn.execute(sql.SQL("DROP ROLE {}").format(identifier))


class ArtifactTests(unittest.TestCase):
    def test_zip_contains_exact_tracked_files_and_revision(self):
        sha = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
        with TemporaryDirectory() as directory:
            archive_path = Path(directory) / "app.zip"
            package_release(sha, archive_path)
            with ZipFile(archive_path) as archive:
                files = {entry.filename for entry in archive.infolist() if not entry.is_dir()}
                self.assertEqual(files, set(deployment_files(sha)) | {"release_revision.txt"})
                for template in ("templates/dashboard.html", "templates/floor.html"):
                    markup = archive.read(template).decode()
                    for name in re.findall(r"url_for\(['\"]static['\"],\s*filename=['\"]([^'\"]+)['\"]\)", markup):
                        self.assertIn(f"static/{name}", files)
                self.assertEqual(archive.read("release_revision.txt").decode().strip(), sha)
                self.assertIsNone(archive.testzip())
            with self.assertRaises(FileExistsError):
                package_release(sha, archive_path)

    def test_health_only_advertises_a_valid_packaged_revision(self):
        with TemporaryDirectory() as directory, patch.object(backend, "__file__", str(Path(directory) / "app.py")):
            marker = Path(directory) / "release_revision.txt"
            with backend.app.test_client() as client:
                self.assertNotIn("revision", client.get("/api/health").json)
                marker.write_text("invalid")
                self.assertNotIn("revision", client.get("/api/health").json)
                marker.write_text("a" * 40 + "\n")
                self.assertEqual(client.get("/api/health").json["revision"], "a" * 40)


class ReleaseOperatorTests(unittest.TestCase):
    commit = "a" * 40

    def test_rollback_checks_packaged_revision_and_main_tree_for_manual_run(self):
        workflow_head = "c" * 40
        record = {
            "conclusion": "success", "headBranch": "main", "workflowName": release.WORKFLOW_NAME,
            "event": "workflow_dispatch", "headSha": workflow_head,
            "displayTitle": f"UG Fitness {release.BASELINE} {'d' * 32}",
        }
        with patch.object(release, "json_output", return_value=record), patch.object(
            release, "run", side_effect=["same-tree", "same-tree"],
        ) as git, redirect_stdout(StringIO()) as output:
            release.verify_rollback(release.ROLLBACK_RUN)
        self.assertEqual([call.args[-1] for call in git.call_args_list], [
            release.BASELINE + "^{tree}", workflow_head + "^{tree}",
        ])
        self.assertIn(release.BASELINE, output.getvalue())
        with patch.object(release, "json_output", return_value=record), patch.object(
            release, "run", side_effect=["different-tree", "main-tree"],
        ), self.assertRaisesRegex(ReleaseError, "tree differs"):
            release.verify_rollback(release.ROLLBACK_RUN)
        with patch.object(release, "json_output", return_value={**record, "displayTitle": "Unrelated workflow"}), \
                self.assertRaisesRegex(ReleaseError, "dispatch title"):
            release.verify_rollback(release.ROLLBACK_RUN)
        with patch.object(release, "json_output", return_value={**record, "event": "push"}), \
                self.assertRaisesRegex(ReleaseError, "recorded production revision"):
            release.verify_rollback(release.ROLLBACK_RUN)

    def test_preflight_connection_defaults_to_read_only_and_verifies_tls(self):
        with patch.dict(release.os.environ, {"PGUSER": "fixture-operator"}, clear=True), patch.object(
            release.psycopg, "connect",
        ) as connect:
            release.database_connection(read_only=True)
        settings = connect.call_args.kwargs
        self.assertEqual(settings["host"], release.DB_HOST)
        self.assertEqual(settings["sslmode"], "verify-full")
        self.assertIn("default_transaction_read_only=on", settings["options"])
        self.assertNotIn("password", settings)

    def test_private_dotenv_supplies_only_database_credentials(self):
        with TemporaryDirectory() as directory, patch.dict(release.os.environ, {
            "PGSSLROOTCERT": "C:/fixture/azure-postgresql-roots.pem",
        }, clear=True), patch.object(release.psycopg, "connect") as connect:
            private_env = Path(directory) / ".env"
            private_env.write_text(
                "DBUSER=fixture-operator\nDBPASSWORD='synthetic # ${literal} password'\n"
                "SSLMODE=require\nPGSSLROOTCERT=unexpected\nDEVICE_API_KEY=irrelevant-fixture-value\n",
                encoding="utf-8",
            )
            release.database_connection(read_only=True, database_env=private_env)
            settings = connect.call_args.kwargs
            self.assertEqual(settings["user"], "fixture-operator")
            self.assertEqual(settings["password"], "synthetic # ${literal} password")
            self.assertEqual(settings["sslrootcert"], "C:/fixture/azure-postgresql-roots.pem")
            self.assertEqual(settings["sslmode"], "verify-full")
            self.assertEqual(settings["gssencmode"], "disable")
            private_env.write_text("DBUSER=fixture\nDBPASSWORD=synthetic\nDBHOST=unexpected.example\n")
            connect.reset_mock()
            with self.assertRaisesRegex(ReleaseError, "differs from the approved"):
                release.database_connection(read_only=True, database_env=private_env)
            connect.assert_not_called()

    def test_windows_native_azure_command_uses_az_cmd(self):
        with patch.object(release.sys, "platform", "win32"), patch.object(
            release.subprocess, "run", return_value=Mock(stdout="fixture metadata"),
        ) as child:
            self.assertEqual(release.run("az", "webapp", "show"), "fixture metadata")
        self.assertEqual(child.call_args.args[0], ("az.cmd", "webapp", "show"))

    def test_exact_candidate_declares_the_approved_migration(self):
        self.assertTrue(release.requires_login_migration(
            "359d5f17a2cd9f59b02502a3162fb51359715efa",
        ))
        self.assertFalse(release.requires_login_migration(release.BASELINE))
        for outputs, error in ((["different-blob"], "differs from the approved"),
                               (["", "login_failures"], "requires the approved")):
            with self.subTest(error=error), patch.object(release, "run", side_effect=outputs):
                with self.assertRaisesRegex(ReleaseError, error):
                    release.requires_login_migration(self.commit)

    def test_restore_window_rejects_unusable_azure_metadata(self):
        now = datetime.now(timezone.utc)
        valid = {
            "host": release.DB_HOST, "state": "Ready", "days": 7,
            "earliest": (now - timedelta(days=1)).isoformat(),
        }
        with patch.object(release, "json_output", return_value=valid), redirect_stdout(StringIO()):
            release.verify_restore_window()
        for change in (
            {"host": "different.example"}, {"state": "Disabled"}, {"days": 0},
            {"earliest": None}, {"earliest": now.replace(tzinfo=None).isoformat()},
            {"earliest": (now + timedelta(days=1)).isoformat()},
        ):
            with self.subTest(change=change), patch.object(
                release, "json_output", return_value={**valid, **change},
            ), self.assertRaises(ReleaseError):
                release.verify_restore_window()

    def test_unconfirmed_migration_never_opens_a_write_connection(self):
        terminal = Mock()
        terminal.isatty.return_value = True
        with patch.object(release.sys, "stdin", terminal), patch.object(release.sys, "stderr", terminal), patch(
            "builtins.input", return_value="decline",
        ), patch.object(release, "database_connection") as connect:
            with self.assertRaisesRegex(ReleaseError, "Authorization did not match"):
                release.migrate(self.commit)
        connect.assert_not_called()

    def test_release_confirms_migration_and_deployment_separately(self):
        events = []
        with patch.object(
            release.sys, "argv", ["cloud_release.py", "release", "--commit", self.commit, "--admin", "fixture"],
        ), patch.object(release, "requires_login_migration", return_value=False), patch.object(
            release, "preflight", return_value=Mock(unapplied_indexes=("pending-index",)),
        ), patch.object(release, "verify_main_tree"), patch.object(
            release, "confirm", side_effect=events.append,
        ), patch.object(release, "verify_restore_window"), patch.object(
            release, "database_connection", return_value=nullcontext(Mock()),
        ), patch.object(release, "apply_migration", side_effect=lambda *_: events.append("migration")), patch.object(
            release, "read_database",
        ), patch.object(release, "watch_deployment", side_effect=lambda _: events.append("dispatch")), patch.object(
            release, "smoke", side_effect=lambda *_: events.append("smoke"),
        ), redirect_stdout(StringIO()):
            release.main()
        self.assertEqual(events, [
            f"MIGRATE {release.DB_HOST}/{release.DATABASE} {self.commit}", "migration",
            f"DEPLOY {release.APP} {self.commit}", "dispatch", "smoke",
        ])

    def test_migrate_uses_only_read_only_preflight_when_indexes_are_present(self):
        with patch.object(
            release.sys, "argv", ["cloud_release.py", "migrate", "--commit", self.commit],
        ), patch.object(release, "preflight", return_value=Mock(unapplied_indexes=())), patch.object(
            release, "migrate",
        ) as migrate:
            release.main()
        migrate.assert_not_called()

    def test_deploy_stops_before_confirmation_if_main_has_a_different_tree(self):
        with patch.object(
            release.sys, "argv", ["cloud_release.py", "deploy", "--commit", self.commit, "--admin", "fixture"],
        ), patch.object(release, "requires_login_migration", return_value=False), patch.object(
            release, "preflight",
        ), patch.object(release, "run", side_effect=["b" * 40, "c" * 40]), patch.object(
            release, "confirm",
        ) as confirm, patch.object(release, "watch_deployment") as dispatch:
            with self.assertRaisesRegex(SystemExit, "Obtain merge approval"):
                release.main()
        confirm.assert_not_called()
        dispatch.assert_not_called()

    def test_candidate_requiring_migration_needs_the_runtime_role(self):
        for action in ("deploy", "release"):
            with self.subTest(action=action), patch.object(release.sys, "argv", [
                "cloud_release.py", action, "--commit", self.commit, "--admin", "fixture",
            ]), patch.object(release, "requires_login_migration", return_value=True), patch.object(
                release, "preflight",
            ) as preflight, patch.object(release, "watch_deployment") as dispatch:
                with self.assertRaisesRegex(SystemExit, "Set --app-db-role"):
                    release.main()
                preflight.assert_not_called()
                dispatch.assert_not_called()

    def test_both_release_paths_recheck_the_gate_after_confirmation(self):
        failure = ReleaseError("Migration 002 fixture verification failed.")
        scenarios = [
            ([failure], False, False),
            ([Mock(unapplied_indexes=()), failure], True, False),
            ([Mock(unapplied_indexes=()), Mock(unapplied_indexes=())], True, True),
        ]
        for action in ("deploy", "release"):
            for reads, approved, deploys in scenarios:
                with self.subTest(action=action, approved=approved, deploys=deploys), patch.object(
                    release.sys, "argv", ["cloud_release.py", action, "--commit", self.commit,
                                          "--admin", "fixture", "--app-db-role", "runtime-role"],
                ), patch.object(release, "requires_login_migration", return_value=True), patch.multiple(
                    release, verify_candidate=Mock(), verify_app=Mock(), verify_restore_window=Mock(),
                    verify_rollback=Mock(), verify_main_tree=Mock(), migrate=Mock(), smoke=Mock(),
                ), patch.object(release, "read_database", side_effect=reads) as read, patch.object(
                    release, "confirm",
                ) as confirm, patch.object(release, "watch_deployment") as dispatch, redirect_stdout(StringIO()):
                    if deploys:
                        release.main()
                    else:
                        with self.assertRaisesRegex(SystemExit, "fixture verification failed"):
                            release.main()
                    self.assertEqual(confirm.called, approved)
                    self.assertEqual(dispatch.called, deploys)
                    self.assertEqual(read.call_count, len(reads))
                    for call in read.call_args_list:
                        self.assertEqual(call.kwargs["app_db_role"], "runtime-role")
                    release.migrate.assert_not_called()

    def test_dispatch_watches_the_matching_request_only(self):
        request_id = "e" * 32
        runs = [
            {"databaseId": 1, "displayTitle": f"UG Fitness {self.commit} other"},
            {"databaseId": 2, "displayTitle": f"UG Fitness {self.commit} {request_id}"},
        ]
        with patch.object(release, "uuid4", return_value=Mock(hex=request_id)), patch.object(
            release, "run",
        ) as command, patch.object(release, "json_output", return_value=runs), redirect_stdout(StringIO()):
            release.watch_deployment(self.commit)
        self.assertIn(f"candidate_sha={self.commit}", command.call_args_list[0].args)
        self.assertIn(f"request_id={request_id}", command.call_args_list[0].args)
        self.assertEqual(command.call_args_list[1].args[:4], ("gh", "run", "watch", "2"))

    def test_dispatch_reports_correlation_id_before_an_interrupted_request(self):
        output = StringIO()
        request_id = "e" * 32

        def interrupted(*command):
            self.assertIn(f"request_id={request_id}", command)
            self.assertIn(f"UG Fitness {self.commit} {request_id}", output.getvalue())
            raise ReleaseError("Simulated transport interruption")

        with patch.object(release, "uuid4", return_value=Mock(hex=request_id)), patch.object(
            release, "run", side_effect=interrupted,
        ), redirect_stdout(output), self.assertRaisesRegex(ReleaseError, "transport interruption"):
            release.watch_deployment(self.commit)
