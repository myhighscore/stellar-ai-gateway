"""Rules about the code itself."""

import ast
from pathlib import Path
from types import SimpleNamespace

import pytest
from stellar_sdk import Network

from gateway.main import require_testnet
from gateway.settings import DEFAULTS, ROOT, load_settings, read_env_file


def test_only_main_names_a_payment_class():  # A-STR-1
    for path in (ROOT / "gateway").rglob("*.py"):
        # The payment modules may build on each other. The rest knows only what they share.
        if path.name == "main.py" or path.parent.name == "payments":
            continue
        for name in imported_names(path):
            parts = name.split(".")
            if "payments" in parts:
                assert parts[:3] == ["gateway", "payments", "base"], f"{path} imports {name}"
            assert parts[-1] not in ("AllowancePayment", "SmartAccountPayment"), path


def imported_names(path: Path) -> list[str]:
    """Everything that a file imports, together with the module it comes from."""
    names = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names += [name.name for name in node.names]
        if isinstance(node, ast.ImportFrom):
            names += [f"{node.module}.{name.name}" for name in node.names]
    return names


def test_the_gateway_never_mentions_the_receivers_secret():
    for path in (ROOT / "gateway").rglob("*.py"):
        assert "receiver.json" not in path.read_text(encoding="utf-8"), path


def test_mainnet_is_refused(tmp_path):
    env = tmp_path / ".env"
    env.write_text('NETWORK_PASSPHRASE="Public Global Stellar Network ; September 2015"')
    with pytest.raises(SystemExit, match="testnet only"):
        require_testnet(load_settings(env), server=None)


def test_a_server_of_another_network_is_refused():  # NFR-10b
    """Also when NETWORK_PASSPHRASE is right and only RPC_URL is wrong."""
    network = SimpleNamespace(passphrase=Network.PUBLIC_NETWORK_PASSPHRASE)
    server = SimpleNamespace(get_network=lambda: network)
    with pytest.raises(SystemExit, match="RPC_URL is not a Stellar testnet server"):
        require_testnet(load_settings(Path("no such file")), server)


def test_example_settings_match_the_defaults():
    example = read_env_file(ROOT / ".env.example")
    assert {name: example[name] for name in DEFAULTS} == DEFAULTS


def test_an_env_file_from_before_layer_2_still_works(tmp_path):
    env = tmp_path / ".env"
    env.write_text("RECIPIENT_POLICY=\n")  # .env.example had it empty for a while
    settings = load_settings(env)
    assert settings.payment_method == "allowance"
    assert settings.spending_limit_policy == DEFAULTS["SPENDING_LIMIT_POLICY"]
    assert settings.recipient_policy == DEFAULTS["RECIPIENT_POLICY"]


def test_settings_do_not_print_secrets(tmp_path):
    env = tmp_path / ".env"
    env.write_text("OPENAI_API_KEY=very-private\nGATEWAY_SECRET=also-private\n")
    assert "private" not in repr(load_settings(env))
