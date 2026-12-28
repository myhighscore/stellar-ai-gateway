"""How demo.py and the gateway start and stop, and when they refuse to start."""

import ast
import os
import signal
import socket
import subprocess
import sys
import urllib.request
from types import SimpleNamespace

import pytest

import demo
from gateway.main import lock_folder, require_right_clock
from gateway.settings import ROOT, load_settings


def test_an_older_python_can_read_demo_py():
    """There, demo.py has to say which Python is needed."""
    source = (ROOT / "demo.py").read_text(encoding="utf-8")
    first_import = next(
        node
        for node in ast.parse(source, feature_version=(3, 8)).body
        if isinstance(node, ast.ImportFrom)
    )
    assert (first_import.module, first_import.names[0].name) == ("__future__", "annotations")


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


RUN_A_PROGRAM = """
import sys, demo
demo.stop_on_signals()
demo.run(sys.executable, "-c", "import os, time; print(os.getpid(), flush=True); time.sleep(60)")
"""


@pytest.mark.skipif(os.name == "nt", reason="Windows ends a program without telling it")
@pytest.mark.parametrize("name", ["SIGTERM", "SIGINT"])
def test_a_stopped_demo_leaves_no_program_behind(name):
    command = [sys.executable, "-c", RUN_A_PROGRAM]
    pipes = {"stdout": subprocess.PIPE, "stderr": subprocess.DEVNULL}
    with subprocess.Popen(command, cwd=ROOT, text=True, **pipes) as running:
        its_program = int(running.stdout.readline())
        running.send_signal(getattr(signal, name))
        running.wait(timeout=20)
    with pytest.raises(ProcessLookupError):
        os.kill(its_program, 0)


def test_a_program_that_does_not_speak_http_is_noticed():
    with socket.create_server(("127.0.0.1", 0)) as other:
        port = other.getsockname()[1]
        assert demo.is_in_use(port)
    assert not demo.is_in_use(port)


@pytest.fixture
def proxies(monkeypatch):
    """The computer's own proxy variables, taken away for one test."""
    for name in os.environ:
        if name.lower().endswith("_proxy"):
            monkeypatch.delenv(name)
    return monkeypatch


def test_our_own_gateway_is_reached_without_the_proxy(proxies):
    proxies.setenv("http_proxy", "http://proxy.example:3128")
    proxies.setenv("NO_PROXY", ".example")
    demo.reach_ourselves_without_a_proxy()
    for host in ("localhost:8000", "127.0.0.1", "intranet.example"):
        assert urllib.request.proxy_bypass_environment(host), host
    assert not urllib.request.proxy_bypass_environment("friendbot.stellar.org")


@pytest.mark.parametrize("before", [{}, {"http_proxy": "http://proxy.example", "no_proxy": "*"}])
def test_other_proxy_settings_stay_as_they_are(proxies, before):
    for name, value in before.items():
        proxies.setenv(name, value)
    demo.reach_ourselves_without_a_proxy()
    assert urllib.request.getproxies_environment() == {
        name.removesuffix("_proxy").replace("no_proxy", "no"): value
        for name, value in before.items()
    }


@pytest.mark.parametrize(
    ("line", "allowed"),
    [
        ("PORT=abc", "a whole number from 1 to 65535"),
        ("PORT=99999", "a whole number from 1 to 65535"),
        ("DEMO_DELAY_SECONDS=x", "a whole number from 0 to 45"),
        ("DEMO_DELAY_SECONDS=60", "a whole number from 0 to 45"),
        ("DEMO_MODE=yes", "true or false"),
    ],
)
def test_a_wrong_value_in_the_env_file_is_named(tmp_path, line, allowed):
    env = tmp_path / ".env"
    env.write_text(line)
    with pytest.raises(SystemExit) as end:
        load_settings(env)
    assert end.value.code == f"{line} in .env is not allowed. It must be {allowed}."


def test_an_env_file_saved_by_a_windows_program(tmp_path):
    env = tmp_path / ".env"
    env.write_text("PORT=8010\nDEMO_MODE=False\n", encoding="utf-8-sig", newline="\r\n")
    settings = load_settings(env)
    assert (settings.port, settings.demo_mode) == (8010, False)
    env.write_text("PORT=8010\n", encoding="utf-16")
    with pytest.raises(SystemExit, match="Save As.*UTF-8"):
        load_settings(env)


@pytest.mark.parametrize("slow_by", [31, 120])
def test_a_slow_clock_is_noticed(monkeypatch, slow_by):
    ledger = SimpleNamespace(close_time=1_000_000)
    monkeypatch.setattr("time.time", lambda: ledger.close_time - slow_by + 0.9)
    with pytest.raises(SystemExit, match=f"at least {slow_by} seconds slow.*Set the clock"):
        require_right_clock(SimpleNamespace(get_latest_ledger=lambda: ledger))


@pytest.mark.parametrize("ahead_by", [-30, 0, 3600])
def test_a_clock_that_is_right_or_seems_fast_is_accepted(monkeypatch, ahead_by):
    ledger = SimpleNamespace(close_time=1_000_000)
    monkeypatch.setattr("time.time", lambda: ledger.close_time + ahead_by)
    require_right_clock(SimpleNamespace(get_latest_ledger=lambda: ledger))
