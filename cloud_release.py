"""Run from the reviewed checkout in an authorized operator's private terminal."""

import argparse
from datetime import datetime, timezone
import getpass
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from uuid import uuid4
import warnings

import psycopg

from recover_admin import RecoveryError, find_admin, private_database_values
from release_schema import ReleaseError, apply_migration, check_database, check_login_migration
from smoke_test import run_smoke

ROOT = Path(__file__).resolve().parent
GROUP = "UGFitness-Capstone"
APP = "ugfitness-capstone-api"
SERVER = "ugfitness-capstone-db"
APP_HOST = "ugfitness-capstone-api-bmghfufsejfbcvfc.japaneast-01.azurewebsites.net"
DB_HOST = "ugfitness-capstone-db.postgres.database.azure.com"
DATABASE = "postgres"
REPO = "iamthecoderunner/ugfitness-cloud-test"
REMOTE = "https://github.com/" + REPO + ".git"
BRANCH = "release/integrated-defense-candidate"
WORKFLOW = "main_ugfitness-capstone-api.yml"
WORKFLOW_NAME = "Build and deploy Python app to Azure Web App - ugfitness-capstone-api"
BASELINE = "3343ac275e4261a7c14548ea0715973ae3d5355d"
ROLLBACK_RUN = 48972522411
LOGIN_MIGRATION = "migrations/002_login_failures.sql"
APPROVED_LOGIN_MIGRATION_BLOB = "02c4608334b994185d47d0fe4ada6b07f71158f1"


def run(*args, timeout=60):
    if args[0] == "az" and sys.platform == "win32":
        args = ("az.cmd", *args[1:])
    try:
        return subprocess.run(
            args, cwd=ROOT, capture_output=True, text=True, check=True, timeout=timeout,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
        raise ReleaseError(f"{' '.join(args[:3])} failed. Check authorized access and the command status.") from None


def json_output(*args):
    try:
        return json.loads(run(*args))
    except ValueError:
        raise ReleaseError(f"{' '.join(args[:3])} returned unexpected metadata.") from None


def verify_candidate(commit):
    if run("git", "rev-parse", "HEAD") != commit or run("git", "status", "--porcelain", "--untracked-files=no"):
        raise ReleaseError("Check out the exact reviewed commit with a clean tracked working tree.")
    run("git", "merge-base", "--is-ancestor", BASELINE, commit)
    remote_ref = run("git", "ls-remote", REMOTE, "refs/heads/" + BRANCH).split()
    if not remote_ref or remote_ref[0] != commit:
        raise ReleaseError("The selected commit differs from the published integrated release branch.")


def requires_login_migration(commit):
    entry = run("git", "ls-tree", commit, "--", LOGIN_MIGRATION)
    if entry:
        if entry.split() != ["100644", "blob", APPROVED_LOGIN_MIGRATION_BLOB, LOGIN_MIGRATION]:
            raise ReleaseError("The candidate's migration 002 differs from the approved source.")
        return True
    if "login_failures" in run("git", "show", f"{commit}:app.py"):
        raise ReleaseError("The candidate requires the approved migration 002 source.")
    return False


def verify_app():
    app = json_output(
        "az", "webapp", "show", "-g", GROUP, "-n", APP, "--only-show-errors", "-o", "json",
        "--query", "{host:defaultHostName,https:httpsOnly,state:state}",
    )
    if app != {"host": APP_HOST, "https": True, "state": "Running"}:
        raise ReleaseError("The Azure app hostname, HTTPS policy, or running state differs from the release target.")


def verify_restore_window():
    server = json_output(
        "az", "postgres", "flexible-server", "show", "-g", GROUP, "-n", SERVER,
        "--only-show-errors", "-o", "json",
        "--query", "{host:fullyQualifiedDomainName,state:state,earliest:backup.earliestRestoreDate,days:backup.backupRetentionDays}",
    )
    if server.get("host") != DB_HOST or server.get("state") != "Ready":
        raise ReleaseError("The Azure PostgreSQL server identity or ready state differs from the release target.")
    try:
        earliest = datetime.fromisoformat(server["earliest"].replace("Z", "+00:00"))
        if earliest.utcoffset() is None or earliest >= datetime.now(timezone.utc) or int(server["days"]) < 1:
            raise ValueError
    except (KeyError, TypeError, ValueError, AttributeError):
        raise ReleaseError("Azure did not confirm a PostgreSQL point-in-time restore window.") from None
    print(f"Azure PostgreSQL restore window starts at {earliest.isoformat()} with {server['days']} retention days.")


def verify_rollback(run_id):
    record = json_output(
        "gh", "run", "view", str(run_id), "--repo", REPO,
        "--json", "conclusion,displayTitle,event,headBranch,headSha,workflowName",
    )
    if (
        record.get("conclusion") != "success"
        or record.get("headBranch") != "main"
        or record.get("workflowName") != WORKFLOW_NAME
        or not re.fullmatch(r"[0-9a-f]{40}", record.get("headSha") or "")
    ):
        raise ReleaseError("The rollback run does not identify a verified successful main deployment.")

    revision = record["headSha"]
    if record.get("event") == "workflow_dispatch":
        deployment = re.fullmatch(r"UG Fitness ([0-9a-f]{40}) [0-9a-f]{32}", record.get("displayTitle") or "")
        if not deployment:
            raise ReleaseError("The rollback dispatch title does not identify the exact packaged revision.")
        revision = deployment[1]
        source_tree = run("git", "rev-parse", revision + "^{tree}")
        workflow_tree = run("git", "rev-parse", record["headSha"] + "^{tree}")
        if source_tree != workflow_tree:
            raise ReleaseError("The rollback package tree differs from the workflow's main tree.")
    elif record.get("event") != "push":
        raise ReleaseError("The rollback run has an unexpected trigger.")
    if run_id == ROLLBACK_RUN and revision != BASELINE:
        raise ReleaseError("The default rollback run does not identify the recorded production revision.")
    print(f"Rollback workflow run {run_id}, packaged revision {revision}.")


def database_connection(*, read_only, database_env=None):
    if os.environ.get("PGHOSTADDR") or os.environ.get("PGSERVICE"):
        raise ReleaseError("Clear PGHOSTADDR and PGSERVICE before connecting.")
    if database_env is None:
        user = os.environ.get("PGUSER")
        if not user:
            raise ReleaseError("Select the approved database .env or set PGUSER for the intended operator.")
        login = {"user": user}
    else:
        values = private_database_values(database_env)
        if (values.get("DBHOST", DB_HOST), values.get("DBNAME", DATABASE), values.get("DBPORT", "5432")) != (
            DB_HOST, DATABASE, "5432"
        ):
            raise ReleaseError("The private database .env differs from the approved production database target.")
        login = {"user": values["DBUSER"], "password": values["DBPASSWORD"]}
    options = "-c search_path=public"
    if read_only:
        options += " -c default_transaction_read_only=on"
    return psycopg.connect(
        host=DB_HOST, dbname=DATABASE, port=5432, **login,
        sslmode="verify-full", sslrootcert=os.environ.get("PGSSLROOTCERT", "system"),
        gssencmode="disable",
        connect_timeout=8, application_name="ugfitness-release", options=options, autocommit=True,
    )


def read_database(*, admin=None, list_admins=False, require_migration=False, app_db_role=None, database_env=None):
    with database_connection(read_only=True, database_env=database_env) as conn, conn.transaction():
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        conn.execute("SET LOCAL statement_timeout = '30s'")
        report = check_database(conn, DATABASE, require_migration=require_migration)
        if app_db_role is not None:
            check_login_migration(conn, "public", app_db_role)
            print("Migration 002 schema, indexes and App Service role privileges verified read-only.")
        if admin:
            account_id, _ = find_admin(conn, admin)
            print(f"Exact active administrator ID {account_id} confirmed.")
        if list_admins:
            for account_id, username in conn.execute(
                "SELECT id, username FROM users WHERE role='ADMIN' AND active ORDER BY id"
            ):
                print(f"Active administrator ID {account_id}, username {username!r}")
    print(
        f"PostgreSQL {report.version // 10000}.{report.version % 10000}, "
        f"{report.active_admins} active administrator(s), {report.inverted_memberships} inverted membership window(s), "
        f"{report.unrecognized_active_uids} unrecognized active or available UID(s)."
    )
    if report.unapplied_indexes:
        print(f"Pending additive indexes: {', '.join(report.unapplied_indexes)}.")
    return report


def preflight(args, *, app_db_role=None):
    verify_candidate(args.commit)
    verify_app()
    verify_restore_window()
    verify_rollback(args.rollback_run)
    report = read_database(admin=args.admin, list_admins=args.list_admins,
                           require_migration=args.action == "deploy",
                           app_db_role=app_db_role, database_env=args.database_env)
    print(f"Read-only preflight passed for {args.commit}.")
    return report


def verify_main_tree(commit):
    reviewed_tree = run("git", "rev-parse", commit + "^{tree}")
    main_tree = run("gh", "api", f"repos/{REPO}/commits/main", "--jq", ".commit.tree.sha")
    if reviewed_tree != main_tree:
        raise ReleaseError("The reviewed candidate tree is not the tree on main. Obtain merge approval first.")


def confirm(phrase):
    if not (sys.stdin.isatty() and sys.stderr.isatty()):
        raise ReleaseError("Run production actions interactively from a private terminal.")
    if input(f"Type {phrase!r} to authorize this production action: ") != phrase:
        raise ReleaseError("Authorization did not match.")


def migrate(commit, *, database_env=None):
    confirm(f"MIGRATE {DB_HOST}/{DATABASE} {commit}")
    verify_restore_window()
    with database_connection(read_only=False, database_env=database_env) as conn:
        apply_migration(conn, DATABASE)
    print("Additive indexes verified.")


def watch_deployment(commit):
    request_id = uuid4().hex
    title = f"UG Fitness {commit} {request_id}"
    print(f"Deployment request {title}. Check Actions for this title before retrying.", flush=True)
    run("gh", "workflow", "run", WORKFLOW, "--repo", REPO, "--ref", "main",
        "-f", f"candidate_sha={commit}", "-f", f"request_id={request_id}")
    print("GitHub accepted the dispatch request.", flush=True)
    for _ in range(30):
        runs = json_output(
            "gh", "run", "list", "--repo", REPO, "--workflow", WORKFLOW, "--branch", "main",
            "--event", "workflow_dispatch", "--limit", "30", "--json", "databaseId,displayTitle",
        )
        matches = [entry["databaseId"] for entry in runs if entry.get("displayTitle") == title]
        if len(matches) == 1:
            run_id = str(matches[0])
            print(f"Watching https://github.com/{REPO}/actions/runs/{run_id}", flush=True)
            run("gh", "run", "watch", run_id, "--repo", REPO, "--exit-status", timeout=1800)
            return
        if len(matches) > 1:
            raise ReleaseError("More than one workflow matched the request ID. Verify Actions before retrying.")
        time.sleep(3)
    raise ReleaseError("The dispatched run has not appeared. Check Actions using the printed request ID.")


def smoke(commit, username):
    if not (sys.stdin.isatty() and sys.stderr.isatty()):
        raise ReleaseError("Run authenticated smoke checks from a private terminal.")
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        password = getpass.getpass("Staff smoke password: ")
    if not run_smoke("https://" + APP_HOST, username, password, revision=commit):
        raise ReleaseError("Production smoke checks failed. Review the observed release before taking further action.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("preflight", "migrate", "deploy", "release", "smoke"))
    parser.add_argument("--commit", required=True, help="Full SHA of the reviewed candidate")
    parser.add_argument("--admin", help="Exact active administrator username")
    parser.add_argument("--database-env", type=Path, help="Approved private database .env file")
    parser.add_argument("--app-db-role", help="Effective database role from the App Service TLS probe")
    parser.add_argument("--list-admins", action="store_true", help="Show active administrator IDs and usernames in a private terminal")
    parser.add_argument("--rollback-run", type=int, default=ROLLBACK_RUN)
    args = parser.parse_args()

    if not re.fullmatch(r"[0-9a-f]{40}", args.commit) or args.rollback_run <= 0:
        parser.error("Provide a full lowercase commit SHA and a positive rollback run ID.")
    if args.action in {"deploy", "release", "smoke"} and not args.admin:
        parser.error("Provide the exact active administrator username with --admin.")
    if args.list_admins and (args.action != "preflight" or not sys.stdout.isatty()):
        parser.error("List administrators only during preflight in a private terminal.")

    try:
        if args.action == "smoke":
            verify_app()
            smoke(args.commit, args.admin)
            return
        app_db_role = None
        if args.action in {"release", "deploy"} or (args.action == "preflight" and args.app_db_role is not None):
            if requires_login_migration(args.commit):
                if not args.app_db_role or not args.app_db_role.strip():
                    raise ReleaseError("Set --app-db-role to the effective role verified in App Service.")
                app_db_role = args.app_db_role
        report = preflight(args, app_db_role=app_db_role)
        if args.action in {"release", "deploy"}:
            verify_main_tree(args.commit)
        if args.action in {"release", "migrate"} and report.unapplied_indexes:
            migrate(args.commit, database_env=args.database_env)
        if args.action in {"release", "deploy"}:
            confirm(f"DEPLOY {APP} {args.commit}")
            read_database(admin=args.admin, require_migration=True,
                          app_db_role=app_db_role, database_env=args.database_env)
            verify_main_tree(args.commit)
            watch_deployment(args.commit)
            smoke(args.commit, args.admin)
    except (ReleaseError, RecoveryError, ValueError) as error:
        sys.exit(str(error))
    except (EOFError, KeyboardInterrupt, getpass.GetPassWarning):
        sys.exit("Operator input interrupted. Verify any already dispatched run before retrying.")
    except psycopg.Error as error:
        sys.exit(f"PostgreSQL release check failed ({type(error).__name__}). Verify target, permissions and locks.")


if __name__ == "__main__":
    main()
