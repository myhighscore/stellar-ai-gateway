"""What demo.py and the programs that it starts share: the settings in .env, and the locks in data/.

Standard library only, because demo.py runs before anything is installed.
"""

import sqlite3
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
ENV_FILE = ROOT / ".env"
TESTNET_PASSPHRASE = "Test SDF Network ; September 2015"
PAYMENT_METHODS = ("allowance", "smart_account")

DEFAULTS = {
    "NETWORK_PASSPHRASE": TESTNET_PASSPHRASE,
    "RPC_URL": "https://soroban-testnet.stellar.org",
    "FRIENDBOT_URL": "https://friendbot.stellar.org",
    "DEMO_MODE": "true",
    "DEMO_DELAY_SECONDS": "0",
    "PAYMENT_METHOD": "allowance",
    "USDC_ISSUER": "GBBD47IF6LWK7P7MDEVSCWR7DPUWV3NY3DTQEVFL4NAT4AQH3ZLLFLA5",
    "HOST": "127.0.0.1",
    "PORT": "8000",
    "ACCOUNT_WASM_HASH": "c514d35ea67eaea9bfc1fb3327854c0c06111bc1ddebd4fe217c504c1004b9e1",
    "WEBAUTHN_VERIFIER": "CC7EKIHQP3TN4CARQDND6CEOY2UXLWWC2X5GHTD5NLAT7BG5GPZIOM3F",
    "ED25519_VERIFIER": "CAAVTMCBXEIBPR64EAASKFXERVPYFZA2JYP5A3BG6PESWEFUJX5IHKN4",
    "SPENDING_LIMIT_POLICY": "CC3CEYQAP6NPNFIYSWL5MVZRCPJZGWX4XO7WDEJOUVGO2FZX5OONYPA5",
    # OpenZeppelin's program, deployed unchanged by us. docs/project/DECISIONS.md says how to
    # build it again.
    "RECIPIENT_POLICY": "CDG4KCV4A7WEV4RKGJMYCCBCGX7WMQN3H5VOT5UV4IMYJBPYYQE2SKIS",
    "PRICE_MAX_AGE_SECONDS": "900",
    "ANSWERS_PER_PAYMENT": "1",
    "PAY_AFTER_SECONDS": "60",
}

# Never closed, so that a lock lasts as long as this process.
_locks: dict[Path, sqlite3.Connection] = {}


@dataclass(frozen=True)
class Settings:
    network_passphrase: str
    rpc_url: str
    friendbot_url: str
    demo_mode: bool
    demo_delay_seconds: int
    payment_method: str
    receiver_address: str
    usdc_issuer: str
    host: str
    port: int
    account_wasm_hash: str
    webauthn_verifier: str
    ed25519_verifier: str
    spending_limit_policy: str
    recipient_policy: str
    price_max_age_seconds: int
    answers_per_payment: int
    pay_after_seconds: int
    # repr=False keeps secrets out of any printed or logged settings object.
    gateway_secret: str = field(repr=False)
    demo_issuer_secret: str = field(repr=False)
    openai_api_key: str = field(repr=False)
    anthropic_api_key: str = field(repr=False)


def env_file_lines(path: Path = ENV_FILE) -> list[str]:
    """Windows programs may put an invisible mark before the first line. utf-8-sig skips it."""
    try:
        text = path.read_text(encoding="utf-8-sig")
        # ">>" in Windows PowerShell adds lines with an empty byte after each letter.
        return text.replace("\0", "").splitlines()
    except UnicodeDecodeError:  # such as UTF-16, which ">" writes in Windows PowerShell
        raise SystemExit(
            "The file .env is not saved as UTF-8 text, so it cannot be read. Open it in an editor, "
            "such as Notepad, choose Save As, and select the encoding UTF-8."
        ) from None


def read_env_file(path: Path = ENV_FILE) -> dict[str, str]:
    """Return the NAME=value lines of an .env file, without surrounding quotes or "export"."""
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for line in env_file_lines(path):
        name, separator, value = line.partition("=")
        if separator and not line.lstrip().startswith("#"):
            name = name.strip().removeprefix("export ").strip()
            values[name] = value.strip().strip("\"'")
    return values


def whole_number(env: dict[str, str], name: str, lowest: int, highest: int) -> int:
    value = env[name]
    if not value.isdecimal() or not lowest <= int(value) <= highest:
        raise not_allowed(name, value, f"a whole number from {lowest} to {highest}")
    return int(value)


def not_allowed(name: str, value: str, allowed: str) -> SystemExit:
    """Raise what this returns. Python then prints the text and ends with exit code 1."""
    return SystemExit(f"{name}={value} in .env is not allowed. It must be {allowed}.")


def load_settings(path: Path = ENV_FILE) -> Settings:
    env = read_env_file(path)
    # An empty value means "not set", so the default applies.
    env = DEFAULTS | {name: value for name, value in env.items() if value}

    demo_mode = env["DEMO_MODE"].lower()
    if demo_mode not in ("true", "false"):
        raise not_allowed("DEMO_MODE", env["DEMO_MODE"], "true or false")
    if env["PAYMENT_METHOD"] not in PAYMENT_METHODS:
        raise not_allowed("PAYMENT_METHOD", env["PAYMENT_METHOD"], " or ".join(PAYMENT_METHODS))

    return Settings(
        network_passphrase=env["NETWORK_PASSPHRASE"],
        rpc_url=env["RPC_URL"],
        friendbot_url=env["FRIENDBOT_URL"],
        demo_mode=demo_mode == "true",
        demo_delay_seconds=whole_number(env, "DEMO_DELAY_SECONDS", 0, 45),
        payment_method=env["PAYMENT_METHOD"],
        receiver_address=env.get("RECEIVER_ADDRESS", ""),
        usdc_issuer=env["USDC_ISSUER"],
        host=env["HOST"],
        port=whole_number(env, "PORT", 1, 65535),
        account_wasm_hash=env["ACCOUNT_WASM_HASH"],
        webauthn_verifier=env["WEBAUTHN_VERIFIER"],
        ed25519_verifier=env["ED25519_VERIFIER"],
        spending_limit_policy=env["SPENDING_LIMIT_POLICY"],
        recipient_policy=env["RECIPIENT_POLICY"],
        price_max_age_seconds=whole_number(env, "PRICE_MAX_AGE_SECONDS", 1, 3600),
        answers_per_payment=whole_number(env, "ANSWERS_PER_PAYMENT", 1, 20),
        pay_after_seconds=whole_number(env, "PAY_AFTER_SECONDS", 5, 3600),
        gateway_secret=env.get("GATEWAY_SECRET", ""),
        demo_issuer_secret=env.get("DEMO_ISSUER_SECRET", ""),
        openai_api_key=env.get("OPENAI_API_KEY", ""),
        anthropic_api_key=env.get("ANTHROPIC_API_KEY", ""),
    )


def lock_folder(folder: Path, name: str = "gateway.lock") -> None:
    """Stop here if another process holds this lock. It is free again when that process ends.

    The gateway holds gateway.lock, and before it the step that makes the accounts. Two gateways
    would collect the same open payments, and charge one answer twice. demo.py has a lock of its
    own, because the programs that it starts need gateway.lock, and can go on without it.
    """
    file = folder / name
    if file in _locks:
        return
    folder.mkdir(exist_ok=True)
    file.touch()  # if we may not write it, this error names the file. SQLite's does not
    # SQLite locks a file in the way of each system, which frees it when the process ends.
    lock = sqlite3.connect(file, timeout=0, isolation_level=None)
    try:
        lock.execute("BEGIN EXCLUSIVE")
    except sqlite3.OperationalError as error:
        if error.sqlite_errorcode != sqlite3.SQLITE_BUSY:
            raise
        raise SystemExit(
            "A gateway is already running in this folder, or another start is still setting it up. "
            "Use that one, or stop it with Ctrl+C in its window and try again. If its window is "
            "gone, try again in a minute. If that does not help, restart the computer."
        ) from None
    _locks[file] = lock


def no_permission(error: PermissionError) -> SystemExit:
    """Raise what this returns. Most often, an earlier start with sudo has made root the owner."""
    return SystemExit(
        f"Your user may not read or write {error.filename}, for example because of an earlier "
        "start with sudo. Make the folder yours again, then run the same command without sudo:\n"
        f'    sudo chown -R $USER "{ROOT}"\n'
        "On Windows, close other programs that use the file, or clone the project again into a "
        "folder of your own."
    )
