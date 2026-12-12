"""Check the deployed web release with a staff session and optional isolated heartbeat."""

from http.cookiejar import CookieJar
import json
import os
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPCookieProcessor, HTTPRedirectHandler, Request, build_opener


class NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def run_smoke(base, username, password, *, revision=None, device_key=None, node_code=None):
    base = base.rstrip("/")
    target = urlsplit(base)
    if target.scheme != "https" or not target.hostname or target.username is not None or target.path or target.query or target.fragment:
        raise ValueError("Use the exact HTTPS origin for smoke checks.")
    if not username or not password or bool(device_key) != bool(node_code):
        raise ValueError("Provide staff credentials and provide the optional device key and node together.")

    opener = build_opener(HTTPCookieProcessor(CookieJar()), NoRedirects())
    counts = {"passed": 0, "failed": 0, "skipped": 0}

    def get_response(path, method="GET", body=None, headers=None):
        req = Request(
            base + path,
            data=json.dumps(body).encode() if body is not None else None,
            method=method,
            headers={"Content-Type": "application/json", **(headers or {})},
        )
        try:
            with opener.open(req, timeout=15) as response:
                return response.status, response.read(2_000_000)
        except HTTPError as error:
            error.close()
            return error.code, b""
        except (URLError, TimeoutError):
            return 0, b""

    def call(path, method="GET", body=None, headers=None):
        code, raw = get_response(path, method, body, headers)
        try:
            data = json.loads(raw)
        except (UnicodeDecodeError, ValueError):
            data = {}
        return code, data if isinstance(data, dict) else {}

    def check(label, ok, code):
        counts["passed" if ok else "failed"] += 1
        print(("[PASS] " if ok else "[FAIL] ") + label + " → " + str(code))

    for path, marker in (
        ("/", b"loginBox"), ("/floor", b"/api/floor"),
        ("/static/dashboard.js", b"/api/dashboard/live"), ("/static/floor.js", b"snapshot"),
        ("/static/dashboard.css", b".badge"), ("/static/floor.css", b"#people"),
    ):
        code, raw = get_response(path)
        check(path, code == 200 and marker in raw, code)

    code, health = call("/api/health")
    healthy = code == 200 and health.get("status") == "ok" and (
        revision is None or health.get("revision") == revision
    )
    check("health and release identity", healthy, code)
    if revision is not None and not healthy:
        print(f"{counts['passed']} passed, {counts['failed']} failed, {counts['skipped']} skipped")
        return False
    code, body = call("/api/ready")
    check("database readiness", code == 200 and body.get("status") == "ok", code)

    floor_fields = {"people", "crowd", "celsius", "humidity", "sample_label"}
    code, body = call("/api/floor")
    check("anonymous floor display privacy", code == 200 and set(body) == floor_fields | {"feedback"}, code)
    code, body = call("/api/floor?view=remote")
    check("remote Android feed privacy", code == 200 and set(body) == floor_fields | {
        "sample_age_seconds", "recorded_at",
    }, code)
    for path in ("/api/alerts", "/api/occupancy", "/api/dashboard/live"):
        code, _ = call(path)
        check("anonymous " + path, code == 401, code)

    code, body = call("/api/auth/login", "POST", {"username": username, "password": password})
    csrf = body.get("csrf_token")
    check("staff login", code == 200 and body.get("status") == "ok", code)
    for path in ("/api/occupancy", "/api/nodes", "/api/comfort/latest", "/api/occupants/current",
                 "/api/activity/recent", "/api/comfort/history", "/api/alerts", "/api/dashboard/live"):
        code, body = call(path)
        valid = code == 200 and body.get("status") == "ok"
        if path == "/api/alerts":
            alerts = body.get("alerts")
            valid = valid and isinstance(alerts, list) and all(
                isinstance(alert, dict)
                and type(alert.get("id")) is int
                and alert.get("severity") in ("INFO", "WARNING", "CRITICAL")
                and isinstance(alert.get("message"), str)
                and isinstance(alert.get("created_at"), str)
                for alert in alerts
            )
        if path == "/api/dashboard/live":
            occupants = body.get("occupants")
            valid = valid and isinstance(occupants, list) and body.get("occupancy") == len(occupants)
        check(path, valid, code)

    code, _ = call("/api/auth/logout", "POST", headers={"X-CSRF-Token": csrf} if isinstance(csrf, str) else {})
    check("staff logout", code == 200, code)
    code, _ = call("/api/auth/me")
    check("session cleared", code == 401, code)

    if device_key:
        code, _ = call("/api/node-heartbeat", "POST", {})
        check("anonymous heartbeat denied", code == 401, code)
        code, body = call(
            "/api/node-heartbeat", "POST", {"node_code": node_code}, {"X-Device-Key": device_key}
        )
        check("isolated device heartbeat", code == 200 and body.get("node_code") == node_code, code)
    else:
        print("[SKIP] Device heartbeat requires a dedicated staging node.")
        counts["skipped"] += 1

    print(f"{counts['passed']} passed, {counts['failed']} failed, {counts['skipped']} skipped")
    return counts["failed"] == 0


if __name__ == "__main__":
    try:
        passed = run_smoke(
            os.environ.get("BASE_URL", ""),
            os.environ.get("SMOKE_USERNAME"),
            os.environ.get("SMOKE_PASSWORD"),
            revision=os.environ.get("SMOKE_REVISION"),
            device_key=os.environ.get("DEVICE_API_KEY"),
            node_code=os.environ.get("SMOKE_NODE_CODE"),
        )
    except ValueError as error:
        sys.exit(str(error))
    sys.exit(0 if passed else 1)
