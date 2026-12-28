"""Read settings, pick the payment method, and start the server."""

import argparse
import dataclasses
import json
import logging
import os
import sqlite3
import threading
import time
from pathlib import Path

import uvicorn
from fastapi import Depends, FastAPI, Header, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException
from stellar_sdk import Asset, Keypair, SorobanServer
from stellar_sdk.exceptions import Ed25519SecretSeedInvalidError

from gateway.auth import Auth, iso_time
from gateway.billing import Billing, format_units, load_prices
from gateway.chat import ChatService
from gateway.demo_fund import DemoFund
from gateway.errors import GatewayError, invalid_request
from gateway.patient_client import PatientClient
from gateway.payments.allowance import INCLUSION_FEE_STROOPS, AllowancePayment
from gateway.payments.base import PaymentMethod, PaymentUnavailable
from gateway.payments.linking import Linking
from gateway.payments.smart_account import SmartAccountPayment
from gateway.plain_errors import plain_errors
from gateway.providers.anthropic_chat import AnthropicProvider
from gateway.providers.base import Provider
from gateway.providers.demo import DemoProvider
from gateway.providers.openai_chat import OpenAIProvider
from gateway.rates import FixedRates, PriceUnavailable
from gateway.settings import ROOT, TESTNET_PASSPHRASE, Settings, load_settings
from gateway.store import BillingRecord, Store

log = logging.getLogger("gateway")

MAX_BODY_BYTES = 16 * 1024
CLOCK_TOLERANCE_SECONDS = 30
EXPLORER = "https://stellar.expert/explorer/testnet"
WEB_FILES = ROOT / "web" / "dist"
DATA = ROOT / "data"

# Never closed, so that the lock lasts as long as this process.
_folder_lock: sqlite3.Connection | None = None


async def json_body(request: Request) -> dict:
    """Read a JSON object, refusing large bodies and anything that holds a wallet secret."""
    raw = b""
    async for chunk in request.stream():
        raw += chunk
        if len(raw) > MAX_BODY_BYTES:
            raise GatewayError(
                413,
                "request_too_large",
                "The request is larger than 16 KB. Send shorter or fewer messages.",
            )
    try:
        body = json.loads(raw)
        text = json.dumps(body, ensure_ascii=False)
        text.encode("utf-8")  # fails on broken characters, which nothing later can handle
    except (ValueError, RecursionError):
        body = None
    if not isinstance(body, dict):
        raise invalid_request("The request body must be a JSON object.")
    if contains_stellar_secret(text):
        raise invalid_request(
            "The request contains a Stellar secret key, so it was refused and not stored. "
            "Never share that key. Move its funds to a new wallet."
        )
    return body


def contains_stellar_secret(text: str) -> bool:
    """Look for S... keys. The key has a checksum, so ordinary words do not match."""
    start = text.find("S")
    while start != -1:
        try:
            Keypair.from_secret(text[start : start + 56])
            return True
        except (Ed25519SecretSeedInvalidError, ValueError):
            start = text.find("S", start + 1)
    return False


def public_record(record: BillingRecord) -> dict:
    """A billing record as the usage page and API show it."""
    return {
        "id": record.id,
        "created_at": iso_time(record.created_at),
        "model": record.model,
        "simulated": bool(record.simulated),
        "input_tokens": record.input_tokens,
        "cached_input_tokens": record.cached_input_tokens,
        "output_tokens": record.output_tokens,
        "price_version": record.price_version,
        "asset": record.asset,
        "asset_usd": record.asset_usd,
        "xlm_usd": record.xlm_usd,
        "rate_time": record.rate_time,
        "ai_cost": format_units(record.ai_cost_units),
        "network_fee": format_units(record.fee_units),
        "fee_credit": format_units(record.fee_credit_units),
        "total": format_units(record.total_units),
        "fee_estimate_stroops": record.fee_estimate_stroops,
        "fee_actual_stroops": record.fee_actual_stroops,
        "state": record.state,
        "tx_hash": record.tx_hash,
        "explorer_url": f"{EXPLORER}/tx/{record.tx_hash}" if record.tx_hash else None,
        "error": record.error,
    }


def create_app(
    *,
    auth: Auth,
    chat: ChatService,
    payment: PaymentMethod,
    store: Store,
    asset: str,
    public_config: dict,
    demo_fund: DemoFund | None = None,
    linking: Linking | None = None,
) -> FastAPI:
    app = FastAPI(title="Pay-as-you-go AI gateway", docs_url=None, redoc_url=None)

    def signed_in_wallet(authorization: str | None = Header(default=None)) -> str:
        return auth.address_for(authorization)

    @app.get("/healthz")
    def healthz() -> dict:
        return {"status": "ok"}

    @app.get("/config")
    def config() -> dict:
        return public_config

    @app.post("/auth/challenge")
    def challenge(body: dict = Depends(json_body)) -> dict:
        return auth.create_challenge(body.get("address"))

    @app.post("/auth/token")
    def token(body: dict = Depends(json_body)) -> dict:
        return auth.create_token(body.get("challenge_id"), body.get("signature"))

    @app.get("/v1/models")
    def models() -> dict:
        return {"object": "list", "data": chat.models()}

    @app.post("/v1/chat/completions")
    def completions(
        user: str = Depends(signed_in_wallet), body: dict = Depends(json_body)
    ) -> JSONResponse:
        reply = chat.complete(user, body)
        return JSONResponse(reply, headers={"X-Gateway-Request-Id": reply["id"]})

    @app.get("/v1/usage")
    def usage(user: str = Depends(signed_in_wallet)) -> dict:
        permission = payment.status(user, asset)
        records = store.recent_records(user)
        unpaid = [record for record in records if record.state == "unpaid"]
        return {
            "address": user,
            "payer": permission.payer,
            "asset": asset,
            "balance": format_units(permission.balance),
            "cap_remaining": format_units(permission.cap_remaining),
            "expires_ledger": permission.expires_ledger,
            "unpaid": format_units(unpaid[0].total_units) if unpaid else None,
            "records": [public_record(record) for record in records],
        }

    if demo_fund:

        @app.post("/demo/fund")
        def fund(body: dict = Depends(json_body)) -> dict:
            return {"tx_hash": demo_fund.send(body.get("address"))}

    if linking:
        app.include_router(linking.router(signed_in_wallet, json_body))

    if WEB_FILES.exists():

        @app.get("/", include_in_schema=False)
        def page() -> FileResponse:
            return FileResponse(WEB_FILES / "index.html")

        app.mount("/assets", StaticFiles(directory=WEB_FILES / "assets"))

    add_error_handlers(app)
    return app


def add_error_handlers(app: FastAPI) -> None:
    def reply(error: GatewayError) -> JSONResponse:
        return JSONResponse(error.body(), error.status, headers=error.headers)

    @app.exception_handler(GatewayError)
    def refused(request: Request, error: GatewayError) -> JSONResponse:
        return reply(error)

    @app.exception_handler(PaymentUnavailable)
    def stellar_unavailable(request: Request, error: PaymentUnavailable) -> JSONResponse:
        return reply(
            GatewayError(
                503,
                "stellar_unavailable",
                "Stellar testnet cannot be reached, so your balance and cap cannot be read. "
                "Nothing was charged for this request. Try again in a minute.",
            )
        )

    @app.exception_handler(PriceUnavailable)
    def price_unavailable(request: Request, error: PriceUnavailable) -> JSONResponse:
        return reply(
            GatewayError(
                503,
                "price_unavailable",
                "There is no recent price for this asset. Try again in a few minutes.",
            )
        )

    @app.exception_handler(HTTPException)
    def http_error(request: Request, error: HTTPException) -> JSONResponse:
        message = "There is nothing at this address. Check the path and the method."
        return reply(GatewayError(error.status_code, "not_found", message))

    @app.exception_handler(Exception)
    def unexpected(request: Request, error: Exception) -> JSONResponse:
        # The server log has the details. The user gets no code trace.
        message = "Something went wrong in the gateway. Try again in a minute."
        return reply(GatewayError(500, "internal_error", message))


def payment_asset(settings: Settings) -> Asset:
    """DUSD, our own test dollar, in demo mode. Circle's testnet USDC otherwise."""
    if settings.demo_mode:
        issuer = Keypair.from_secret(settings.demo_issuer_secret).public_key
        return Asset("DUSD", issuer)
    return Asset("USDC", settings.usdc_issuer)


def build_payment(
    settings: Settings, server: SorobanServer, contracts: dict[str, str], store: Store
) -> PaymentMethod:
    """The only place that names a payment class."""
    key = Keypair.from_secret(settings.gateway_secret)
    if settings.payment_method == "allowance":
        return AllowancePayment(
            server, settings.network_passphrase, key, settings.receiver_address, contracts
        )
    if settings.payment_method == "smart_account":
        return SmartAccountPayment(
            server,
            settings.network_passphrase,
            key,
            settings.receiver_address,
            contracts,
            store,
            settings.ed25519_verifier,
            settings.spending_limit_policy,
        )
    raise SystemExit(
        f"PAYMENT_METHOD={settings.payment_method} is not available. "
        "Use allowance or smart_account."
    )


def public_config(settings: Settings, asset: Asset, contract: str) -> dict:
    """What the page and the demo customer need to know. Nothing here is secret."""
    config = {
        "network_passphrase": settings.network_passphrase,
        "rpc_url": settings.rpc_url,
        "friendbot_url": settings.friendbot_url,
        "gateway_address": Keypair.from_secret(settings.gateway_secret).public_key,
        "receiver_address": settings.receiver_address,
        "payment_method": settings.payment_method,
        "demo_mode": settings.demo_mode,
        "assets": [{"code": asset.code, "contract": contract, "issuer": asset.issuer}],
    }
    if settings.payment_method == "smart_account":
        config |= {
            "account_wasm_hash": settings.account_wasm_hash,
            "webauthn_verifier": settings.webauthn_verifier,
            "ed25519_verifier": settings.ed25519_verifier,
            "spending_limit_policy": settings.spending_limit_policy,
            "recipient_policy": settings.recipient_policy,
        }
    return config


def build_providers(settings: Settings) -> dict[str, Provider]:
    # The companies' libraries would also take headers, and with them a key, from the shell.
    for name in list(os.environ):
        if name.startswith(("OPENAI_", "ANTHROPIC_")):
            del os.environ[name]
    providers: dict[str, Provider] = {"demo": DemoProvider(settings.demo_delay_seconds)}
    if settings.openai_api_key:
        providers["openai"] = OpenAIProvider(settings.openai_api_key)
    if settings.anthropic_api_key:
        providers["anthropic"] = AnthropicProvider(settings.anthropic_api_key)
    return providers


def build_app(settings: Settings, server: SorobanServer, folder: Path) -> FastAPI:
    """Put the parts together, and start to finish the payments that the last run left open."""
    asset = payment_asset(settings)
    contract = asset.contract_id(settings.network_passphrase)

    store = Store(folder / "gateway.db")
    payment = build_payment(settings, server, {asset.code: contract}, store)
    linking = None
    if isinstance(payment, SmartAccountPayment):
        linking = Linking(payment, store, settings, asset.code, contract)
    demo_fund = None
    if settings.demo_mode:
        demo_fund = DemoFund(settings, contract, INCLUSION_FEE_STROOPS)
    prices = load_prices(ROOT / "config" / "prices.json")
    billing = Billing(prices, FixedRates(prices.xlm_usd_fixed), payment, store, asset.code)
    chat = ChatService(billing, store, build_providers(settings))
    threading.Thread(target=chat.recover, daemon=True).start()

    return create_app(
        auth=Auth(store),
        chat=chat,
        payment=payment,
        store=store,
        asset=asset.code,
        public_config=public_config(settings, asset, contract),
        demo_fund=demo_fund,
        linking=linking,
    )


def lock_folder(folder: Path) -> None:
    """Stop here if another gateway runs in this folder.

    Two of them would collect the same open payments, and charge one answer twice.
    """
    global _folder_lock
    # SQLite locks a file in the way of each system, which frees it when the process ends.
    lock = sqlite3.connect(folder / "gateway.lock", timeout=0, isolation_level=None)
    try:
        lock.execute("BEGIN EXCLUSIVE")
    except sqlite3.OperationalError as error:
        if error.sqlite_errorcode != sqlite3.SQLITE_BUSY:
            raise
        raise SystemExit(
            "A gateway is already running in this folder. Stop it with Ctrl+C in its window, "
            "then try again."
        ) from None
    _folder_lock = lock


def require_testnet(settings: Settings, server: SorobanServer) -> None:
    if settings.network_passphrase != TESTNET_PASSPHRASE:
        raise SystemExit("Refusing to start: this project runs on Stellar testnet only.")
    if server.get_network().passphrase != TESTNET_PASSPHRASE:
        raise SystemExit("Refusing to start: RPC_URL is not a Stellar testnet server.")


def require_right_clock(server: SorobanServer) -> None:
    """Our payments are valid for 60 seconds by this computer's clock. If it is slow, they are late.

    A clock that seems fast is no reason to stop, because it can also be the server that is behind.
    A ledger never comes from the future, however.
    """
    behind = server.get_latest_ledger().close_time - int(time.time())
    if behind > CLOCK_TOLERANCE_SECONDS:
        raise SystemExit(
            f"This computer's clock is at least {behind} seconds slow. Payments are valid for one "
            "minute by this clock, so Stellar could get them too late. Set the clock to the right "
            "time and run the same command again."
        )


def main() -> None:
    logging.basicConfig(format="%(asctime)s %(levelname)s %(message)s", level=logging.WARNING)
    log.setLevel(logging.INFO)

    parser = argparse.ArgumentParser()
    parser.add_argument("--payment-method", help="use this instead of PAYMENT_METHOD in .env")
    options = parser.parse_args()

    settings = load_settings()
    if options.payment_method:
        settings = dataclasses.replace(settings, payment_method=options.payment_method)
    DATA.mkdir(exist_ok=True)
    lock_folder(DATA)
    # Short timeouts: a user is waiting for these answers.
    client = PatientClient(request_timeout=10, post_timeout=10, num_retries=1)
    server = SorobanServer(settings.rpc_url, client)
    require_testnet(settings, server)
    require_right_clock(server)
    if not settings.gateway_secret or not settings.receiver_address:
        raise SystemExit("The gateway has no accounts yet. Run: python3 demo.py")

    app = build_app(settings, server, DATA)
    uvicorn.run(app, host=settings.host, port=settings.port, log_level="warning")


if __name__ == "__main__":
    with plain_errors():
        main()
