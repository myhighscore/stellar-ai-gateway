# Developer requirements: pay-as-you-go AI gateway on Stellar

Version 1, 26 December 2026. Companion to `REQUIREMENTS.md`; the FR and NFR numbers match. On 28 December 2026, the sections on Layers 1 and 2 were brought into line with the code, and then those on Layer 3 (4.2, 4.3, 4.5, 5.2, 5.3, 6.4, 10.2, 10.3), which is built for the allowance only and on `main` since 29 December 2026. A tester who wrote none of the code tested it at `4952b6e` on 28 and 29 December (TEST_CASES.md, sixth round). Three decisions of the lead of 29 December are built in `a3eea5b`, `971e26f` and `7890e10` and tested by the engineer, and again by an independent tester at `489404d` on 29 December (TEST_CASES.md, seventh round: 20 of 20 rows passed, without a payment in EURC) (5.3, 6.4). Sections 12 and 14 stay as they were written, as the plan and the research of 26 December. Written for the two founders and for a Claude Code session with no other context.

**Status labels.** *Confirmed*: read in a primary source. *Unconfirmed*: test it before relying on it. "Decision:" marks an engineering choice the founders can overrule.

**Rules for the build session**
- Work only inside `REQUIREMENTS.md`. Its non-goals are binding.
- Check SDK calls against the linked sources, not memory. Stellar's protocol changed several times in 2026.
- Never mark something done without running it on testnet and recording the transaction hash.
- Build in task order (section 12). Stop at each cut line.

**Contents:** 1 Technology · 2 System · 3 Payment interface · 4 HTTP interface · 5 Billing · 6 On-chain calls · 7 Storage · 8 Traceability · 9 Security · 10 Setup · 11 Testing · 12 Tasks · 13 Layout · 14 Research · 15 Tooling · 16 Done and submission

---

## 1. Technology

| Choice | Version | Reason |
|---|---|---|
| Python | 3.11 or later | Founders chose Python for the gateway; FastAPI needs 3.11 |
| [FastAPI](https://pypi.org/project/fastapi/) and [uvicorn](https://pypi.org/project/uvicorn/) | 0.168.5, 0.58.0 | One small process serves both the API and the page |
| [stellar-sdk for Python](https://pypi.org/project/stellar-sdk/) | 17.1.0 | Supports [Protocol 30](https://github.com/StellarCN/py-stellar-base/blob/main/CHANGELOG.md), custom account signing and SEP-53 messages. Pin exactly: the next major version has breaking changes |
| [openai](https://pypi.org/project/openai/), [anthropic](https://pypi.org/project/anthropic/) | 3.76.1, 2.25.0 | Official clients |
| SQLite, through Python's `sqlite3` | built in | State survives a restart with no database server |
| [pytest](https://pypi.org/project/pytest/) | 9.2.0 | One test command |
| Node.js | 22.12 or later | Needed to build the page |
| [@stellar/stellar-sdk](https://www.npmjs.com/package/@stellar/stellar-sdk) | 17.4.0 | Version named by the hackathon (17.5.0 exists; do not upgrade) |
| [@stellar/varial-sdk](https://www.npmjs.com/package/@stellar/varial-sdk) | 7.0.0 | Wallet connection. Varial is the [new name for Freighter](https://stellar.org/blog/foundation-news/freighter-is-now-varial) |
| [Vite](https://www.npmjs.com/package/vite) | 8.4.6 | Bundles plain JavaScript; no UI framework |
| [smart-account-kit](https://github.com/stellar/smart-account-kit) (Layer 2) | 0.11.1 | Required by the brief; depends on JavaScript SDK `^17.4.0` |
| [Stellar CLI](https://developers.stellar.org/docs/networks/software-versions) (FR-16 only) | 30.0.1 | Builds and deploys the recipient policy |
| [Soroban Rust SDK](https://developers.stellar.org/docs/networks/software-versions) (FR-16 only) | 30.0.0 | Used by OpenZeppelin's current main code |

**Decision:** Python signs Layer 2 payments directly, with no Node helper process. Python SDK 17.1.0 accepts a custom signing function, so this stays one server process. The Smart Account Kit is used only in the browser.

These exact Python packages install together: `demo.py` does it in every fresh clone.

## 2. System overview

```mermaid
flowchart TB
  subgraph User["User's side"]
    App["Developer's app<br/>(OpenAI library)"]
    Page["Page in the browser"]
    Wallet["Varial wallet, throwaway wallet<br/>or passkey"]
  end
  subgraph Gateway["Gateway (one Python process)"]
    API["HTTP API and sign-in"]
    Guard["Pre-check"]
    Route["Model router"]
    Bill["Pricing and billing"]
    Pay{{"PaymentMethod interface"}}
    Allow["AllowancePayment (Layer 1)"]
    Smart["SmartAccountPayment (Layer 2)"]
    DB[("SQLite file")]
  end
  Models["OpenAI / Anthropic / demo model"]
  Stellar["Stellar testnet: token contracts,<br/>smart account, policies"]
  App -->|"1. chat request + token"| API
  API --> Guard
  Guard -->|"2. balance and cap"| Pay
  Guard --> Route
  Route -->|"3. call"| Models
  Models -->|"4. answer + token counts"| Bill
  Bill -->|"5. save, then return the answer"| API
  Bill --> DB
  Bill -->|"6. charge(user, amount, asset)"| Pay
  Pay --> Allow
  Pay --> Smart
  Allow -->|"transfer_from"| Stellar
  Smart -->|"transfer"| Stellar
  Page --> API
  Page --> Wallet
  Wallet -->|"grant or cancel, directly"| Stellar
```

| Component | Responsible for | Must not know about |
|---|---|---|
| `api` | HTTP, sign-in, tokens, error messages | How payment works |
| `providers` | Calling a model and returning text and a normalised token count | Prices, Stellar |
| `billing` | Prices, arithmetic, the billing record and its states | Which payment method is active |
| `payments` | Reading permissions, estimating fees, moving money | Models, tokens, prices |
| `web` | The page. Grant and cancel sit in one module per payment method, with the same two functions | Usage display must not differ by method |

**How a request is paid**
1. Check the token and take the wallet's lock, so only one request per wallet runs at a time.
2. If an earlier charge is unfinished, resolve it first (section 5.4).
3. Work out the highest possible cost. Refuse if the balance or cap is too small.
4. Call the model.
5. Save the billing record, then return the answer.
6. Charge in the background, then release the lock.

**Decision:** one Stellar payment per answer. Reason: it is what the founders asked for, the simplest to build, and ties each answer to one transaction. Alternative: combine small charges, which lowers fees but allows several unpaid answers and adds billing states. **Overruled by the lead on 29 December 2026:** with `ANSWERS_PER_PAYMENT` above 1, step 6 waits and one payment takes several answers (5.3, 5.4). It adds no state. The default is 1, and then the six steps run as written.

## 3. The payment interface (agree on this first)

Both founders must agree on this before splitting up. Amounts are integers in the asset's smallest unit. USDC, EURC and XLM all have 7 decimals on Stellar, so 1.0 = 10,000,000 units.

```python
@dataclass(frozen=True)
class PermissionStatus:
    payer: str                 # G... in Layer 1, C... in Layer 2
    balance: int
    cap_remaining: int         # 0 when missing, expired or cancelled
    expires_ledger: int | None # None when not known

@dataclass(frozen=True)
class ChargeResult:
    status: Literal["paid", "failed", "pending"]
    tx_hash: str | None
    fee_stroops: int | None    # actual network fee in XLM units, when known
    error: str | None          # short code, never raw exception text

class PaymentMethod(Protocol):
    def status(self, user: str, asset: str) -> PermissionStatus: ...
    def max_fee_stroops(self) -> int: ...
    def estimate_fee(self, user: str, amount: int, asset: str) -> int: ...
    def charge(self, user: str, amount: int, asset: str,
               on_signed: Callable[[str, int], None]) -> ChargeResult: ...
    def resolve(self, tx_hash: str, valid_until: int) -> ChargeResult: ...
```

- `user` is the wallet address the token belongs to. `asset` is `"USDC"`, `"EURC"` or `"XLM"`.
- The core call is the founders' `charge(user, amount, asset)`. **Decision:** `on_signed(tx_hash, valid_until)` is added so billing can save the hash *before* the transaction is sent. This is what prevents double charging after a crash.
- `valid_until` is the transaction's expiry as a Unix time.
- `status` returns zeros for "no permission". It raises only when Stellar cannot be reached.
- A `FakePayment` implementation, held in memory, is written first so billing and the API can be built without Stellar.

## 4. HTTP interface

JSON over HTTP at `http://localhost:8000`. The base address for OpenAI clients is `http://localhost:8000/v1`. Money is sent as decimal strings, such as `"0.0004719"`.

### 4.1 Sign-in (no token needed)

`POST /auth/challenge` with `{"address": "G..."}` returns:
```json
{"challenge_id": "c_8f2...", "message": "Sign in to the AI gateway\nAddress: G...\nNetwork: testnet\nNonce: 5b1e...\nExpires: 2026-12-27T10:05:00Z", "expires_at": "2026-12-27T10:05:00Z"}
```
`POST /auth/token` with `{"challenge_id": "c_8f2...", "signature": "<base64>"}` returns:
```json
{"token": "sgw_...", "address": "G...", "expires_at": "2027-01-03T10:00:00Z"}
```
A challenge lasts five minutes and works once. A token lasts seven days and is shown once.

### 4.2 Chat

`POST /v1/chat/completions`, header `Authorization: Bearer sgw_...`

| Field | Rule |
|---|---|
| `model` | Required; one of the listed models |
| `messages` | Required; 1 to 50 items; `role` is `system`, `user` or `assistant`; `content` is a string, or a list of parts that each have exactly the type `text` and a `text`, such as `[{"type": "text", "text": "Hello"}]`. The gateway joins the parts with a line break, once, before the size of the cover check is counted. A part of another type is refused with `invalid_request`, naming the type; an empty list too |
| `max_completion_tokens` or `max_tokens` | Optional; 1 to 1024; default 512 |
| `stream` | Only `false` or absent |
| Anything else | Refused with `unsupported_parameter`, naming the field |

Header `X-Payment-Asset` chooses the asset. Without it, the gateway's dollar pays: `DUSD` in demo mode, `USDC` otherwise. In Layer 3, `EURC` and `XLM` are offered too, with `PAYMENT_METHOD=allowance` and only if the price feed answered when the gateway started. `GET /config` lists the assets offered now. Any other value gets 400 `invalid_request` before anything else is done, and the message lists the assets offered.

Response (standard OpenAI shape, plus header `X-Gateway-Request-Id`):
```json
{"id": "req_01...", "object": "chat.completion", "created": 1798300000, "model": "gpt-6-luna",
 "choices": [{"index": 0, "message": {"role": "assistant", "content": "..."}, "finish_reason": "stop"}],
 "usage": {"prompt_tokens": 500, "completion_tokens": 300, "total_tokens": 800}}
```
`finish_reason` is `stop`, `length` or `content_filter`. Anthropic's `end_turn` maps to `stop`, `max_tokens` to `length`, and `refusal` to `content_filter`.

**Decision:** unknown fields such as `temperature` are refused, not ignored, so the user is never misled. Claude Haiku 5.5 rejects non-default sampling values anyway.

### 4.3 Models, usage and settings

| Request | Returns |
|---|---|
| `GET /v1/models` | `{"object":"list","data":[{"id":"demo-model","object":"model","owned_by":"demo (simulated)","input_usd_per_million":"0.10","output_usd_per_million":"0.50"}]}`. Lists only models that can be used now |
| `GET /v1/usage` (token) | `{"address":"G...","payer":"G...","asset":"USDC","balance":"4.9995281","cap_remaining":"0.0995281","expires_ledger":null,"unpaid":null,"waiting":null,"records":[...]}`. `unpaid` is a decimal string or null: the sum of the `unpaid` rows in the asset. `waiting` is a decimal string or null: the sum of the AI costs of the `answered` rows in the asset, which wait for a payment that takes several answers (5.4). Both are AI costs without the network fee. With the default, an answer shows under `waiting` for the moment before its payment is sent. Latest 50 records, in the public form shown in 5.2. Layer 3: `?asset=XLM` or `?asset=EURC` gives `balance`, `cap_remaining`, `expires_ledger` and `unpaid` in that asset, with the same check as the header. Without it they are in the dollar. `records` always lists the answers in every asset. The XLM `balance` leaves out what the account must keep |
| `GET /config` | Public settings: `network_passphrase`, `rpc_url`, `gateway_address`, `payment_method`, `demo_mode`, `receiver_address`, `friendbot_url`, `answers_per_payment` (since FR-22, so that the page and the demo know how the gateway pays), and `assets` (code, contract, issuer). In Layer 2 also `account_wasm_hash`, `webauthn_verifier`, `ed25519_verifier`, `spending_limit_policy` and `recipient_policy`. The last is never null: there is no setting that switches the recipient limit off |
| `GET /healthz` | `{"status":"ok"}` |
| `POST /demo/fund` (demo mode only) | Body `{"address":"G... or C..."}`. Sends 5 DUSD; returns `{"tx_hash":"..."}`. A `G...` address must already have a trustline. An address that holds 5 DUSD or more gets 409 `already_funded` and nothing is sent; the balance is read by a simulation |

### 4.4 Linking a smart account (Layer 2, token needed)

`POST /v1/permission/code` returns `{"rule_name": "gw-0123456789abcdef", "expires_at": "..."}`.
`POST /v1/permission/link` with `{"account": "C...", "rule_id": 1}` returns `{"payer": "C...", "status": "linked"}`.

**Decision:** the user creates the on-chain rule with `rule_name` as its name. Only the account's owner can add a rule, so finding our single-use code on that rule proves this token holder controls the account. No second sign-in is needed. Names can be [at most 20 bytes](https://github.com/OpenZeppelin/stellar-contracts/blob/v0.8.0/packages/accounts/src/smart_account/mod.rs); this one is 19.

### 4.5 Errors

Same shape as OpenAI's: `{"error": {"message": "...", "type": "...", "code": "..."}}`

| Status | Code | When |
|---|---|---|
| 400 | `invalid_request`, `unsupported_parameter`, `model_not_found` | Bad input |
| 401 | `invalid_token` | Missing, wrong or expired token |
| 402 | `insufficient_permission` | Cap missing, expired, cancelled or too small; the message gives the cap and the highest possible cost |
| 402 | `insufficient_balance` | The balance of the paying account is too small; the message names that account by its first and last four characters. For EURC it ends: "Add EURC to this account, which first needs a trustline for EURC if it has none." |
| 402 | `unpaid_balance` | An earlier answer is unpaid and could not be collected; the message gives the AI cost and the highest network fee, each with its unit: "0.0017272 XLM plus a network fee of up to 0.1000000 XLM" |
| 405 | `method_not_allowed` | An address is asked with a method it does not take, such as `GET /v1/chat/completions`; the message is "This address does not take this method." |
| 409 | `already_funded` | `POST /demo/fund` for an address that holds 5 DUSD or more: "This address already holds 5 DUSD or more, so no test money was sent. It can get more when it holds less than 5 DUSD." |
| 413 | `request_too_large` | Body over 16 KB |
| 429 | `previous_charge_pending` | An earlier request of this wallet is still being answered, its charge has not settled after a 15-second wait, or three requests of this wallet are waiting already; `Retry-After: 5`. The message is "An earlier request of this wallet is still being answered or paid. Wait a few seconds and try again.": it names no payment of its own, because a wallet that never paid gets it too while its first answer is being written |
| 502 | `provider_error` | The model call failed, the answer is not JSON, or it is JSON with holes (no token counts, a choice without a message, `content` null); a `failed` row, and nothing is charged |
| 503 | `stellar_unavailable` | Balance or cap cannot be read; no model is called |
| 503 | `price_unavailable` | Layer 3: the price of EURC or XLM is missing, too old, from the future, or the two XLM prices disagree; no model is called, and the message says that the dollar can still pay |

## 5. Pricing and billing

### 5.1 Price table: `config/prices.json`

Prices are strings, read as `Decimal`. Never use floats for money.

```json
{
  "version": "2026-12-26",
  "xlm_usd_fixed": "0.118",
  "models": {
    "gpt-6-luna": {"provider": "openai", "input": "0.10", "cached_input": "0.01", "output": "0.50",
      "source": "https://developers.openai.com/api/docs/pricing.md", "checked": "2026-12-26"},
    "claude-haiku-5-5": {"provider": "anthropic", "input": "0.10", "cached_input": "0.01", "output": "0.50",
      "source": "https://platform.claude.com/docs/en/about-claude/pricing", "checked": "2026-12-26"},
    "demo-model": {"provider": "demo", "input": "0.10", "cached_input": "0.01", "output": "0.50",
      "source": "invented for the demo", "checked": "2026-12-26"}
  }
}
```
**Decision:** these three models, for two companies at low cost. Alternative: a larger model from either company.

Prices are US dollars per million tokens. Both real models cost more for very long prompts (over 100,000 tokens for Haiku, over 272,000 for Luna). The 16 KB limit keeps us far below that.

### 5.2 Billing record

```json
{
  "id": "req_01...", "created_at": "2026-12-27T10:00:00Z",
  "address": "G...", "payer": "G...", "model": "gpt-6-luna", "simulated": false,
  "input_tokens": 500, "cached_input_tokens": 0, "output_tokens": 300,
  "price_version": "2026-12-26", "asset": "USDC",
  "asset_usd": "1", "xlm_usd": "0.118", "rate_time": null,
  "ai_cost_units": 2000, "fee_estimate_stroops": 23039, "fee_credit_units": 0,
  "fee_units": 2719, "total_units": 4719,
  "state": "paid", "tx_hash": "...", "tx_valid_until": 1798300060,
  "fee_actual_stroops": 21000, "error": null
}
```
The public form shows amounts as decimal strings (`ai_cost`, `network_fee`, `total`) and adds `explorer_url`. `asset_usd` and `xlm_usd` are decimal strings in both forms. `rate_time` is kept as the feed's time in seconds, and the public form gives it as text like `created_at` (`"2026-12-28T22:40:00Z"`), or null for the fixed rate. The row holds the price fixed at acceptance until the charge, and then the price that was charged with. Prompts and answers are never stored.

### 5.3 Arithmetic

```
uncached    = input_tokens - cached_input_tokens
ai_usd      = (uncached*input + cached_input_tokens*cached_input + output_tokens*output) / 1,000,000
ai_cost     = ceil(ai_usd / asset_usd * 10^7)                                  units
fee_gross   = ceil(fee_estimate_stroops / 10^7 * xlm_usd / asset_usd * 10^7)   units
fee_credit  = min(credit carried from earlier charges, fee_gross)
fee_units   = fee_gross - fee_credit
total       = ai_cost + fee_units
```

- Round up once for each part, never in between. In Layers 1 and 2, `asset_usd` is 1 and `xlm_usd` is `xlm_usd_fixed`.
- Layer 3: for a dollar, `asset_usd` is still 1 and `xlm_usd` is `xlm_usd_fixed`, always, as in Layers 1 and 2: a dollar asks no feed. Built in `a3eea5b`. As tested at `4952b6e`, `xlm_usd` was the feed's price if it was fresh, with no comparison (H-13). For EURC and XLM both come from the feed, and every `xlm_usd` from the feed is compared with RedStone (6.4).
- Layer 3: the price is fixed when the request is accepted and saved with the answer. At the charge it is read again, and for EURC and XLM `ai_cost` is worked out again from the row's tokens. If no usable price comes then, or the price table has changed since, the saved price is used. At the charge the new price is used only if neither the asset's price nor the XLM price is more than 5% away from the one saved when the request was accepted; otherwise the saved price is used, as when the feed fails. 5% is counted as a part of the lower of the two prices. A debt collected later uses its saved price if the market moved more. Built in `971e26f`: the two prices are `asset_usd` and `xlm_usd`.
- After payment, convert `fee_estimate - fee_actual` to units, rounded **down**, and carry it as credit for that wallet and asset (FR-11). Unused credit carries on.
- When `asset` is XLM, `asset_usd` equals `xlm_usd`, so the fee needs no conversion.

**Decision:** the fee is estimated by simulating the real payment, because the amount must be fixed before the actual fee is known.

**Token counts** come only from the provider's response:

| Provider | `input_tokens` | `cached_input_tokens` | `output_tokens` |
|---|---|---|---|
| OpenAI | `usage.prompt_tokens` (already includes cached) | `usage.prompt_tokens_details.cached_tokens` | `usage.completion_tokens` |
| Anthropic | `input_tokens + cache_read_input_tokens + cache_creation_input_tokens` | `cache_read_input_tokens` | `output_tokens` |
| Demo | Words in the messages | 0 | Words in the fixed answer |

If the usage field is missing, mark the record `failed` and charge nothing.

**Highest possible cost (FR-6).** One token covers at least one byte of text, so the byte count is a safe upper limit on input tokens:
```
max_input  = UTF-8 bytes of all message content + 16 per message + 64
worst_case = cost(max_input, 0 cached, max_completion_tokens) + fee(max_fee_stroops)
allow only if min(balance, cap_remaining) >= worst_case
```
For EURC and XLM, `worst_case` is multiplied by 1.05 and rounded up (6.4). The charge takes a new price only within 5% of the saved one, see the bullets above. For XLM, `balance` is without the reserve that the account must keep.
The 16 and 64 cover hidden formatting tokens and are my estimate. *Unconfirmed*: log a warning whenever a real count exceeds `max_input`.

**Several answers in one payment** (`ANSWERS_PER_PAYMENT` above 1, FR-22). The parts are worked out as above, with one fee for the group:
```
ai_cost_i   = as above, for each answer of the group, priced on its own as a single answer is
fee_gross   = as above, once, from one simulation of the whole payment
fee_credit  = min(credit carried from earlier charges, fee_gross)
total       = sum(ai_cost_i) + fee_gross - fee_credit
waiting     = sum of ai_cost of the wallet's `answered` rows in the asset
allow only if min(balance, cap_remaining) >= worst_case + waiting
```
- `worst_case` holds the highest network fee once, because one payment takes all of it. For EURC and XLM, each `ai_cost` in `waiting` is multiplied by 1.05 and rounded up, because the payment rounds each answer up too.
- If the check fails and something waits, pay what waits first, then check the request with `waiting` 0. In dollars the second check never passes, because the payment lowers the cap and the balance by `waiting` and a fee. In EURC and XLM it passes when the 5% in `waiting` is more than the fee, because the payment takes the costs without the 5%. One rule for all assets is kept, because it is simpler to read than two and the money it takes is owed.
- On every row of the group: its own `ai_cost`, `fee_estimate_stroops` 0, `fee_credit` 0, `fee_units` 0 and `total = ai_cost`. On the newest row also the estimate, the credit, `fee_units = fee_gross - fee_credit` and, after the payment, `fee_actual_stroops`. So the totals of the rows add up to the payment. The fee is converted at the newest row's price, and the new credit is worked out from the newest row.

### 5.4 States and avoiding double charges

`answered` → `submitted` → `paid`, or `unpaid`. `failed` means the model call failed and nothing is owed.

1. Save the record as `answered` before returning the answer.
2. Build and sign the payment with a 60-second time limit. In `on_signed`, save `tx_hash`, `tx_valid_until` and state `submitted`. Only then send it.
3. Check the result by hash. `SUCCESS` becomes `paid`; `FAILED` becomes `unpaid`.
4. If the hash is still not found, wait until the network's latest ledger time has passed `tx_valid_until`. Only then is it safe to mark `unpaid` and build a new payment.
5. On startup, and before each new request from a wallet, resolve `submitted` records with step 4 and try `answered` and `unpaid` records again.

One lock covers all sends from the gateway account, because Stellar requires its transaction numbers to be in order.

With `ANSWERS_PER_PAYMENT` above 1 (FR-22) the states are the same, and the rows of one payment change together:

1. Save each record as `answered`, as in step 1. The wallet's `answered` rows in one asset wait, and the wallet's lock is free.
2. Pay them with one payment when `ANSWERS_PER_PAYMENT` of them wait (the request that brings the last one starts the payment and keeps the lock until it ends), when the oldest has waited `PAY_AFTER_SECONDS` (a timer looks every 5 seconds and takes the wallet's lock, one wallet after another), on startup, or before a request that is not covered together with them (5.3).
3. In `on_signed`, save `tx_hash`, `tx_valid_until` and state `submitted` on all rows in one statement. Only then send it.
4. `SUCCESS` marks all rows `paid` and adjusts the fee credit in one database transaction. `FAILED`, or a refused simulation, marks all rows `unpaid`. Step 4 above holds for the one shared hash.
5. Before each new request from a wallet, settle its payments that were sent or that failed, in every asset, or refuse the request. Rows that wait in the same asset join that payment; rows that only wait in another asset are left alone. The timer does not try an `unpaid` group again, because a wallet that cancelled would be tried every five seconds for ever. The refusal names the debt in the asked asset only.

The timer runs only when `ANSWERS_PER_PAYMENT` is above 1, and starts and stops with the server. The log has one line for each payment: `answers=5 state=paid tx=…`.

## 6. On-chain calls

Network passphrase: `Test SDF Network ; September 2015`. RPC: `https://soroban-testnet.stellar.org`.

### 6.1 Token contracts on testnet

| Asset | Issuer | Contract ID |
|---|---|---|
| XLM | native | `CDLZFC3SYJYDZT7K67VZ75HPJVIEUVNIXF47ZG2FB2RMQQVU2HHGCYSC` ([listed by the kit](https://github.com/stellar/smart-account-kit/blob/main/demo/.env.example)) |
| USDC (Circle) | [`GBBD47IF6LWK7P7MDEVSCWR7DPUWV3NY3DTQEVFL4NAT4AQH3ZLLFLA5`](https://developers.circle.com/stablecoins/quickstarts/transfer-usdc-stellar.md) | `CBIELTK6YBZJU5UP2WWQEUCYKLPU6AUNZ2BQ4WWFEIE3USCIHMXQDAMA` (derived) |
| EURC (Circle) | [`GB3Q6QDZYTHWT7E5PVS3W7FUT5GVAFC5KSZFFLPU25GO7VTC3NM2ZTVO`](https://developers.circle.com/stablecoins/eurc-contract-addresses.md) | `CCUUDM434BMZMYWYDITHFXHDMIVTGGD6T2I5UKNX5BSLXLW7HVR4MCGZ` (derived) |
| DUSD (demo) | Created by `demo.py` | Derived and deployed by `demo.py` |

"Derived" means I calculated the ID from the issuer. The same calculation gives the known XLM ID, but I could not check on testnet that the two Circle contracts are deployed. Confirm with `stellar contract id asset --asset USDC:<issuer> --network testnet`, or the Python SDK's asset helper.

### 6.2 Layer 1: allowance

From the [token interface](https://developers.stellar.org/docs/tokens/token-interface):

| Action | Call on the token contract | Signed by |
|---|---|---|
| Grant | `approve(from: user, spender: gateway, amount: i128, live_until_ledger: u32)` | User |
| Read cap | `allowance(from: user, spender: gateway) -> i128` | Nobody (simulation) |
| Read balance | `balance(id: user) -> i128` | Nobody (simulation) |
| Pull | `transfer_from(spender: gateway, from: user, to: receiving address, amount: i128)` | Gateway |
| Cancel | `approve(from: user, spender: gateway, amount: 0, live_until_ledger: <current ledger>)` | User |

- `live_until_ledger` is a ledger number, not a time. Testnet averaged 5.0 seconds per ledger between 27 October and 3 November 2026 (my calculation; section 14). Default expiry: latest ledger + 120,960, about seven days. The maximum is the network's storage limit.
- `approve` replaces the old amount; it does not add to it. The docs suggest setting 0 before a new amount, to stop a spender using both.
- An expired allowance reads as 0. Pulling too much fails with contract error 9.
- The user's and the receiving account each need a trustline (permission to hold the asset) for USDC, EURC or DUSD. XLM needs none. The gateway's own account needs none, because it only moves money between the other two.
- **Limit to disclose:** the spender chooses `to`. If our gateway key leaked in Layer 1, a thief could take each user's remaining cap. FR-16 closes this in Layer 2.

### 6.3 Layer 2: smart account

**Contracts already on testnet**, deployed by the kit team, not by us ([source](https://github.com/stellar/smart-account-kit/blob/main/demo/.env.example)). Credit them in the README.

The account program and the spending-limit policy are OpenZeppelin's v0.8.0. The two verifiers are from its earlier commit [`1e513890`](https://github.com/OpenZeppelin/stellar-contracts/commit/1e513890ecf79833c9d6e7ef38a9358001c0b111) ([record](https://github.com/stellar/smart-account-kit/blob/main/docs/deployments-protocol-27-2026-07-09.md)).

| Item | Value |
|---|---|
| Account program hash (v0.8.0) | `c514d35ea67eaea9bfc1fb3327854c0c06111bc1ddebd4fe217c504c1004b9e1` |
| Passkey verifier | `CC7EKIHQP3TN4CARQDND6CEOY2UXLWWC2X5GHTD5NLAT7BG5GPZIOM3F` |
| Ed25519 verifier | `CAAVTMCBXEIBPR64EAASKFXERVPYFZA2JYP5A3BG6PESWEFUJX5IHKN4` |
| Spending-limit policy | `CC3CEYQAP6NPNFIYSWL5MVZRCPJZGWX4XO7WDEJOUVGO2FZX5OONYPA5` |

**Page (JavaScript, using the kit)**

```js
const kit = new SmartAccountKit({
  rpcUrl, networkPassphrase, accountWasmHash, webauthnVerifierAddress,
  ed25519VerifierAddress, deployerSecret: feePayerSecret, storage: new IndexedDBStorage(),
});
const { contractId } = await kit.createWallet('AI gateway', 'user', { autoSubmit: true });

// Grant. Policy parameters are ScVals; valid_until is a ledger number.
const signer = createEd25519Signer(ed25519VerifierAddress, gatewayPublicKeyBytes);
const limit = kit.convertPolicyParams('spending_limit',
  createSpendingLimitParams(dailyLimitUnits, 17280));            // about 24 hours
const policies = new Map([[spendingLimitPolicy, limit]]);        // plus recipientPolicy, see below
const tx = await kit.rules.add(
  createCallContractContext(tokenContract), ruleName, [signer], policies, validUntilLedger);
await kit.signAndSubmitAdmin(tx);

// Cancel
await kit.signAndSubmitAdmin(await kit.rules.remove(ruleId));
```

- This shows the calls. The page prepares and signs with the kit, but sends each transaction itself, because the kit offers only the lowest network fee and sends once (docs/project/DECISIONS.md, "Layer 2, the page").
- Find `ruleId` by reading rules for the token contract and matching `ruleName`.
- Before chatting, the user moves USDC or DUSD to the `C...` address with a normal token `transfer`. In demo mode, `/demo/fund` can do it.
- **Fee payer.** **Decision:** the page creates a throwaway key, funds it from Friendbot, keeps it in browser storage and passes it as `deployerSecret`. It only pays network fees and does not control the account. It is needed because the kit's default key [cannot pay fees](https://github.com/stellar/smart-account-kit#deployer-keypair), and the public fee service is [set to accept only the kit's own demo site](https://github.com/stellar/smart-account-kit/blob/main/relayer-proxy/wrangler.toml). Do not lose this key: the account address is derived from it.
- Never add the gateway's key to the account's default rule, which can do anything.

**Gateway (Python): link check.** Call `get_context_rule(context_rule_id: u32)` on the account and require all of:
- the contract's program hash equals the v0.8.0 hash above;
- `context_type` is `CallContract(<token contract>)`;
- `name` is this user's unused code;
- `signers` is exactly `[External(<ed25519 verifier>, <gateway public key>)]`;
- `policies` is exactly the spending-limit policy and the recipient policy, and nothing else;
- the budget's `period_ledgers` is exactly 17,280, about 24 hours. A shorter period would allow the whole budget again within the day;
- the recipient policy's list for this rule is exactly `[<receiving address>]`, read with `get_recipients`;
- `valid_until` is empty or in the future.

**Gateway: status.** Call `get_spending_limit_data(context_rule_id, smart_account)` on the policy, then:
`cap_remaining = spending_limit - sum(history entries newer than latest_ledger - period_ledgers)`. In v0.8.0 the entries are in `spending_history`, each with `amount` and `ledger_sequence`. If the rule is missing or expired, the cap is 0.

**Gateway: charge.** Call `transfer(from: C..., to: receiving address G..., amount: i128)` on the token contract. The gateway is the transaction source and pays the fee. The account's approval is produced as follows ([account source](https://github.com/OpenZeppelin/stellar-contracts/blob/v0.8.0/packages/accounts/src/smart_account/storage.rs)):

```python
def smart_account_signer(account, rule_id, key, verifier):
    def sign(preimage):                                   # stellar_sdk AuthorizationSigner
        payload = authorization_payload_hash(preimage)    # 32 bytes
        digest_preimage = scval.to_map({                  # AuthDigestPreimage; keys in sorted order
            sym("account"): scval.to_address(account),
            sym("context_rule_ids"): scval.to_vec([scval.to_uint32(rule_id)]),
            sym("signature_payload"): scval.to_bytes(payload)})
        digest = sha256(xdr_bytes(digest_preimage))
        signer = scval.to_vec([sym("External"), scval.to_address(verifier),
                               scval.to_bytes(key.raw_public_key())])
        return scval.to_map({                             # AuthPayload; keys in sorted order
            sym("context_rule_ids"): scval.to_vec([scval.to_uint32(rule_id)]),
            sym("signers"): scval.to_map({signer: scval.to_bytes(key.sign(digest))})})
    return sign
```

Order of steps with `AssembledTransaction`:
1. `simulate()`.
2. `authorize(address=C..., signer=<function above>, valid_for_ledger_count=20)`.
3. `prepare()`. This simulates **again with the signature**, because the first simulation does not run the account's checks and would underestimate the fee.
4. Sign with the gateway key, call `on_signed`, send.

This is how `gateway/payments/smart_account.py` signs. It has worked on testnet since 28 December 2026.

**Limits to know**
- The policy accepts only `transfer`, counts a rolling window, and needs a rule tied to one token contract ([docs](https://docs.openzeppelin.com/stellar-contracts/accounts/policies)).
- The deployed v0.8.0 policy keeps at most 815 payments per window. After that, charges fail until old ones age out.

**FR-16 recipient policy.** Build OpenZeppelin's [`multisig-recipient-guard-policy-example`](https://github.com/OpenZeppelin/stellar-contracts/tree/main/examples/multisig-smart-account/recipient-guard-policy) unchanged, at commit `bb10b0a51dd331e6cacb6adf7bf87b706e413a12`:
```
stellar contract build --locked --optimize=true --package multisig-recipient-guard-policy-example
stellar contract deploy --wasm <built file> --source <funded testnet key> --network testnet
```
- **Decision:** build from this fixed commit, because the policy is not in a full release. We deployed it once, on 28 December 2026, as `CDG4KCV4A7WEV4RKGJMYCCBCGX7WMQN3H5VOT5UV4IMYJBPYYQE2SKIS`, and every copy of the project uses that contract. docs/project/DECISIONS.md says how to build it again and compare.
- Install parameter: a map `{recipients: [<receiving address>]}`, added to `policies` beside the spending limit. Not the gateway's own address: whoever steals its key could otherwise collect the money there and send it on.
- A payment to another address fails with error 3245 (`NotAllowed`).
- This build (Rust SDK 30) works with the deployed v0.8.0 account (Rust SDK 28): tested on testnet.
- The policies, the period and the list are checked only when linking. docs/project/DECISIONS.md, "Layer 2", names what an owner can change afterwards.
- Evidence that the approach works: another project ran an allowlist policy with this same account program and spending limit [on testnet](https://github.com/JoseCToscano/stellar-x402-policies/blob/main/docs/testnet-results-kit.md). Do not use its contract as ours.

### 6.4 Layer 3: price feeds

Interface: [SEP-40](https://github.com/stellar/stellar-protocol/blob/master/ecosystem/sep-0040.md). Addresses: [oracle providers](https://developers.stellar.org/docs/data/oracles/oracle-providers).

| Need | Testnet contract | Call |
|---|---|---|
| XLM/USD | Reflector external feed `CCYOZJCOPG34LLQQ7N24YXBM7LL62R7ONMZ3G6WZAAYPB5OYKOMJRN63` | `lastprice(Asset::Other("XLM"))` |
| EURC/USD | The same Reflector feed. As built, the fiat feed `CCSSOHTBL3LEWUCBBEB5NJFC2OKFRC74OWEIJIZLRJBGAAU4VMU5NV4W` is not used | `lastprice(Asset::Other("EURC"))` |
| XLM/USD second source (FR-21) | RedStone adapter `CBIHT4HVRIT5OMVLSXZ44J2ZAXYBDDGOSCN3LTN2DOC6SWHDS5IP6BK3` | `read_price_data_for_feed("XLM")`: 8 decimals, time in milliseconds. It has no `decimals()` |

- Read `decimals()` and `base()` from the contract; do not hard-code them. Price = `price / 10^decimals`.
- Reflector [updates every 5 minutes](https://github.com/reflector-network/reflector-contract). Refuse a price older than `PRICE_MAX_AGE_SECONDS` (default 900) or dated in the future by more than 60 seconds.
- RedStone may go [12 to 24 hours](https://developers.stellar.org/docs/data/oracles/oracle-providers) between updates when prices are calm, so use a 25-hour limit for the second source only.
- **Decision, changed in ARCHITECTURE.md section 9 and built so:** EURC is charged at the feed's own price for EURC, not as one euro. One feed then serves both assets. On 28 December that price was 1.067 dollars.
- The second source has a price for XLM only. The two prices may differ by at most 2% of the lower one. RedStone's price is never charged. Since `a3eea5b` every XLM price that is used is compared, also when it only converts the network fee of a EURC payment. As tested at `4952b6e`, only when XLM was the asset that paid. EURC's own price has a single source.
- The age of a price is measured by this computer's clock. Prices are not cached. They are asked through a client with a 2-second limit and no second try. If the feed does not answer when the gateway starts, only the dollar is offered until the next start.
- **Decision:** add 5% to the highest possible cost for EURC and XLM, because the price can move before the charge. At the charge the new price is used only if neither the asset's price nor the XLM price is more than 5% away from the one saved when the request was accepted; otherwise the saved price is used, as when the feed fails. 5% is counted as a part of the lower of the two prices. A debt collected later uses its saved price if the market moved more. Built in `971e26f`. One wrong EURC price at the charge then cannot take a wallet's whole cap. Known limit: for EURC the network fee part can be up to 10.25% above the accepted one, when XLM rises and EURC falls by 5% each.
- USDC and DUSD charges use the fixed XLM rate of `config/prices.json` for the fee, always, and ask no feed. Built in `a3eea5b`. Before, they used the live XLM rate when it was fresh: the tester showed that a wrong XLM price at one feed then set a dollar payment's fee unchecked (H-13), and that a slow feed cost each dollar request 2 seconds.
- Known limits: after a start without prices, EURC and XLM stay off until the next start, and `/v1/usage?asset=XLM` then gets 400, so the gateway does not show a wallet its open XLM permission (`python3 demo.py --cancel` and the page of a gateway with prices still close it). The header `X-Payment-Asset` sent twice is read as its first value.
- With smart accounts, each asset would need its own rule and daily limit. **Not built:** with `PAYMENT_METHOD=smart_account` only the dollar is offered, and Layer 2 has no rule per asset ([DECISIONS.md](../docs/project/DECISIONS.md)).
- *Confirmed* on testnet on 28 December (task D1): the feeds are updating, Reflector lists XLM and EURC, and RedStone lists XLM.

## 7. Data storage

One SQLite file, `data/gateway.db`, not committed.

| Table | Fields | Note |
|---|---|---|
| `challenges` | id, address, message, expires_at, used_at | Sign-in |
| `tokens` | token_hash, address, expires_at | SHA-256 hash only, never the token |
| `rule_codes` | code, address, expires_at, used_at | Layer 2 |
| `accounts` | address, asset, payer, rule_id | Layer 2 links |
| `billing` | Fields in 5.2 | Never includes prompts or answers |
| `fee_credits` | address, asset, units | FR-11 |

The chain is the only truth for balances and caps; never store them. The simulated customer keeps its key in `data/demo_customer.json`, which the gateway code never opens.

## 8. Traceability

| Requirement | Technical requirements |
|---|---|
| FR-1 | **DR-1.1** `/v1/chat/completions` as in 4.2. **DR-1.2** `examples/chat.py` uses the official `openai` package with only `base_url` and `api_key` changed |
| FR-2 | **DR-2.1** Three adapters return `(text, finish_reason, usage)`. **DR-2.2** OpenAI: `reasoning_effort="none"`. Anthropic: `thinking={"type":"disabled"}`. Both avoid paying for hidden reasoning. **DR-2.3** A model is listed only if its key is set; the demo model is always listed. **DR-2.4** Demo answers begin with "[Simulated answer]" and records have `simulated: true` |
| FR-3 | **DR-3.1** Verify with `Keypair.from_public_key(address).verify_message(message, signature)` ([SEP-53](https://github.com/stellar/stellar-protocol/blob/master/ecosystem/sep-0053.md)). **DR-3.2** Mark the challenge used in the same database step that creates the token. **DR-3.3** 32 random bytes per token |
| FR-4 | **DR-4.1** The page builds `approve` with the user as source and Varial's `signTransaction`. **DR-4.2** Default cap 0.10, expiry seven days; both editable. In Layer 3 the page first offers 1.00 for XLM, because the network fee of one answer alone can be 0.1 XLM |
| FR-5 | **DR-5.1** Arithmetic in 5.3, `Decimal` only. **DR-5.2** `AllowancePayment.charge` calls `transfer_from` |
| FR-6 | **DR-6.1** Check in 5.3 before any provider call. **DR-6.2** If the chain cannot be read, refuse |
| FR-7 | **DR-7.1** One lock per wallet, held until the charge is `paid` or `unpaid`. **DR-7.2** Collect earlier amounts first; otherwise 402 |
| FR-8 | **DR-8.1** Page cancel goes from wallet to Stellar without the gateway. **DR-8.2** `python3 demo.py --cancel` does it for the simulated customer with the gateway stopped. **DR-8.3** `docs/DETAILS.md` gives the equivalent `stellar contract invoke ... -- approve` command |
| FR-9 | **DR-9.1** The page reads `/v1/usage` every 5 seconds and after each action |
| FR-10 | **DR-10.1** Separate `ai_cost` and `network_fee` in every record and row; `network_fee` is after credit |
| FR-11 | **DR-11.1** Save the actual fee from the transaction result; carry credit as in 5.3. If cut, charge the estimate and say so in the README |
| FR-12 | **DR-12.1** `demo.py` as in 10.4 |
| FR-13 | **DR-13.1** Browser-made key with the same `{address, signMessage, signTransaction}` functions as Varial. **DR-13.2** Only in demo mode |
| FR-14 | **DR-14.1** Page flow in 6.3. **DR-14.2** Link check in 6.3 |
| FR-15 | **DR-15.1** Spending-limit policy with 17,280 ledgers. **DR-15.2** `python3 demo.py --prove-cap` sends an over-budget transaction directly. Expect error 3221. In Layer 1 the same command expects error 9 |
| FR-16 | **DR-16.1** Recipient policy in 6.3. **DR-16.2** `python3 demo.py --prove-recipient` |
| FR-17 | **DR-17.1** `kit.rules.remove(ruleId)`. **DR-17.2** A missing rule reads as cap 0 |
| FR-18 | **DR-18.1** `PAYMENT_METHOD` picks the implementation in one place. **DR-18.2** A test fails if `providers`, `billing` or `api` imports a specific payment class |
| FR-19 | **DR-19.1** `X-Payment-Asset` and per-asset permissions. **DR-19.2** Save `asset_usd`, `xlm_usd` and `rate_time` |
| FR-20 | **DR-20.1** Freshness rule in 6.4, checked before the model call and again at charge time. If stale at charge time, or more than 5% away from the pre-check price, use the pre-check price and record its time |
| FR-21 | **DR-21.1** Compare two sources; refuse above 2% difference |
| FR-22 | **DR-22.1** `ANSWERS_PER_PAYMENT` and `PAY_AFTER_SECONDS`, sections 5.3 and 5.4. **DR-22.2** `python3 demo.py --shared-payment` starts the gateway with five answers per payment, asks five questions that one payment takes, cancels, and shows the next request refused. It asks no sixth question and leaves nothing owed, so that the account can be explained by the run's own output |
| NFR-1 | **DR-N1.1** No request field accepts a secret; any body containing a valid Stellar secret key is refused and not logged |
| NFR-2 | **DR-N2.1** `--prove-cap` passes for each layer shipped |
| NFR-3 | **DR-N3.1** Section 9. **DR-N3.2** Secret scan of the full history before submission |
| NFR-4 | **DR-N4.1** 16 KB body, 50 messages, 1024 output tokens, 60-second provider timeout |
| NFR-5 | **DR-N5.1** Section 5.4. **DR-N5.2** Test each crash point with `FakePayment` |
| NFR-6 | **DR-N6.1** Every error message has a cause and a next step |
| NFR-7 | **DR-N7.1** Lock files for Python and Node. **DR-N7.2** `demo.py` uses only Python's standard library until its environment exists |
| NFR-8 | **DR-N8.1** Section 11 |
| NFR-9 | **DR-N9.1** README built from REQUIREMENTS section 10 and trimmed to what shipped |
| NFR-10 | **DR-N10.1** Refuse to start unless the passphrase is testnet's and the RPC reports the same |

## 9. Security

**Secrets**
- Our secrets are the two provider keys, the gateway key, and in demo mode the DUSD issuer key. They live only in `.env`.
- Never commit `.env`, `data/`, `*.db`, or any `S...`, `sk-...` or `sgw_...` value. Create `.gitignore` in the first commit.
- Never log tokens, keys, signatures, prompts, answers, request headers or raw provider errors. Log the request ID, model, token counts, state and transaction hash.
- Use separate provider keys for this project with a low spending limit. Delete them after judging.

**Never serving what we cannot charge for**
- The pre-check fails closed: any doubt means no model call.
- One request per wallet at a time, and an unpaid record blocks the next one.
- Remaining exposure: one answer per wallet, or with `ANSWERS_PER_PAYMENT` above 1 that many answers per wallet and asset: N − 1 that wait, and the N-th if the payment then fails. The fee credit belongs to the wallet and the asset, also across smart accounts. One person can use many wallets, so do not run a public site with real provider keys.

**Other**
- Bind to `127.0.0.1` by default. No cross-origin access.
- Show model output on the page as plain text, never as HTML.
- Compare token hashes, use parameterised SQL, and check every address and signature format.
- `/demo/fund` and the throwaway wallet exist only when `DEMO_MODE=true`.
- One gateway key acts as spender, limited signer and fee payer. The receiving address is a separate account, whose key the gateway never opens (ARCH 7).

## 10. Environment and setup

### 10.1 Prerequisites
Git, Python 3.11 or later, Node 22.12 or later, and internet access. The Stellar CLI and Rust are needed only by whoever builds the FR-16 policy.

### 10.2 `.env.example`

```
# Copy to .env, or let "python3 demo.py" create it. Never commit .env.
# Put comments on their own lines: everything after "=" is the value.

NETWORK_PASSPHRASE="Test SDF Network ; September 2015"
RPC_URL=https://soroban-testnet.stellar.org
FRIENDBOT_URL=https://friendbot.stellar.org

# true: pay in DUSD, our own test dollar. false: pay in Circle's testnet USDC.
DEMO_MODE=true
# Testing only: the demo model waits this many seconds (0 to 45) before answering.
DEMO_DELAY_SECONDS=0
# allowance (Layer 1) or smart_account (Layer 2).
PAYMENT_METHOD=allowance

# Created by demo.py when empty.
GATEWAY_SECRET=
DEMO_ISSUER_SECRET=
# Public address that receives payments. Its secret is NOT stored here.
RECEIVER_ADDRESS=

USDC_ISSUER=GBBD47IF6LWK7P7MDEVSCWR7DPUWV3NY3DTQEVFL4NAT4AQH3ZLLFLA5

# Optional. A real model is listed only when its key is set.
OPENAI_API_KEY=
ANTHROPIC_API_KEY=

HOST=127.0.0.1
PORT=8000

# Layer 2. OpenZeppelin's programs on testnet, deployed by the smart-account-kit team.
ACCOUNT_WASM_HASH=c514d35ea67eaea9bfc1fb3327854c0c06111bc1ddebd4fe217c504c1004b9e1
WEBAUTHN_VERIFIER=CC7EKIHQP3TN4CARQDND6CEOY2UXLWWC2X5GHTD5NLAT7BG5GPZIOM3F
ED25519_VERIFIER=CAAVTMCBXEIBPR64EAASKFXERVPYFZA2JYP5A3BG6PESWEFUJX5IHKN4
SPENDING_LIMIT_POLICY=CC3CEYQAP6NPNFIYSWL5MVZRCPJZGWX4XO7WDEJOUVGO2FZX5OONYPA5
# Lets a rule pay only RECEIVER_ADDRESS. OpenZeppelin's program, deployed unchanged by us.
RECIPIENT_POLICY=CDG4KCV4A7WEV4RKGJMYCCBCGX7WMQN3H5VOT5UV4IMYJBPYYQE2SKIS
# Layer 3
PRICE_MAX_AGE_SECONDS=900

# One payment covers this many answers of a wallet in one asset (1 to 20), so that the network fee
# is paid once for all of them. With 1, every answer is paid at once, by a payment of its own.
ANSWERS_PER_PAYMENT=1
# Fewer answers are paid together when the oldest has waited this long (5 to 3600 seconds).
PAY_AFTER_SECONDS=60
```

`RECIPIENT_POLICY` and `PRICE_MAX_AGE_SECONDS` are for Layer 3. They are in the file since Layer 3: 1 to 3600 seconds. `ANSWERS_PER_PAYMENT` and `PAY_AFTER_SECONDS` are in the file since 29 December (FR-22, section 5.4). `python3 demo.py` and `python3 demo.py --smart-account` start their gateway with one answer per payment whatever `.env` says, because their steps wait for the payment of each answer; `--serve` alone keeps `.env`. A value outside its range stops the start. An empty value means "not set", and the default applies. So an empty `RECIPIENT_POLICY=`, as in an `.env` from before FR-16, means our contract, not "no limit".

In demo mode, DUSD takes the place of USDC and is labelled DUSD on the page. **Decision:** we issue DUSD ourselves so a fresh clone needs no website visit. Alternative: Circle's testnet USDC only, with a manual faucet step.

### 10.3 Testnet accounts
- **Gateway account:** made by `demo.py` and funded with test XLM by Friendbot. It needs no trustline.
- **Receiving account:** made by `demo.py`, with a trustline for DUSD and for USDC, and in Layer 3 one for EURC, which every start adds if it is missing. Without it, each payment in EURC would be refused after the answer. XLM needs none. Its key is in `data/receiver.json`, which the gateway never opens.
- **Circle's testnet USDC:** by hand from [faucet.circle.com](https://faucet.circle.com/), 20 USDC per address every two hours. The page lists Stellar Testnet. Whether it gives **EURC** on Stellar is *unconfirmed*.

### 10.4 The one command

`python3 demo.py` (`py demo.py` on Windows):
1. Check Python and Node versions, and explain how to fix a missing one.
2. Create `.venv`, install pinned packages, then `npm ci` and build the page.
3. Create `.env` from the example if missing, and fill in new testnet keys.
4. Fund the accounts, issue DUSD and deploy its token contract, skipping anything already done.
5. Start the gateway.
6. Run the simulated customer as a separate program: sign in, grant 0.10 DUSD, ask two questions, show payments, cancel, and be refused.
7. Print every transaction link and the page address. Keep running until Ctrl+C.

Other options: `--smart-account` (Layer 2, see below), `--cancel`, `--prove-cap`, `--prove-recipient`, `--serve` (skip step 6), `--test`.

Three test aids, approved by the founders on 26 December and used by `TEST_CASES.md`:
- `DEMO_DELAY_SECONDS` (setting, 0 to 45, default 0): the demo model waits before it answers, so a tester can cancel mid-answer (FR-7).
- `--keep-grant`: step 6 skips the cancel and the refusal, and prints the simulated customer's gateway token on the screen, never in a log. The grant stays open for testing `--cancel` (FR-8).
- `--prove-cancelled`: after a cancel or removal, tries a normal, in-budget charge directly on Stellar and prints the refusal. Works in both layers (FR-8, FR-17). A refusal at simulation is enough. If the charge would go through, it stops without sending it and reports a failure.

**Decision (the founders, 28 December):** the scripted demo covers both layers. `python3 demo.py --smart-account` makes a smart account, adds money and the rule, asks two questions, sends one payment above the budget and one to another address, which Stellar refuses, and removes the rule. A script cannot use a passkey, so it signs as the owner with a software key. The page uses a passkey. At first, only the page was to show Layer 2.

## 11. Testing

One command: `python3 demo.py --test`. It works offline once the first install is done. It runs pytest with `FakePayment` and fake providers.

**Billing cases that must pass** (prices 0.10 / 0.01 / 0.50, XLM 0.118)

| Case | Input | Expected units |
|---|---|---|
| Typical | 500 in, 300 out | AI cost 2,000 |
| Tiny | 1 in, 1 out | AI cost 6 |
| Rounds up | 3 in, all cached, 0 out | AI cost 1 (from 0.3) |
| Part cached | 1,000 in with 400 cached, 0 out | AI cost 640 |
| Fee | 23,039 stroops | Fee 2,719 |
| Total | Typical + Fee | 4,719 |
| Credit larger than fee | Fee 100, credit 150 | Fee charged 0, 50 carried |

**Also automated**
- Usage mapping for each provider, using saved sample responses.
- Pre-check at exactly the limit, one unit below, and with the chain unreachable.
- Challenge reuse, expiry and wrong wallet.
- Every step in 5.4, stopping before and after sending: exactly one payment each time.
- Two simultaneous requests from one wallet.
- Layer 2: signing output compared with a sample generated by the kit.
- Layer 3: stale, future and disagreeing prices.

**Manual script, Layer 1**
1. Fresh clone; run `python3 demo.py`. Open every link.
2. Open the page; use a throwaway wallet; grant 0.10; run `examples/chat.py` with the token.
3. Check that the row's total equals the amount in the explorer.
4. Cancel; ask again; expect a refusal.
5. Repeat with Varial and Circle's testnet USDC. Save the hashes for the README.
6. Run `--prove-cap`.
7. Set real provider keys; ask one question to each real model.

**Manual script, Layer 2**
1. Set `PAYMENT_METHOD=smart_account`; open the page; create a passkey account; fund it.
2. Grant a daily budget of 0.10; run the same `examples/chat.py`.
3. Run `--prove-cap`, and `--prove-recipient` if FR-16 shipped.
4. Remove access; ask again; expect a refusal.

**Manual script, Layer 3**
1. Grant and pay once each in EURC and XLM. Compare the rate shown with a public price site.
2. Set `PRICE_MAX_AGE_SECONDS=1`; expect refusals for EURC and XLM, and success for USDC.

## 12. Tasks

This is the plan of 26 December, with its cut lines. Layers 1 and 2 are built, with FR-16. [PLAN.md](../docs/project/PLAN.md) has what was done when, and the cut lines that count now.

**Agree first (30 minutes, together):** sections 3, 4 and 5.2. After that, change them only together.

**Founder A** takes Stellar and payments. **Founder B** takes models, billing and the page. Decide between you who is who; whoever is more comfortable with JavaScript should be B. Each task is meant for one sitting of one to three hours.

### Layer 1: finish by 27 Dec 20:00 UTC (23:00 Amman)

| ID | Task | Owner | Needs |
|---|---|---|---|
| A0 | Create the public repo, `.gitignore`, layout and `.env.example` | A | Agreement |
| A1 | **Risk test:** a throwaway script does `approve`, `transfer_from` and cancel on testnet with DUSD. Record hashes and actual fees | A | A0 |
| B1 | Provider adapters: demo (with `DEMO_DELAY_SECONDS`), OpenAI, Anthropic | B | A0 |
| B2 | Price table and billing arithmetic, with all tests in section 11 | B | A0 |
| A2 | `AllowancePayment`: status, estimate, charge, resolve | A | A1 |
| B3 | `FakePayment`, SQLite tables, billing states and crash tests | B | B2 |
| A3 | Sign-in and tokens | A | A0 |
| B4 | Chat endpoint with pre-check, locks and errors | B | B1, B3 |
| A4 | `demo.py`: setup, DUSD, start the gateway | A | A2 |
| B5 | Page: connect, sign in, grant, cancel, usage. Test Varial's `signMessage` against our check first | B | A3, B4 |
| A5 | Simulated customer, `--cancel`, `--prove-cap`, `--keep-grant`, `--prove-cancelled` | A | A4, B4 |
| B6 | Throwaway wallet (FR-13) | B | B5 |
| AB1 | Together: manual script, fresh clone on the other computer, first README | Both | All above |

### Layer 2: finish by 28 Dec 19:00 UTC (22:00 Amman)

| ID | Task | Owner | Needs |
|---|---|---|---|
| C1 | **Risk test:** Python signs one `transfer` from a smart account created on the kit's page or by C2 | A | AB1, C2 |
| C2 | Page: create the passkey account, with the throwaway fee payer | B | AB1 |
| C3 | Page: grant, link, fund and remove | B | C2 |
| C4 | `SmartAccountPayment` and the link check | A | C1 |
| C5 | Build and deploy the recipient policy; add it to the grant. **Drop at 28 Dec 15:00 UTC (18:00 Amman)** | A | C4 |
| C6 | Together: manual script, `--prove-cap` and `--prove-cancelled` for Layer 2, README update | Both | C3, C4 |

While waiting for C2, A reads the account source and writes the signing function and its test.

### Layer 3: only if Layer 2 is done; finish by 29 Dec 11:00 UTC (14:00 Amman)

**Decision:** Layer 3 is optional and starts only if Layer 2 met its cut line. Reason: Layer 2 sets the project apart and its schedule is tight. Alternatives: drop Layer 3 now, or make it a firm goal with an earlier Layer 2 cut line.

| ID | Task | Owner | Needs |
|---|---|---|---|
| D1 | **Risk test:** read XLM and EUR prices and their ages from testnet. Stop Layer 3 if they are stale | A | C6 |
| D2 | Price reader with freshness, then the second source | A | D1 |
| D3 | Per-asset permission, asset header and page selector | B | C6 |
| D4 | Together: manual script and README | Both | D2, D3 |

### Finish (29 Dec)

| ID | Task | Owner | By |
|---|---|---|---|
| E1 | Stop adding features | Both | 12:00 UTC (15:00 Amman) |
| E2 | Fresh-clone test on a clean computer; secret scan | A | 14:30 UTC (17:30 Amman) |
| E3 | Final README, contract IDs, hashes; optional video | B | 15:30 UTC (18:30 Amman) |
| E4 | Submit on DoraHacks, then open the submission and check every link | Both | 17:00 UTC (20:00 Amman) |

## 13. Repository layout and conventions

```
demo.py                 one command, standard library only
README.md  AGENTS.md  LICENSE  .env.example  .gitignore
requirements.in         the direct packages of section 1, with their pins
requirements.txt        exact versions, compiled from requirements.in
config/prices.json
docs/      DETAILS.md  page.png
  project/   PLAN.md  DECISIONS.md  STATUS.md  VERIFICATION.md  SUBMISSION.md
             L2_PASSKEY_TEST.md  WALLET_TEST.md    the record of the project
gateway/   main.py  settings.py  auth.py  chat.py  billing.py  rates.py  store.py  errors.py
           sending.py  patient_client.py  plain_errors.py  demo_fund.py
  providers/   base.py  openai_chat.py  anthropic_chat.py  demo.py
  payments/    base.py  allowance.py  smart_account.py  linking.py
customer/  simulated.py  smart_account.py    the demo customers; never imported by gateway/
tools/     testnet.py  prove.py  prove_smart_account.py
web/       index.html  package.json  package-lock.json  src/
  src/permission/   allowance.js  smartAccount.js    one for each payment method
examples/  chat.py  agent.py
tests/     fake_payment.py is `FakePayment`; browser/ drives the page in Chrome
```

- Type hints on public functions. Money is `int` units or `Decimal`, never `float`.
- Small functions, plain names, comments that explain why. No unused code or speculative options.
- Commit small and often, with clear messages. Only work done during the hackathon counts.
- **Decision:** MIT licence. No OpenZeppelin source is copied into the repo; link to the exact commit instead.

## 14. Research findings

Checked 26 December 2026. I could not reach Stellar testnet from my environment, so nothing here was tested live by me. Settled since then, on testnet: rows 2 and 3 (our own fees are in [DECISIONS.md](../docs/project/DECISIONS.md#the-recipient-limit-fr-16)), row 4 (the recipient policy works with this account) and row 14 (our signer works).

| # | Question | Finding | Status |
|---|---|---|---|
| 1 | Do token contracts support `approve` and `transfer_from` with an expiry? | Yes. `approve` takes `live_until_ledger`. The [token interface](https://developers.stellar.org/docs/tokens/token-interface) defines it, and the [Stellar Asset Contract](https://developers.stellar.org/docs/tokens/stellar-asset-contract) implements it | Confirmed |
| 2 | What does a pull cost? | No official figure found. A plain token `transfer` from a normal account was measured at [23,039 stroops](https://github.com/x402-foundation/x402/issues/3515) (0.0023 XLM). `transfer_from` also updates the allowance, so it may cost more | Unconfirmed for `transfer_from`; A1 measures it |
| 3 | What does a smart-account payment cost? | [Measured on testnet](https://github.com/JoseCToscano/stellar-x402-policies): 48,067 stroops with a spending limit, 81,462 with an allowlist as well. When stored data needed renewing: 318,897 and 503,028 | Confirmed as that project's results; ours may differ |
| 4 | Can a kit policy limit both daily amount and recipient? | The ready-made policy limits [amount only, and only for `transfer`](https://docs.openzeppelin.com/stellar-contracts/accounts/policies). A separate [recipient policy](https://github.com/OpenZeppelin/stellar-contracts/pull/1008) was merged on 4 December 2026. One rule can hold [up to 5 policies](https://docs.openzeppelin.com/stellar-contracts/accounts/context-rules) | Amount: confirmed. Recipient: source confirmed; unaudited, not in a full release, and untested with this account |
| 5 | Can Layer 2 use `transfer_from`? | The policy's [source](https://github.com/OpenZeppelin/stellar-contracts/blob/v0.8.0/packages/accounts/src/policies/spending_limit.rs) accepts only a call named `transfer` | Not possible |
| 6 | Is USDC on testnet? | Yes, with a published [issuer](https://developers.circle.com/stablecoins/quickstarts/transfer-usdc-stellar.md) and a [faucet](https://faucet.circle.com/) that lists Stellar Testnet | Issuer confirmed; faucet not tried |
| 7 | Is EURC on testnet? | Yes, with a published [issuer](https://developers.circle.com/stablecoins/eurc-contract-addresses.md) | Issuer confirmed; faucet supply unconfirmed |
| 8 | Which oracles have testnet addresses? | [Reflector, RedStone, Band, DIA, Pyth and Chainlink](https://developers.stellar.org/docs/data/oracles/oracle-providers). RedStone's testnet list includes XLM and USDC but not EURC | Addresses confirmed; live updates unconfirmed |
| 9 | How do we count tokens? | Bill from the response's usage field. Anthropic's counting endpoint is free but [described as an estimate](https://platform.claude.com/docs/en/build-with-claude/token-counting). OpenAI bills hidden reasoning [as output](https://developers.openai.com/api/docs/guides/reasoning) | Mostly confirmed. I found no single page from either company stating that the usage field equals the invoice |
| 10 | Model prices? | [GPT-6 Luna](https://developers.openai.com/api/docs/pricing.md) and [Claude Haiku 5.5](https://platform.claude.com/docs/en/about-claude/pricing): $0.10 in, $0.50 out per million | Confirmed |
| 11 | Does Luna support our settings? | It supports Chat Completions and [`reasoning_effort: none`](https://developers.openai.com/api/docs/models/gpt-6-luna.md) | Confirmed. `max_completion_tokens` is not in the pages I read: check in B1 |
| 12 | Extra charge for writing to OpenAI's cache? | The model page lists $0.125 per million for cache writes. I could not find how usage reports it | Unconfirmed; the possible loss is tiny at our sizes |
| 13 | How long is a ledger? | 5.0 seconds on testnet. From [ledger 5,408,025](https://github.com/JoseCToscano/stellar-x402-policies/blob/main/deployments/testnet.json) (27 Oct, 01:15 UTC) to [5,540,313](https://developers.stellar.org/docs/networks/software-versions) (3 Nov, 17:00 UTC). The kit also assumes 17,280 per day | My calculation; may change |
| 14 | Can Python handle Protocol 30 and smart accounts? | [SDK 17.1.0](https://github.com/StellarCN/py-stellar-base) supports both, plus SEP-53 | Confirmed in source; our signer is untested |
| 15 | Does Varial sign messages by SEP-53? | Its SDK offers [`signMessage`](https://github.com/stellar/freighter/blob/master/@stellar/freighter-api/src/signMessage.ts) returning base64 text. I did not find a statement of the exact format | Unconfirmed; first step of B5 |
| 16 | Rules on teams? | Allowed. Every entrant must be 18 or over and meet the location and sanctions rules | Confirmed by the founders' digest of the [rules](https://dorahacks.io/hackathon/stellar-hacks-full-orbit/rules) |
| 17 | Rules on AI-written code? | Nothing prohibits it | Confirmed by the digest |
| 18 | Rules on reselling model access? | The digest mentions none, but third-party services must be used within their terms. [Anthropic](https://www.anthropic.com/legal/commercial-terms?facet2=pdf) bars unapproved resale; [OpenAI](https://openai.com/policies/business-terms) bars reselling account access | Provider terms confirmed; how they apply to a free demo is unconfirmed |
| 19 | Has this been done? | [An x402 AI gateway on Stellar](https://github.com/mallonepay/pay-per-token-llm-gateway) exists. Stellar's own [MPP sessions](https://developers.stellar.org/docs/build/agentic-payments/mpp) suit frequent small payments but need a deposit first | Confirmed. Check the [ecosystem list](https://github.com/lumenloop/stellar-ecosystem-db) before claiming to be first at anything |

## 15. Tooling

Nothing has been installed. Stars and dates were read on 26 December 2026; "last push" stands in for the last commit date.

### Recommended

| Tool | Maintainer | Stars | Last push | Licence | What it does | Flag |
|---|---|---|---|---|---|---|
| [Stellar Docs MCP](https://developers.stellar.org/docs/build/building-with-ai) | Stellar | n/a (hosted) | n/a | n/a | Searches the official docs | Remote server; no sign-in |
| [Stellar Dev Skill](https://github.com/stellar/stellar-dev-skill) (also at [skills.stellar.org](https://skills.stellar.org/)) | Stellar | 67 | 23 Dec 2026 | Apache-2.0 | Guidance on contracts, SDKs, wallets and smart accounts | Its README says it is AI-generated and under review. Read a plugin before installing it |
| [Raven MCP](https://github.com/stellar-experimental/stellar-raven) | Stellar (experimental) | 17 | 23 Dec 2026 | Apache-2.0 | Docs plus live ecosystem data | **Needs a browser sign-in** |
| [llms.txt](https://developers.stellar.org/llms.txt) | Stellar | n/a | n/a | n/a | Index of the docs for AI tools | A text file; nothing to install |

Run these yourselves in Claude Code ([source](https://developers.stellar.org/docs/build/building-with-ai)):
```
claude mcp add --transport http --scope user stellar-docs "https://developers.stellar.org/mcp"

/plugin marketplace add stellar/stellar-dev-skill
/plugin install stellar-dev@stellar-dev

claude mcp add --transport http stellar-raven "https://raven.stellar.org/mcp"
#   then run /mcp, choose stellar-raven, choose Authenticate
```

### Optional or not recommended

| Tool | Maintainer | Stars | Last push | Licence | What it does | Verdict |
|---|---|---|---|---|---|---|
| [OpenZeppelin skills](https://github.com/OpenZeppelin/openzeppelin-skills) | OpenZeppelin | 231 | 11 Nov 2026 | AGPL-3.0 | Sets up and upgrades their contracts, including on Stellar | Skip; we write no contract |
| [OpenZeppelin MCP](https://github.com/OpenZeppelin/openzeppelin-mcp) | OpenZeppelin | 30 | 21 Dec 2026 | AGPL-3.0 | Generates contracts from templates | Skip, same reason |
| [Trail of Bits skills](https://github.com/trailofbits/skills) | Trail of Bits | 9,156 | 23 Dec 2026 | CC-BY-SA-4.0 | Security review, Python and Rust quality | Optional for a final review: `/plugin marketplace add trailofbits/skills`. Some plugins may run scripts; read them first |
| [Context7](https://github.com/upstash/context7) | Upstash | 66,962 | 25 Dec 2026 | MIT | Current docs for general libraries | Optional; third-party server |
| [Policywright](https://communityfund.stellar.org/project/policywright-j8x) | Community | not checked | not checked | not checked | Generates smart-account policies | Skip; generated contracts are out of scope |
| [syronlabs/stellar-mcp](https://github.com/syronlabs/stellar-mcp) | Community | 18 | 23 Jun 2025 | MIT | Horizon and contract access | Skip; 18 months old |
| [stellar-x402-policies](https://github.com/JoseCToscano/stellar-x402-policies) | Community | 0 | 5 Nov 2026 | Apache-2.0 | x402 with smart-account policies | Read as a reference only |

Install as little as possible: the first two are enough to start.

## 16. Definition of done and submission

**Every layer:** all its "must" checks pass on testnet, the test command passes, its manual script was followed by the person who did *not* write the code, the README matches reality, and the work is pushed.

- **Layer 1:** FR-1 to FR-10 and FR-12 pass; a Circle USDC payment is recorded; fresh clone works on a second computer.
- **Layer 2:** FR-14, FR-15, FR-17 and FR-18 pass; Layer 1 still passes; FR-16 passes or is listed as not included.
- **Layer 3:** FR-19 and FR-20 pass; earlier layers still pass; FR-21 passes or is listed as not included.

**Submission checklist**
- [ ] Both founders have read the official rules and confirmed they are eligible.
- [ ] Registered on DoraHacks; payee agreed (needs photo ID, selfie and tax form within 14 days of winning).
- [ ] Repository is public with a licence.
- [ ] README says what it does, who it is for, how to run it, and what is unfinished or mocked.
- [ ] "How to run" lists prerequisites, environment variables without secrets, and `python3 demo.py`.
- [ ] Contract IDs and transaction hashes are listed, dated and open correctly. Contracts deployed by others are credited to them.
- [ ] README names the provider-terms risk, the network-fee finding and the unaudited contracts.
- [ ] README is factual and contains nothing addressed to judges or AI reviewers.
- [ ] Secret scan of the full history is clean.
- [ ] Fresh-clone test passed after the last commit.
- [ ] Submitted by 29 Dec 17:00 UTC (20:00 Amman). The DoraHacks countdown is the official clock.
