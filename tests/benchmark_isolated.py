"""Measure the committed Flask app against disposable loopback PostgreSQL schemas."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from http.client import HTTPConnection, HTTPException
import json
from math import ceil
import os
import platform
from statistics import median
import subprocess
from threading import Lock, Thread
from time import perf_counter
from unittest.mock import patch

from werkzeug.serving import WSGIRequestHandler, make_server

from tests.postgres_fixture import SYNTHETIC_DEVICE_KEYS, SYNTHETIC_DEVICE_SETTINGS, backend, isolated_database


PASSWORD = "Synthetic benchmark staff password"
UIDS = [f"FA:CE:60:{number:02X}" for number in range(1, 29)]


class QuietRequests(WSGIRequestHandler):
    def log_request(self, *args, **kwargs):
        pass


def seed(connection, rows):
    connection.execute(
        "INSERT INTO users (username,password_hash,full_name,role) VALUES ('benchmark',%s,'Fixture','STAFF')",
        (backend.generate_password_hash(PASSWORD),),
    )
    with connection.cursor() as cursor:
        cursor.executemany(
            "INSERT INTO members(member_code,full_name) VALUES (%s,'Synthetic member')",
            [(uid,) for uid in UIDS],
        )
    connection.execute("""
        INSERT INTO rfid_credentials(uid,card_type,status,member_id)
        SELECT member_code,'PERMANENT','ACTIVE',id FROM members
        """)
    connection.execute("""
        INSERT INTO visits(member_id,credential_id,visit_status,check_in_at,check_out_at,exit_method)
        SELECT card.member_id,card.id,'CLOSED',now()-interval '2 hours',now()-interval '1 hour','RFID'
        FROM (SELECT member_id,id FROM rfid_credentials ORDER BY id LIMIT 1) card, generate_series(1,%s)
        """, (rows,))
    connection.execute("""
        INSERT INTO rfid_scan_events(node_id,uid,result_code,message,scanned_at)
        SELECT id,'FA:CE:70:01','CHECK_OUT','Synthetic history',now()-g*interval '15 seconds'
        FROM iot_nodes, generate_series(1,%s) AS g WHERE node_code='RFID-01'
        """, (rows,))
    connection.execute("""
        INSERT INTO comfort_readings(node_id,temperature_c,humidity_percent,recorded_at)
        SELECT id,24+(g %% 6),55+(g %% 10),now()-g*interval '15 seconds'
        FROM iot_nodes, generate_series(1,%s) AS g WHERE node_code='COMFORT-01'
        """, (rows,))


def call(port, path, *, payload=None, headers=None):
    start = perf_counter()
    client = HTTPConnection("127.0.0.1", port, timeout=8)
    try:
        if payload is None:
            client.request("GET", path, headers=headers or {})
        else:
            client.request("POST", path, body=json.dumps(payload),
                           headers={"Content-Type": "application/json", **(headers or {})})
        response = client.getresponse()
        data = json.loads(response.read())
        return (perf_counter() - start) * 1000, response.status, data
    except (OSError, HTTPException, ValueError):
        return (perf_counter() - start) * 1000, 0, {}
    finally:
        client.close()


def latency(values):
    if not values:
        return {}
    ordered = sorted(values)
    return {"median_ms": round(median(ordered), 2), "p95_ms": round(ordered[ceil(len(ordered) * .95) - 1], 2)}


def dataset(rows):
    with isolated_database() as connect:
        with connect() as connection:
            seed(connection, rows)
            version = connection.execute("SHOW server_version").fetchone()[0]
        lock = Lock()
        active = peak = 0
        connection_times = []

        @contextmanager
        def tracked_connection():
            nonlocal active, peak
            started = perf_counter()
            with connect() as connection:
                with lock:
                    connection_times.append((perf_counter() - started) * 1000)
                    active += 1
                    peak = max(peak, active)
                try:
                    yield connection
                finally:
                    with lock:
                        active -= 1

        with patch.object(backend, "get_connection", tracked_connection), patch.dict(
            os.environ, SYNTHETIC_DEVICE_SETTINGS,
        ):
            with make_server("127.0.0.1", 0, backend.app, threaded=True, request_handler=QuietRequests) as server:
                worker = Thread(target=server.serve_forever, daemon=True)
                worker.start()
                try:
                    port = server.server_port

                    def login(_):
                        return call(port, "/api/auth/login", payload={"username": "benchmark", "password": PASSWORD})

                    status, session = login(0)[1:]
                    if status != 200:
                        raise RuntimeError("The synthetic benchmark account could not sign in.")
                    bearer = {"Authorization": "Bearer " + session["token"]}

                    def scan(index):
                        return call(port, "/api/rfid-scan", payload={"node_code": "RFID-01", "uid": UIDS[index]},
                                    headers={"X-Device-Key": SYNTHETIC_DEVICE_KEYS["RFID-01"]})

                    def measure(label, count, clients, operation, expected):
                        nonlocal peak
                        connection_times.clear()
                        peak = 0
                        started = perf_counter()
                        with ThreadPoolExecutor(clients) as pool:
                            results = list(pool.map(operation, range(count)))
                        last = perf_counter()
                        failures = sum(not expected(code, payload) for _, code, payload in results)
                        return {
                            "case": label, "requests": count, "clients": clients,
                            "wall_seconds": round(last - started, 3),
                            **latency([elapsed for elapsed, _, _ in results]),
                            "errors": failures, "error_percent": round(100 * failures / count, 2),
                            "db_connections": len(connection_times), "peak_db_connections": peak,
                            "libpq_open": latency(connection_times),
                            "outcomes": dict(Counter(
                                str(code) + " " + payload.get("result", payload.get("status", ""))
                                for _, code, payload in results
                            )),
                        }

                    cases = [
                        ("Staff login", 12, 1, login, lambda c, p: c == 200 and "token" in p),
                        ("Staff login burst", 12, 4, login, lambda c, p: c == 200 and "token" in p),
                        ("Dashboard live", 36, 1, lambda _: call(port, "/api/dashboard/live", headers=bearer),
                         lambda c, p: c == 200 and p["occupancy"] == len(p["occupants"])),
                        ("Dashboard live burst", 64, 8, lambda _: call(port, "/api/dashboard/live", headers=bearer),
                         lambda c, p: c == 200 and p["occupancy"] == len(p["occupants"])),
                        ("Public remote floor", 36, 1, lambda _: call(port, "/api/floor?view=remote"),
                         lambda c, p: c == 200 and "people" in p and "feedback" not in p),
                        ("Environmental history", 24, 4, lambda _: call(
                            port, "/api/comfort/history?hours=168&bucket_minutes=15&limit=1000", headers=bearer),
                         lambda c, p: c == 200 and bool(p["readings"])),
                        ("RFID distinct cards", 8, 1, scan, lambda c, p: c == 200 and p.get("result") == "CHECK_IN"),
                        ("RFID same reader burst", 16, 8, lambda i: scan(i + 8),
                         lambda c, p: c == 200 and p.get("result") == "CHECK_IN"),
                        ("RFID repeated-card burst", 8, 8, lambda _: scan(24),
                         lambda c, p: c == 200 and (p.get("result") == "CHECK_IN" or p["status"] == "ignored")),
                    ]
                    measurements = [measure(*case) for case in cases]
                finally:
                    server.shutdown()
                    worker.join()
        with connect() as connection:
            opens = connection.execute("SELECT count(*) FROM visits WHERE visit_status='OPEN'").fetchone()[0]
        return {
            "initial_closed_visits": rows, "initial_scan_events": rows, "initial_comfort_samples": rows,
            "members_with_cards": len(UIDS), "final_open_visits": opens,
            "postgresql": version, "cases": measurements,
        }


def main():
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    results = [dataset(rows) for rows in (250, 5000)]
    print(json.dumps({
        "revision": revision, "python": platform.python_version(), "platform": platform.platform(),
        "transport": "Threaded Werkzeug HTTP and libpq over loopback. No connection pool.",
        "datasets": results,
    }, indent=2))
    if any(result["final_open_visits"] != 25 or any(case["errors"] for case in result["cases"])
           for result in results):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
