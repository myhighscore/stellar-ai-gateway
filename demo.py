#!/usr/bin/env python3
"""The one command: set everything up, start the gateway, and show a paid answer.

    python3 demo.py                    full demonstration, then keep serving the page
    python3 demo.py --serve            only set up and serve
    python3 demo.py --keep-grant       demonstration without the cancel at the end
    python3 demo.py --cancel           cancel the simulated customer's permission
    python3 demo.py --prove-cap        show that Stellar refuses a payment above the cap
    python3 demo.py --prove-cancelled  show that Stellar refuses a payment after a cancel
    python3 demo.py --test             run the automated tests

Uses only Python's standard library, because it runs before anything is installed.
"""

import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "web"
VENV = ROOT / ".venv"
PYTHON = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
MINIMUM_NODE = (22, 12)


def main() -> None:
    parser = argparse.ArgumentParser(description="Pay-as-you-go AI gateway on Stellar testnet")
    choice = parser.add_mutually_exclusive_group()
    for name in ("serve", "keep-grant", "cancel", "prove-cap", "prove-cancelled", "test"):
        choice.add_argument(f"--{name}", action="store_true")
    options = parser.parse_args()

    if sys.version_info < (3, 11):
        sys.exit(
            "Python 3.11 or later is needed. Install it from https://www.python.org/downloads/"
        )
    install_python_packages()

    if options.test:
        sys.exit(run("-m", "pytest", "-q"))
    if options.cancel:
        sys.exit(run("-m", "customer.simulated", "--cancel"))
    if options.prove_cap:
        sys.exit(run("-m", "tools.prove", "--cap"))
    if options.prove_cancelled:
        sys.exit(run("-m", "tools.prove", "--cancelled"))

    build_page()
    if not (ROOT / ".env").exists():
        shutil.copy(ROOT / ".env.example", ROOT / ".env")
    print("Checking testnet accounts")
    if run("-m", "tools.testnet") != 0:
        sys.exit("Could not set up the testnet accounts. Check your connection and try again.")
    serve(show_demo=not options.serve, keep_grant=options.keep_grant)


def run(*arguments: str) -> int:
    return subprocess.run([PYTHON, *arguments], cwd=ROOT).returncode


def install_python_packages() -> None:
    stamp = VENV / "installed.txt"
    wanted = fingerprint([ROOT / "requirements.txt"])
    if stamp.exists() and stamp.read_text() == wanted:
        return
    print("Installing Python packages into .venv")
    if not PYTHON.exists():
        venv.create(VENV, with_pip=True)
    if (
        run(
            "-m",
            "pip",
            "install",
            "--quiet",
            "--disable-pip-version-check",
            "-r",
            "requirements.txt",
        )
        != 0
    ):
        sys.exit("Installing the Python packages failed. The reason is above.")
    stamp.write_text(wanted)


def build_page() -> None:
    sources = [WEB / "index.html", WEB / "package-lock.json", *(WEB / "src").rglob("*.*")]
    stamp = WEB / "dist" / "built.txt"
    wanted = fingerprint(sources)
    if stamp.exists() and stamp.read_text() == wanted:
        return
    npm = require_node()
    print("Building the page")
    for arguments in (["ci", "--no-audit", "--no-fund"], ["run", "build"]):
        if subprocess.run([npm, *arguments, "--loglevel=error"], cwd=WEB).returncode != 0:
            sys.exit("Building the page failed. The reason is above.")
    stamp.write_text(wanted)


def require_node() -> str:
    how_to_fix = "Install Node.js 22.12 or later from https://nodejs.org/ and try again."
    node, npm = shutil.which("node"), shutil.which("npm")
    if not node or not npm:
        sys.exit(f"Node.js was not found. {how_to_fix}")
    version = subprocess.run([node, "--version"], capture_output=True, text=True).stdout.strip()
    if tuple(int(part) for part in re.findall(r"\d+", version)[:2]) < MINIMUM_NODE:
        sys.exit(f"Node.js {version} is too old. {how_to_fix}")
    return npm


def fingerprint(files: list[Path]) -> str:
    """Changes when any of the files changes, so we know when to install or build again."""
    digest = hashlib.sha256()
    for file in sorted(files):
        digest.update(file.read_bytes())
    return digest.hexdigest()


def serve(show_demo: bool, keep_grant: bool) -> None:
    from gateway.settings import load_settings  # standard library only, like this file

    settings = load_settings()
    address = f"http://localhost:{settings.port}"
    if answers(address):
        sys.exit(
            f"Something is already running at {address}. Stop it first, or change PORT in .env."
        )
    gateway = subprocess.Popen([PYTHON, "-m", "gateway.main"], cwd=ROOT)
    try:
        while not answers(address):
            if gateway.poll() is not None:
                sys.exit("The gateway did not start. The reason is above.")
            time.sleep(0.5)
        if show_demo and settings.demo_mode:
            extra = ["--keep-grant"] if keep_grant else []
            if run("-m", "customer.simulated", *extra) != 0:
                sys.exit("The demonstration did not finish. The reason is above.")
        elif show_demo:
            print("The demonstration needs DEMO_MODE=true, so only the gateway was started.")
        print(f"\nThe page is at {address}\nPress Ctrl+C to stop.")
        gateway.wait()
    except KeyboardInterrupt:
        print("\nStopping")
    finally:
        gateway.terminate()
        gateway.wait()


def answers(address: str) -> bool:
    try:
        urllib.request.urlopen(f"{address}/healthz", timeout=2)
        return True
    except urllib.error.HTTPError:
        return True  # something else is using this port
    except OSError:
        return False


if __name__ == "__main__":
    main()
