import json
import os
import sys
import urllib.error
import urllib.request
from http.cookiejar import CookieJar

BASE = os.environ.get("BASE_URL", "").rstrip("/")
username = os.environ.get("SMOKE_USERNAME")
password = os.environ.get("SMOKE_PASSWORD")
device_key = os.environ.get("DEVICE_API_KEY")
node_code = os.environ.get("SMOKE_NODE_CODE")

if not BASE or not username or not password:
    raise SystemExit("Set BASE_URL, SMOKE_USERNAME, and SMOKE_PASSWORD.")
if bool(device_key) != bool(node_code):
    raise SystemExit("Set both DEVICE_API_KEY and SMOKE_NODE_CODE to enable the staging heartbeat.")

jar = CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))

def call(path, method="GET", body=None, headers=None):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(
        BASE + path,
        data=data,
        method=method,
        headers={"Content-Type": "application/json", **(headers or {})},
    )
    try:
        with opener.open(req, timeout=20) as r:
            raw = r.read().decode()
            return r.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        raw = e.read().decode()
        try:
            payload = json.loads(raw)
        except Exception:
            payload = {"raw": raw}
        return e.code, payload

counts = {"passed": 0, "failed": 0, "skipped": 0}


def check(label, ok, detail):
    print(("[PASS] " if ok else "[FAIL] ") + label + " -> " + str(detail))
    counts["passed" if ok else "failed"] += 1
    return ok

passed = True
for path, marker in (("/", "loginBox"), ("/floor", "/api/floor")):
    with opener.open(BASE + path, timeout=20) as page:
        passed &= check(path, page.status == 200 and marker in page.read().decode(), page.status)

code, body = call("/api/health")
passed &= check("health", code == 200 and body.get("status") == "ok", code)

code, body = call("/api/ready")
passed &= check("database readiness", code == 200 and body.get("status") == "ok", code)

code, body = call("/api/floor")
passed &= check("anonymous floor display privacy", code == 200 and set(body) == {"people","crowd","celsius","humidity","sample_label","feedback"}, code)
code, body = call("/api/alerts")
passed &= check("anonymous alert access denied", code == 401, code)
code, body = call("/api/occupancy")
passed &= check("anonymous monitoring denied", code == 401, code)
code, body = call("/api/node-heartbeat", "POST", {})
passed &= check("anonymous heartbeat denied", code == 401, code)

code, body = call("/api/auth/login", "POST", {"username": username, "password": password})
passed &= check("login", code == 200 and body.get("status") == "ok", code)
for path in ["/api/occupancy", "/api/nodes", "/api/comfort/latest", "/api/occupants/current", "/api/activity/recent", "/api/comfort/history", "/api/alerts"]:
    code, body = call(path)
    valid = code == 200 and isinstance(body, dict) and body.get("status") == "ok"
    if path == "/api/alerts" and valid:
        alerts = body.get("alerts")
        valid = isinstance(alerts, list) and all(
            isinstance(alert, dict)
            and isinstance(alert.get("id"), int)
            and alert.get("severity") in ("INFO", "WARNING", "CRITICAL")
            and isinstance(alert.get("message"), str)
            and isinstance(alert.get("created_at"), str)
            for alert in alerts
        )
    passed &= check(path, valid, code)

if device_key:
    code, body = call(
        "/api/node-heartbeat", "POST", {"node_code": node_code}, {"X-Device-Key": device_key}
    )
    passed &= check("staging device heartbeat", code == 200 and body.get("node_code") == node_code, code)
else:
    print("[SKIP] Device heartbeat requires a dedicated staging node.")
    counts["skipped"] += 1

print(f"{counts['passed']} passed, {counts['failed']} failed, {counts['skipped']} skipped")
sys.exit(0 if passed else 1)
