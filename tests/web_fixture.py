"""Serve the real app over loopback with synthetic users and a disposable schema."""

import argparse
import os
import signal
from contextlib import contextmanager
from unittest.mock import patch

from werkzeug.serving import make_server

from tests.postgres_fixture import SYNTHETIC_DEVICE_SETTINGS, backend, isolated_database


@contextmanager
def web_server(tls=None, *, application=backend, device_settings=SYNTHETIC_DEVICE_SETTINGS):
    with isolated_database() as connect:
        with connect() as conn:
            password_hash = application.generate_password_hash("Synthetic Browser Password 27")
            for username, role in [("staff", "STAFF"), ("admin", "ADMIN")]:
                conn.execute(
                    """INSERT INTO users (username, password_hash, full_name, role)
                    VALUES (%s, %s, %s, %s)""",
                    (username, password_hash, "Synthetic " + username.title(), role),
                )
        with patch.object(application, "get_connection", connect), patch.dict(
            os.environ, device_settings
        ):
            server = make_server("127.0.0.1", 0, application.app, threaded=True, ssl_context=tls)
            try:
                yield server
            finally:
                server.server_close()


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cert")
    parser.add_argument("--key")
    args = parser.parse_args()
    if bool(args.cert) != bool(args.key):
        parser.error("Provide the isolated certificate and key together.")
    tls = (args.cert, args.key) if args.cert else None

    def stop(*_):
        raise SystemExit(0)

    signal.signal(signal.SIGTERM, stop)
    with web_server(tls) as server:
        scheme = "https" if tls else "http"
        print(f"UG_TEST_URL {scheme}://localhost:{server.server_port}", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    run()
