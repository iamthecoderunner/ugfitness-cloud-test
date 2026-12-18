"""Create the App Service deployment ZIP from an exact committed revision."""

import argparse
import io
from pathlib import Path
import re
import subprocess
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parent
DEPLOYMENT_FILES = (
    "app.py",
    "requirements.txt",
    "static/dashboard.css",
    "static/dashboard.js",
    "static/floor.css",
    "static/floor.js",
    "templates/dashboard.html",
    "templates/floor.html",
)
DESIGN_ASSETS = ("static/ug-tokens.css", "static/analytics.css")


def deployment_files(commit):
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("Supply the exact full Git commit SHA.")
    if subprocess.check_output(["git", "cat-file", "-t", commit], cwd=ROOT).strip() != b"commit":
        raise ValueError("The selected SHA must identify a Git commit.")
    # Older approved revisions predate the design assets.
    present = subprocess.check_output(
        ["git", "ls-tree", "-r", "--name-only", commit, "--", *DESIGN_ASSETS], cwd=ROOT, text=True,
    ).splitlines()
    return (*DEPLOYMENT_FILES, *(name for name in DESIGN_ASSETS if name in present))


def package_release(commit, destination):
    source = subprocess.check_output(
        ["git", "archive", "--format=zip", commit, "--", *deployment_files(commit)], cwd=ROOT,
    )
    artifact = io.BytesIO(source)
    with ZipFile(artifact, "a", compression=ZIP_DEFLATED) as archive:
        archive.writestr(ZipInfo("release_revision.txt"), commit + "\n")
    with destination.open("xb") as output:
        output.write(artifact.getvalue())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("commit")
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    package_release(args.commit, args.destination)
