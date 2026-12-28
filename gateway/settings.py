"""Settings, read from .env. Standard library only, because demo.py also uses this file."""

from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = ROOT / ".env"
TESTNET_PASSPHRASE = "Test SDF Network ; September 2015"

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
    # OpenZeppelin's program, deployed unchanged by us. DECISIONS.md says how to build it again.
    "RECIPIENT_POLICY": "CDG4KCV4A7WEV4RKGJMYCCBCGX7WMQN3H5VOT5UV4IMYJBPYYQE2SKIS",
}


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
    # repr=False keeps secrets out of any printed or logged settings object.
    gateway_secret: str = field(repr=False)
    demo_issuer_secret: str = field(repr=False)
    openai_api_key: str = field(repr=False)
    anthropic_api_key: str = field(repr=False)


def read_env_file(path: Path = ENV_FILE) -> dict[str, str]:
    """Return the NAME=value lines of an .env file, without surrounding quotes."""
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        name, separator, value = line.partition("=")
        if separator and not line.lstrip().startswith("#"):
            values[name.strip()] = value.strip().strip("\"'")
    return values


def load_settings(path: Path = ENV_FILE) -> Settings:
    env = read_env_file(path)
    # An empty value means "not set", so the default applies.
    env = DEFAULTS | {name: value for name, value in env.items() if value}

    delay = int(env["DEMO_DELAY_SECONDS"])
    if not 0 <= delay <= 45:
        raise ValueError("DEMO_DELAY_SECONDS must be between 0 and 45.")
    if env["DEMO_MODE"] not in ("true", "false"):
        raise ValueError("DEMO_MODE must be true or false.")

    return Settings(
        network_passphrase=env["NETWORK_PASSPHRASE"],
        rpc_url=env["RPC_URL"],
        friendbot_url=env["FRIENDBOT_URL"],
        demo_mode=env["DEMO_MODE"] == "true",
        demo_delay_seconds=delay,
        payment_method=env["PAYMENT_METHOD"],
        receiver_address=env.get("RECEIVER_ADDRESS", ""),
        usdc_issuer=env["USDC_ISSUER"],
        host=env["HOST"],
        port=int(env["PORT"]),
        account_wasm_hash=env["ACCOUNT_WASM_HASH"],
        webauthn_verifier=env["WEBAUTHN_VERIFIER"],
        ed25519_verifier=env["ED25519_VERIFIER"],
        spending_limit_policy=env["SPENDING_LIMIT_POLICY"],
        recipient_policy=env["RECIPIENT_POLICY"],
        gateway_secret=env.get("GATEWAY_SECRET", ""),
        demo_issuer_secret=env.get("DEMO_ISSUER_SECRET", ""),
        openai_api_key=env.get("OPENAI_API_KEY", ""),
        anthropic_api_key=env.get("ANTHROPIC_API_KEY", ""),
    )
