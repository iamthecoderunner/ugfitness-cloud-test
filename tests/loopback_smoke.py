"""Run the smoke contract against an exact deployment ZIP on loopback HTTPS."""

import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch
from zipfile import ZipFile

from package_release import ROOT, deployment_files, package_release
from tests.postgres_fixture import SYNTHETIC_DEVICE_KEYS, SYNTHETIC_DEVICE_SETTINGS
from tests.web_fixture import web_server


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--commit", help="Full SHA to package. Defaults to the checkout's HEAD.")
    args = parser.parse_args()
    revision = args.commit or subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True,
    ).strip()
    with TemporaryDirectory(prefix="ugfitness-smoke-") as directory:
        cert = Path(directory) / "loopback.crt"
        key = Path(directory) / "loopback.key"
        artifact = Path(directory) / "release.zip"
        extracted = Path(directory) / "release"
        files = deployment_files(revision)
        package_release(revision, artifact)
        with ZipFile(artifact) as archive:
            contents = {item.filename for item in archive.infolist() if not item.is_dir()}
            if contents != set(files) | {"release_revision.txt"}:
                raise ValueError("The packaged release differs from the expected allowlist.")
            for filename in files:
                source = subprocess.check_output(["git", "show", f"{revision}:{filename}"], cwd=ROOT)
                if archive.read(filename) != source:
                    raise ValueError(f"Packaged file differs from committed {filename}.")
            archive.extractall(extracted, sorted(contents))
        print(f"Testing exact packaged revision {revision}.", flush=True)
        spec = spec_from_file_location("isolated_packaged_app", extracted / "app.py")
        application = module_from_spec(spec)
        subprocess.run(
            ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
             "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost",
             "-keyout", key, "-out", cert],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        with patch.dict("os.environ", {
            "APP_SECRET_KEY": "ugfitness-packaged-rehearsal-signing-key",
            "PYTHON_DOTENV_DISABLED": "1",
        }, clear=True), patch.dict(sys.modules, {spec.name: application}):
            spec.loader.exec_module(application)
        smoke_key = SYNTHETIC_DEVICE_KEYS["RFID-01"]
        # Earlier committed packages still authenticate with a single shared key.
        device_settings = (
            SYNTHETIC_DEVICE_SETTINGS if hasattr(application, "require_device") else {"DEVICE_API_KEY": smoke_key}
        )
        with web_server((str(cert), str(key)), application=application, device_settings=device_settings) as server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                result = subprocess.run([sys.executable, ROOT / "smoke_test.py"], check=False, env={
                    "SSL_CERT_FILE": str(cert),
                    "BASE_URL": f"https://localhost:{server.server_port}",
                    "SMOKE_USERNAME": "staff",
                    "SMOKE_PASSWORD": "Synthetic Browser Password 27",
                    "SMOKE_REVISION": revision,
                    "DEVICE_API_KEY": smoke_key,
                    "SMOKE_NODE_CODE": "RFID-01",
                }, timeout=90)
            finally:
                server.shutdown()
                thread.join()
            return result.returncode


if __name__ == "__main__":
    sys.exit(main())
