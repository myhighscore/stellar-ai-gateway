"""Read settings, pick the payment method, and start the server."""

import argparse
import contextlib
import dataclasses
import json
import logging
import os
import threading
import time
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path

import uvicorn
from fastapi import Depends, FastAPI, Header, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException
from stellar_sdk import Asset, Keypair, SorobanServer
from stellar_sdk.client.requests_client import RequestsClient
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
from gateway.rates import FixedRates, OracleRates, PriceUnavailable, RateSource
from gateway.settings import (
    DATA,
    PAYMENT_METHODS,
    ROOT,
    TESTNET_PASSPHRASE,
    Settings,
    load_settings,
    lock_folder,
)
from gateway.store import BillingRecord, Store

log = logging.getLogger("gateway")

MAX_BODY_BYTES = 16 * 1024
CLOCK_TOLERANCE_SECONDS = 30
EXPLORER = "https://stellar.expert/explorer/testnet"
# Circle's testnet euro: https://developers.circle.com/stablecoins/eurc-contract-addresses
EURC = Asset("EURC", "GB3Q6QDZYTHWT7E5PVS3W7FUT5GVAFC5KSZFFLPU25GO7VTC3NM2ZTVO")
PRICE_TIMEOUT_SECONDS = 2
WEB_FILES = ROOT / "web" / "dist"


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
        "rate_time": iso_time(record.rate_time) if record.rate_time else None,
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
    assets: list[str],
    only_dollars_because: str = "",
    public_config: dict,
    demo_fund: DemoFund | None = None,
    linking: Linking | None = None,
    lifespan: Callable | None = None,
) -> FastAPI:
    app = FastAPI(
        title="Pay-as-you-go AI gateway", docs_url=None, redoc_url=None, lifespan=lifespan
    )

    def signed_in_wallet(authorization: str | None = Header(default=None)) -> str:
        return auth.address_for(authorization)

    def offered(asset: str | None) -> str:
        """The asset to pay in. The first one, our dollar, if the user names none."""
        if asset is None:
            return assets[0]
        if asset not in assets:
            message = f"The asset must be one of: {', '.join(assets)}. {only_dollars_because}"
            raise invalid_request(message.strip())
        return asset

    def asset_header(x_payment_asset: str | None = Header(default=None)) -> str:
        return offered(x_payment_asset)

    def asset_in_query(asset: str | None = None) -> str:
        return offered(asset)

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
        user: str = Depends(signed_in_wallet),
        asset: str = Depends(asset_header),
        body: dict = Depends(json_body),
    ) -> JSONResponse:
        reply = chat.complete(user, body, asset)
        return JSONResponse(reply, headers={"X-Gateway-Request-Id": reply["id"]})

    @app.get("/v1/usage")
    def usage(user: str = Depends(signed_in_wallet), asset: str = Depends(asset_in_query)) -> dict:
        """Balance, cap and unpaid amount in one asset, and the latest records in every asset."""
        permission = payment.status(user, asset)
        records = store.recent_records(user)
        unpaid = [each for each in records if each.state == "unpaid" and each.asset == asset]
        # Answers that wait for a payment which takes several. Not from the latest 50 records only.
        waiting = [
            each.ai_cost_units
            for each in store.open_records(user)
            if each.state == "answered" and each.asset == asset
        ]
        return {
            "address": user,
            "payer": permission.payer,
            "asset": asset,
            "balance": format_units(permission.balance),
            "cap_remaining": format_units(permission.cap_remaining),
            "expires_ledger": permission.expires_ledger,
            # More than one record is unpaid only after a payment for several answers has failed.
            "unpaid": format_units(sum(each.total_units for each in unpaid)) if unpaid else None,
            "waiting": format_units(sum(waiting)) if waiting else None,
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

    add_error_handlers(app, dollar=assets[0])
    return app


def add_error_handlers(app: FastAPI, dollar: str) -> None:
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
        # The user is told no more than "no price". Whoever runs the gateway must see which feed.
        log.warning("No price to charge with: %s", error)
        return reply(
            GatewayError(
                503,
                "price_unavailable",
                "There is no recent price for this asset that we can trust. Nothing was charged "
                f"for this request. Try again in a few minutes, or pay in {dollar}.",
            )
        )

    @app.exception_handler(HTTPException)
    def http_error(request: Request, error: HTTPException) -> JSONResponse:
        if error.status_code == 405:
            message = "This address does not take this method. Check the method, such as POST."
            return reply(GatewayError(405, "method_not_allowed", message))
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
    return AllowancePayment(
        server, settings.network_passphrase, key, settings.receiver_address, contracts
    )


def build_rates(
    settings: Settings, server: SorobanServer, fixed_xlm_usd: Decimal
) -> tuple[RateSource, str]:
    """Live prices if we can have them. If not, only dollars can be paid, and the text says why."""
    fixed = FixedRates(fixed_xlm_usd)
    if settings.payment_method == "smart_account":
        return fixed, "With a smart account, only the dollar can be used."
    # One try, because a user waits. Without a price, a dollar is still a dollar.
    client = RequestsClient(
        request_timeout=PRICE_TIMEOUT_SECONDS, post_timeout=PRICE_TIMEOUT_SECONDS, num_retries=0
    )
    quick_server = SorobanServer(settings.rpc_url, client)
    try:
        live = OracleRates(
            server,
            quick_server,
            settings.network_passphrase,
            settings.price_max_age_seconds,
            fixed_xlm_usd,
        )
    except PriceUnavailable as error:
        log.warning("Only dollars can be paid until the next start. No live prices: %s", error)
        return fixed, "There were no prices for other assets when it started."
    return live, ""


def public_config(settings: Settings, assets: list[Asset]) -> dict:
    """What the page and the demo customer need to know. Nothing here is secret."""
    config = {
        "network_passphrase": settings.network_passphrase,
        "rpc_url": settings.rpc_url,
        "friendbot_url": settings.friendbot_url,
        "gateway_address": Keypair.from_secret(settings.gateway_secret).public_key,
        "receiver_address": settings.receiver_address,
        "payment_method": settings.payment_method,
        "demo_mode": settings.demo_mode,
        # Above 1, answers wait and are paid together, and the page says so.
        "answers_per_payment": settings.answers_per_payment,
        "assets": [
            {
                "code": asset.code,
                "contract": asset.contract_id(settings.network_passphrase),
                "issuer": asset.issuer,  # None for XLM, which nobody issues
            }
            for asset in assets
        ],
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
    # They read OPENAI_LOG and ANTHROPIC_LOG when they were imported. At "debug" they would print
    # every question. httpx2 sends their requests.
    for name in ("openai", "anthropic", "httpx2"):
        logging.getLogger(name).setLevel(logging.WARNING)
    providers: dict[str, Provider] = {"demo": DemoProvider(settings.demo_delay_seconds)}
    if settings.openai_api_key:
        providers["openai"] = OpenAIProvider(settings.openai_api_key)
    if settings.anthropic_api_key:
        providers["anthropic"] = AnthropicProvider(settings.anthropic_api_key)
    return providers


def build_app(settings: Settings, server: SorobanServer, folder: Path) -> FastAPI:
    """Put the parts together, and start to finish the payments that the last run left open."""
    dollar = payment_asset(settings)
    every_asset = [dollar, EURC, Asset.native()]
    prices = load_prices(ROOT / "config" / "prices.json")
    rates, only_dollars_because = build_rates(settings, server, prices.xlm_usd_fixed)
    offered = [dollar] if only_dollars_because else every_asset

    store = Store(folder / "gateway.db")
    # Also those that we do not offer now, because a wallet can still owe for an earlier answer.
    contracts = {each.code: each.contract_id(settings.network_passphrase) for each in every_asset}
    payment = build_payment(settings, server, contracts, store)
    linking = None
    if isinstance(payment, SmartAccountPayment):
        linking = Linking(payment, store, settings, dollar.code, contracts[dollar.code])
    demo_fund = None
    if settings.demo_mode:
        demo_fund = DemoFund(settings, contracts[dollar.code], INCLUSION_FEE_STROOPS)
    billing = Billing(prices, rates, payment, store)
    chat = ChatService(
        billing,
        store,
        build_providers(settings),
        settings.answers_per_payment,
        settings.pay_after_seconds,
    )
    threading.Thread(target=chat.recover, daemon=True).start()

    return create_app(
        auth=Auth(store),
        chat=chat,
        payment=payment,
        store=store,
        assets=[asset.code for asset in offered],
        only_dollars_because=only_dollars_because,
        public_config=public_config(settings, offered),
        demo_fund=demo_fund,
        linking=linking,
        lifespan=timer(chat) if settings.answers_per_payment > 1 else None,
    )


def timer(chat: ChatService) -> Callable:
    """What FastAPI runs around the server: start the timer with it, and stop it with it."""

    @contextlib.asynccontextmanager
    async def from_start_to_stop(app: FastAPI):
        stop = threading.Event()
        threading.Thread(target=chat.pay_on_time, args=(stop,), daemon=True).start()
        yield
        # A payment that is under way is finished by recover() at the next start.
        stop.set()

    return from_start_to_stop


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
    os.umask(0o077)  # the database has wallets and amounts, so it is for this user only

    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--payment-method",
        choices=PAYMENT_METHODS,
        help="use this instead of PAYMENT_METHOD in .env",
    )
    parser.add_argument(
        "--answers-per-payment",
        type=int,
        choices=range(1, 21),
        metavar="1..20",
        help="use this instead of ANSWERS_PER_PAYMENT in .env",
    )
    options = parser.parse_args()

    settings = load_settings()
    if options.payment_method:
        settings = dataclasses.replace(settings, payment_method=options.payment_method)
    if options.answers_per_payment:
        settings = dataclasses.replace(settings, answers_per_payment=options.answers_per_payment)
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
