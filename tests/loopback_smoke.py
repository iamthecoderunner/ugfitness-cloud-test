"""Run the full smoke contract against the isolated app on a loopback HTTPS port."""

import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch

from tests.postgres_fixture import backend
from tests.web_fixture import web_server


def main():
    with TemporaryDirectory(prefix="ugfitness-smoke-") as directory:
        cert = Path(directory) / "loopback.crt"
        key = Path(directory) / "loopback.key"
        marker = Path(directory) / "release_revision.txt"
        fixture_revision = "1" * 40
        marker.write_text(fixture_revision + "\n", encoding="ascii")
        subprocess.run(
            ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
             "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost",
             "-keyout", key, "-out", cert],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        with patch.object(backend, "__file__", str(marker.with_name("app.py"))), web_server((str(cert), str(key))) as server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                script = Path(__file__).resolve().parents[1] / "smoke_test.py"
                result = subprocess.run([sys.executable, script], check=False, env={
                    **os.environ,
                    "SSL_CERT_FILE": str(cert),
                    "BASE_URL": f"https://localhost:{server.server_port}",
                    "SMOKE_USERNAME": "staff",
                    "SMOKE_PASSWORD": "Synthetic Browser Password 27",
                    "SMOKE_REVISION": fixture_revision,
                    "DEVICE_API_KEY": "synthetic-browser-device-key",
                    "SMOKE_NODE_CODE": "RFID-01",
                }, timeout=90)
            finally:
                server.shutdown()
                thread.join()
            return result.returncode


if __name__ == "__main__":
    sys.exit(main())
