"""How the gateway starts, and when it refuses to."""

import subprocess
import sys

import pytest

from gateway.main import lock_folder
from gateway.settings import ROOT

HOLD_THE_LOCK = """
import sys, time
from pathlib import Path
from gateway.main import lock_folder
lock_folder(Path(sys.argv[1]))
print("locked", flush=True)
time.sleep(60)
"""


def test_only_one_gateway_runs_in_a_folder(tmp_path):
    command = [sys.executable, "-c", HOLD_THE_LOCK, tmp_path]
    with subprocess.Popen(command, cwd=ROOT, stdout=subprocess.PIPE, text=True) as first:
        assert first.stdout.readline() == "locked\n"
        with pytest.raises(SystemExit, match="already running in this folder.*Ctrl.C"):
            lock_folder(tmp_path)
        first.kill()  # it cannot tidy up, as after a crash
    lock_folder(tmp_path)
