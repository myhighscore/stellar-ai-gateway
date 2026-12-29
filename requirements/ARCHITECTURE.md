# Architecture: pay-as-you-go AI gateway on Stellar

Version 1, 26 December 2026, written before the build. Layers 1 and 2 are built. On 28 December 2026, this document was brought into line with them; Layer 3 is built, for the allowance only, and on `main` since 29 December 2026, and sections 3.5, 4.2, 4.3 and 10 say what its code does. A tester who wrote none of the code tested it at `4952b6e` on 28 and 29 December (TEST_CASES.md, sixth round). Three decisions of the lead of 29 December are built in `a3eea5b`, `971e26f` and `7890e10` and tested by the engineer, and again by an independent tester at `489404d` on 29 December (TEST_CASES.md, seventh round: 20 of 20 rows passed, without a payment in EURC) (3.5). It follows `REQUIREMENTS.md` (the FR and NFR numbers) and `DEVELOPER_REQUIREMENTS.md` (called **DEV** below).

**Words used.** *Unit*: the smallest amount of an asset, 0.0000001. *Stroop*: the same thing for XLM, the coin that pays Stellar's fees. *Ledger*: one Stellar block, about 5 seconds. *Simulate*: ask a Stellar server what a transaction would do and cost, without sending it. *Passkey*: a key locked in a phone or laptop, used by fingerprint, face or PIN. *Cap*: the most the user lets us take.

**Labels.** "Decision:" marks a choice you can overrule.

---

## 1. Overview

The gateway is one Python program that gives a developer a single address for several AI models. Each answer is paid for from the developer's own Stellar wallet, after it arrives, for exactly what it cost plus the network fee. The user sets a cap that Stellar itself enforces, and can cancel without us. Everything runs on Stellar testnet.

```mermaid
flowchart LR
  App["User's app<br/>(standard OpenAI library)"]
  Wallet["User's wallet<br/>(Varial, throwaway or passkey)"]
  GW["Our gateway<br/>(one Python process)"]
  AI["AI providers<br/>(OpenAI, Anthropic, demo model)"]
  ST["Stellar testnet"]
  App -->|"chat request and gateway token"| GW
  GW -->|"answer"| App
  GW -->|"prompt, using our provider key"| AI
  Wallet -->|"grant or cancel, sent directly"| ST
  GW -->|"check cap, then charge"| ST
```

The wallet's arrow goes straight to Stellar and never through us. That is why the user can cancel without our cooperation.

## 2. Components

| Component | Single responsibility | Depends on | Satisfies |
|---|---|---|---|
| `main` | Read settings, pick the payment method, start the server | everything below | FR-18, NFR-10 |
| `auth` | Turn one wallet signature into a gateway token | `store` | FR-3, NFR-1 |
| `chat` | Run one request in order: check, call, save, answer, charge | `providers`, `billing`, the payment interface | FR-1, FR-6, FR-7, NFR-4, NFR-6 |
| `providers` | Call one model; return text and token counts | the provider's library | FR-2 |
| `billing` | Token prices, arithmetic, and each charge's state | `rates`, `store`, the payment interface | FR-5, FR-7, FR-10, FR-11, NFR-5, NFR-8 |
| `rates` | Say what one unit of an asset is worth in dollars | settings; Stellar in Layer 3 | FR-19, FR-20, FR-21 |
| `payments` | Read the cap, estimate the fee, move the money | Stellar; `store` for Layer 2 links | FR-4, FR-5, FR-14 to FR-17, NFR-2 |
| `store` | Read and write one SQLite file | nothing | FR-9, NFR-5 |
| `web` | The page: sign in, grant, cancel, see usage | gateway API, wallet, Stellar | FR-4, FR-8, FR-9, FR-13, FR-14, FR-17 |
| `demo.py` and `customer` | One command that sets up and shows everything | the gateway's public API, Stellar | FR-8, FR-12, FR-15, FR-16, NFR-7 |

NFR-3 (no leaked secrets) applies to every component. NFR-9 (an honest README) is a writing task, not a component.

```mermaid
flowchart TB
  subgraph Browser
    Core["Page core:<br/>chat, prices, usage"]
    Perm["Permission module:<br/>grant and cancel"]
  end
  subgraph Gateway["Gateway, one Python process"]
    Auth["auth"]
    Chat["chat"]
    Prov["providers"]
    Bill["billing"]
    Rates["rates"]
    PI{{"Payment interface"}}
    L1["AllowancePayment<br/>(Layer 1)"]
    L2["SmartAccountPayment<br/>(Layer 2)"]
    Store[("store: SQLite file")]
  end
  Core --> Auth
  Core --> Chat
  Chat --> Prov
  Chat --> Bill
  Chat --> PI
  Bill --> Rates
  Bill --> Store
  Bill --> PI
  Auth --> Store
  PI --> L1
  PI --> L2
  Prov --> AI["AI providers"]
  L1 --> ST["Stellar testnet"]
  L2 --> ST
  Rates -.->|"Layer 3 only"| ST
  Perm --> ST
```

**The rule that keeps layers separate:** only `main` names a payment class. An automated test fails if `chat`, `billing`, `rates` or `providers` imports one.

The page's core is also the same under both methods. Granting cannot be: one method needs a wallet approval, the other a passkey. So that one part is swapped, and both versions export the same `grant()` and `cancel()`.

## 3. Key flows

### 3.1 Granting permission

**Layer 1: a token allowance.** The user tells the token contract, "this gateway may take up to 0.10 from me, until this date."

```mermaid
sequenceDiagram
  actor U as User
  participant P as Page
  participant W as Wallet
  participant S as Stellar
  participant G as Gateway
  U->>P: Sign in
  P->>G: POST /auth/challenge
  G-->>P: One-time message
  P->>W: Sign this message
  W-->>P: Signature
  P->>G: POST /auth/token
  G-->>P: Gateway token
  U->>P: Allow 0.10 for seven days
  P->>W: Approve this transaction
  W-->>P: Signed transaction
  P->>S: approve(user, gateway, amount, expiry)
  S-->>P: Confirmed
  P->>G: GET /v1/usage
  G->>S: Read allowance and balance
  G-->>P: Cap remaining 0.10
```

| Step | What can go wrong | What happens |
|---|---|---|
| Sign in | Message expired, reused, or signed by another wallet | Refused; the page asks for a new one |
| Approve | User declines in the wallet | Nothing changes |
| Send | No XLM for the fee, or the account cannot hold the asset yet | The page names what is missing; nothing is granted |
| Read back | Stellar is unreachable | The page says it cannot read the cap, and does not guess |

**Layer 2: a limited signer.** The user's money sits in a smart account, a wallet that is itself a program with rules. The user adds one rule: "this gateway's signature is valid only for transfers of this token, up to this much a day."

```mermaid
sequenceDiagram
  actor U as User
  participant P as Page
  participant K as Passkey
  participant S as Stellar
  participant G as Gateway
  Note over U,G: The user has already signed in, as in Layer 1
  U->>P: Create smart account
  P->>K: Create passkey
  P->>S: Deploy account owned by the passkey
  U->>S: Move test dollars into the account
  P->>G: POST /v1/permission/code
  G-->>P: Single-use rule name
  P->>K: Approve adding the rule
  P->>S: add_context_rule(token, name, gateway key, daily limit, recipient)
  P->>G: POST /v1/permission/link (account, rule id)
  G->>S: Read the rule and check every field
  G-->>P: Linked
```

| Step | What can go wrong | What happens |
|---|---|---|
| Create account | No passkey support, or the page was opened at `127.0.0.1` | The page asks for a supported browser, or to open `http://localhost:8000`. Passkeys need a name, not a number |
| Add rule | Passkey prompt cancelled | Nothing changes; the account is still usable |
| Link | Someone claims an account that is not theirs | Refused. Only the account's owner could have put our single-use code on a rule |
| Link | The rule is missing a limit, has another signer, renews its budget faster than once a day, or may pay another address | Refused, naming the field that is wrong |

### 3.2 A request, from prompt to charge

```mermaid
sequenceDiagram
  participant A as User's app
  participant G as Gateway
  participant D as SQLite
  participant M as AI model
  participant S as Stellar
  A->>G: POST /v1/chat/completions
  G->>G: Check token, sizes, wallet lock
  G->>D: Any earlier charge unfinished?
  G->>S: Read balance and cap
  G->>G: Is worst-case cost covered?
  alt Not covered
    G-->>A: 402 with the reason, no model call
  else Covered
    G->>M: Prompt
    M-->>G: Answer and token counts
    G->>D: Save record as "answered"
    G-->>A: Answer
    Note over G,S: The rest runs after the reply is sent
    G->>S: Simulate the payment to get its fee
    G->>D: Save transaction hash as "submitted"
    G->>S: Send the payment
    S-->>G: Success
    G->>D: Save "paid" and the actual fee
  end
```

**The check before the model runs** (exact formula in DEV 5.3):

`worst case = longest possible input + longest allowed answer + highest network fee`

The request goes ahead only if the balance and the cap are both at least that much. Input is counted in bytes, because one token always covers at least one byte.

**Example.** A 500-byte prompt with the default 512-token answer needs about $0.012 available, nearly all of it for the possible network fee. The real charge is usually far less: 500 tokens in and 300 out cost $0.0002, plus the fee in section 6.4. So the last cent or so of any cap cannot be spent.

| Step | What can go wrong | What happens |
|---|---|---|
| Token, size, lock | Bad token, oversized request, the last charge is still settling, or three requests of this wallet are waiting already | 401, 413 or 429. Nothing spent |
| Read cap | Stellar unreachable | 503, no model call. If in doubt, we refuse |
| Model call | Error, timeout, or no token counts returned | 502. The user is not charged; we may owe the provider |
| Save record | The gateway crashes before saving | The user pays nothing; we lose one model call |
| Reply | The app disconnects after the record is saved | The user is still charged, because we paid for the answer |
| Charge | Fails | See 3.3 |

**With `ANSWERS_PER_PAYMENT` above 1** (FR-22; the default is 1, and then nothing here applies). The record is saved as "answered" and the answer is sent, as above, but no payment follows yet, and the wallet's lock is free again. One payment takes all "answered" records of the wallet in one asset:

- when that many wait: the request that brings the last one starts the payment and keeps the lock until it ends;
- when the oldest has waited `PAY_AFTER_SECONDS` (60): a timer looks every 5 seconds and pays under the wallet's lock;
- when the gateway starts;
- before a request that the cap or the balance does not cover together with what waits.

The timer pays one wallet after another, about 5 seconds each. It does not try a failed payment again: that one is collected before the wallet's next request and at the next start, as with one answer per payment, because a wallet that cancelled would otherwise be tried every five seconds for ever.

The check before the model runs becomes `worst case + the AI costs of the answers that wait`, with the highest network fee counted once. What waits in EURC or XLM is counted with 5% added. If that is not covered and something waits, the gateway pays what waits first, which is owed in any case, and checks the request alone. In dollars that second check never passes, because the payment lowers the cap and the balance by what waits plus a fee: the request is refused right after a payment, and the refusal does not mention it. In EURC and XLM it passes when 5% of what waits is more than the fee, because the payment takes the costs without the 5% ([DECISIONS](../docs/project/DECISIONS.md#after-the-independent-test-of-the-shared-payment)).

The payment is simulated once, for the sum of the AI costs. Each record keeps its own AI cost; the fee and the fee credit are written on the newest record, so the totals of the records add up to the payment.

### 3.3 A charge that fails after the answer was served

The danger is charging twice. A payment may have gone through even if we never heard back. So we write down the transaction's unique hash **before** sending it, and every transaction expires after 60 seconds.

```mermaid
stateDiagram-v2
  [*] --> answered: model replied, record saved
  answered --> submitted: hash saved, then sent
  submitted --> paid: Stellar says success
  submitted --> unpaid: Stellar says failed
  submitted --> unpaid: not found, and past its expiry time
  answered --> unpaid: simulation refused, nothing sent
  unpaid --> submitted: retried
  paid --> [*]
```

```mermaid
sequenceDiagram
  participant A as User's app
  participant G as Gateway
  participant S as Stellar
  Note over A,S: The user cancelled while the answer was being written
  G->>S: Simulate the charge
  S-->>G: Refused
  G->>G: Save as "unpaid"
  A->>G: Next request
  G->>S: Try the unpaid charge again
  S-->>G: Refused
  G-->>A: 402 unpaid_balance, naming the AI cost and the highest network fee
  Note over A,S: The user grants permission again
  A->>G: Next request
  G->>S: Charge the unpaid amount
  S-->>G: Success
  G->>G: Continue with the new request
```

| Step | What can go wrong | What happens |
|---|---|---|
| Before sending | Gateway crashes | On restart, the "answered" record is charged once |
| After sending | Gateway crashes | On restart, it looks the saved hash up instead of paying again |
| Waiting | Stellar never shows the transaction | We wait until Stellar's own clock passes the expiry. The old payment can then never happen, so a new one is safe |
| Retrying | The user never returns | We lose that one answer. The wallet stays blocked |

A retry is simulated first, so a payment that would be refused costs us no fee.

**Several answers in one payment.** The states are the same, and the records of one payment change state together. The hash is saved on all of them in one statement before the payment is sent. Success marks all of them paid and adjusts the fee credit in one database transaction; a failure or a refused simulation marks all of them unpaid. After a crash before sending, the restart pays everything that waits with one payment per asset. After a crash after sending, it looks the one shared hash up. While a payment is sent or has failed, the wallet gets no answer in any asset until it is settled; an unpaid group is tried again as a whole by the wallet's next request or by a restart, not by the timer. For more than one answer the refusal reads "5 earlier answers wait to be paid: …", with the sum of the AI costs and the highest network fee. If the user never returns, we lose up to `ANSWERS_PER_PAYMENT` answers in each asset.

### 3.4 Cancelling

```mermaid
sequenceDiagram
  actor U as User
  participant P as Page or command line
  participant S as Stellar
  participant G as Gateway
  U->>P: Cancel
  alt Layer 1
    P->>S: approve(user, gateway, 0, current ledger)
  else Layer 2
    P->>S: remove_context_rule(rule id), signed by passkey
  end
  S-->>P: Confirmed
  Note over G,S: The gateway is told nothing and need not be running
  G->>S: Next cap check
  S-->>G: Zero, or no such rule
  G->>G: Refuse with 402
```

**With our gateway switched off:**
- Layer 1: `python3 demo.py --cancel`, or the Stellar command in [docs/DETAILS.md](../docs/DETAILS.md#cancel-without-the-gateway).
- Layer 2: a passkey works only at the address where it was made. The same page gives this command, which serves the already-built page at the same address: `python3 -m http.server 8000 --bind 127.0.0.1 --directory web/dist`. The page keeps its last public settings and rule id in the browser, so it does not need our API. This is the option you chose.

| Step | What can go wrong | What happens |
|---|---|---|
| Send | The transaction fails | The page says "not cancelled" and offers a retry |
| Timing | A charge is already on its way | Whichever reaches Stellar first wins. If cancel wins, 3.3 applies |
| Layer 2 | The user cleared their browser data or lost the passkey | They cannot cancel by hand. The rule still expires by itself, after seven days by default |

### 3.5 Pricing in EURC or XLM (Layer 3)

Only the price changes. The payment call is the same one, with a different `asset`.

As built: EURC and XLM can be paid only with `PAYMENT_METHOD=allowance`. With a smart account the gateway uses `FixedRates` and offers only the dollar, because the page's code for budgets removes every other rule of the gateway (see [DECISIONS.md](../docs/project/DECISIONS.md)).

```mermaid
sequenceDiagram
  participant A as User's app
  participant G as Gateway
  participant R as rates
  participant O as Price feeds on Stellar
  participant M as AI model
  participant P as Payment interface
  A->>G: Chat request, X-Payment-Asset: XLM
  G->>R: Price of XLM?
  R->>O: Reflector lastprice, then RedStone
  alt Missing, too old, or more than 2% apart
    G-->>A: 503 price_unavailable, no model call
  else Fresh
    G->>G: Worst-case check, plus 5% for price movement
    G->>M: Prompt
    M-->>G: Answer
    G-->>A: Answer
    G->>R: Price again, at charge time
    alt Fresh, and no more than 5% away from the saved price
      G->>P: charge(user, amount at new price, XLM)
    else Stale, missing, or more than 5% away
      G->>P: charge(user, amount at the saved price, XLM)
    end
  end
```

The rule of the second price, built in `971e26f`: At the charge the new price is used only if neither the asset's price nor the XLM price is more than 5% away from the one saved when the request was accepted; otherwise the saved price is used, as when the feed fails. 5% is counted as a part of the lower of the two prices. A debt collected later uses its saved price if the market moved more.

| Step | What can go wrong | What happens |
|---|---|---|
| Start | No feed answers when the gateway starts | It starts with `FixedRates`, offers only the dollar until the next start, and the 400 for another asset says why |
| Any price | The server answers slowly | Prices are asked through a client of their own, with a limit of 2 seconds and no second try. After that the price counts as missing. Only the two reads at the start use the patient client |
| First price | Stale (older than `PRICE_MAX_AGE_SECONDS`, 900), missing, more than 60 seconds in the future, not above zero, or the two XLM prices are more than 2% of the lower one apart (RedStone's at most 25 hours old). Since `a3eea5b` every XLM price that is used is compared with RedStone, also when it only converts the network fee of a EURC payment. As tested at `4952b6e`, only when XLM was the asset that paid | Refused with 503 `price_unavailable` before the model runs. The dollar still works. Since `a3eea5b` a dollar asks no feed, and its fee always uses the fixed XLM price of `config/prices.json`, as before Layer 3. As tested at `4952b6e`, it used the feed's XLM price when that was fresh, without the comparison (H-13 in TEST_CASES.md) |
| First price | Accepted | It is fixed for this request (`Cover`), and saved in the billing row together with the answer: `asset_usd`, `xlm_usd`, `rate_time` |
| Second price | Stale or missing after the answer was served | The saved price is used and its time stays recorded, also after a restart. This is the option you chose |
| Second price | Fresh | At the charge the new price is used only if neither the asset's price nor the XLM price is more than 5% away from the one saved when the request was accepted; otherwise the saved price is used, as when the feed fails. 5% is counted as a part of the lower of the two prices. A debt collected later uses its saved price if the market moved more. Built in `971e26f`. When the new price is used, the AI cost in EURC or XLM is worked out again from the row's tokens at the new price, and the row gets the new price. A row in dollars keeps its AI cost and its fixed XLM price |
| Charge | The price moved more than 5% between acceptance and charge | The charge uses the saved price, since `971e26f`. Before, the new price was used whatever it was, and the charge could exceed the cap (3.3): with EURC's single feed, one wrong price could take up to the wallet's whole cap. Known limit: for EURC the network fee part can be up to 10.25% above the accepted one, when XLM rises and EURC falls by 5% each ([DETAILS.md](../docs/DETAILS.md)) |

## 4. Interfaces

### 4.1 Payment interface

Same shape as DEV section 3, with one addition: `PaymentRefused`.

```python
@dataclass(frozen=True)
class PermissionStatus:
    payer: str                  # G... in Layer 1, C... in Layer 2
    balance: int                # units the payer can actually spend
    cap_remaining: int          # 0 when missing, expired or cancelled
    expires_ledger: int | None

@dataclass(frozen=True)
class ChargeResult:
    status: Literal["paid", "failed", "pending"]
    tx_hash: str | None         # None when nothing was sent
    fee_stroops: int | None     # what the network really charged
    error: str | None           # short code

class PaymentRefused(Exception):   # NEW: Stellar says this payment would fail
    code: str

class PaymentMethod(Protocol):
    def status(self, user: str, asset: str) -> PermissionStatus: ...
    def max_fee_stroops(self) -> int: ...
    def estimate_fee(self, user: str, amount: int, asset: str) -> int: ...   # may raise PaymentRefused
    def charge(self, user: str, amount: int, asset: str,
               on_signed: Callable[[str, int], None]) -> ChargeResult: ...
    def resolve(self, tx_hash: str, valid_until: int) -> ChargeResult: ...
```

`charge` is your `charge(user, amount, asset)`. `on_signed(tx_hash, valid_until)` runs just before sending, so billing can save the hash.

| | `AllowancePayment` | `SmartAccountPayment` |
|---|---|---|
| `status` | `allowance` and `balance` on the token | the rule on the account, the spend history on the policy, and `balance` |
| `charge` calls | `transfer_from(gateway, user, receiver, amount)` | `transfer(account, receiver, amount)` |
| Who authorises | The gateway, as the approved spender | The gateway, as a limited signer on the user's account |
| Who pays the fee first | The gateway | The gateway |
| Extra setup | none | the link between user and account (4.3) |

**Errors that mean "nothing available", not "broken".** I confirmed on testnet that these reads fail instead of returning zero, so both classes treat them as zero:

| Error | Meaning |
|---|---|
| Token contract 13 | This account has never held this asset |
| Token contract 6 | This account does not exist |
| Spending policy 3220 | The rule was removed |

A policy refusal inside a smart account shows up as a general "authorisation failed" error, with the policy's own number (such as 3221) only in the diagnostic details. So the code never branches on that number. `status` works out the reason for the message.

### 4.2 Provider and price interfaces

DEV describes the provider adapter in one line; this makes it exact.

```python
@dataclass(frozen=True)
class Usage:
    input_tokens: int           # includes cached ones
    cached_input_tokens: int
    output_tokens: int

@dataclass(frozen=True)
class Completion:
    text: str
    finish_reason: Literal["stop", "length", "content_filter"]
    usage: Usage

class Provider(Protocol):
    def complete(self, model: str, messages: list[dict], max_output_tokens: int) -> Completion: ...

@dataclass(frozen=True)
class Rate:                     # everything as Decimal, never float
    asset_usd: Decimal
    xlm_usd: Decimal            # converts the network fee
    published_at: int | None    # None for the fixed rate

class RateSource(Protocol):
    def get(self, asset: str) -> Rate: ...      # raises PriceUnavailable
```

- **Adding a model** from a company we already support: one entry in `config/prices.json`.
- **Adding a company:** one new file with `complete`, and one line in the provider list.
- `RateSource` has two versions: `FixedRates` (Layers 1 and 2; it raises `PriceUnavailable` for anything but a dollar) and `OracleRates` (Layer 3, allowance only).

### 4.3 HTTP endpoints

Request and response shapes are in DEV section 4 and stay as they are, except where noted.

| Endpoint | Token | Purpose | Change to DEV |
|---|---|---|---|
| `POST /auth/challenge` | no | Get a message to sign | none |
| `POST /auth/token` | no | Swap the signature for a token | none |
| `POST /v1/chat/completions` | yes | Ask a model | Layer 3 adds the header `X-Payment-Asset`; without it the dollar pays. An asset that is not offered gets 400 |
| `GET /v1/models` | no | List usable models | none |
| `GET /v1/usage` | yes | Balance, cap, records | Layer 3 adds `?asset=XLM`; the default is unchanged. Balance, cap and unpaid amount are in that asset, and the records list every asset. Since FR-22 the reply also has `waiting`: the sum of the AI costs of the answers that wait for a shared payment in that asset, or null. `unpaid` is the sum of the unpaid records in that asset. Both are AI costs without the network fee. With the default, an answer shows under `waiting` for the moment before its payment is sent |
| `GET /config` | no | Public settings for the page | adds `receiver_address`, and since FR-22 `answers_per_payment` |
| `GET /healthz` | no | Is it running? | none |
| `POST /demo/fund` | no | Test dollars, demo mode only | none |
| `POST /v1/permission/code` | yes | Layer 2: get a single-use rule name | served by the smart-account module |
| `POST /v1/permission/link` | yes | Layer 2: connect the account | served by the smart-account module |

With Layer 1 selected, the last two do not exist.

```json
// POST /v1/permission/link
{"account": "C...", "rule_id": 1}
// reply
{"payer": "C...", "status": "linked"}

// any refusal
{"error": {"message": "Your remaining cap is 0.0100000 and this request could cost up to 0.0121140 DUSD, of which 0.0118000 is the network fee. Grant a higher cap. A shorter answer lowers only the rest.",
           "type": "payment_required", "code": "insufficient_permission"}}
```

## 5. Data

One file, `data/gateway.db`, kept out of the repository.

| Table | Holds | Layer |
|---|---|---|
| `challenges` | id, address, message, expiry, used time | 1 |
| `tokens` | **hash** of the token, address, expiry | 1 |
| `billing` | one row per answer: model, token counts, prices used, AI cost, fee, total, state, transaction hash and expiry | 1 |
| `fee_credits` | address, asset, units owed back | 1 (FR-11) |
| `rule_codes` | code, address, expiry, used time | 2 |
| `accounts` | address, asset, smart account, rule id | 2 |

The billing row's exact fields are in DEV 5.2. Layer 3 adds no table; the rate fields are already there.

**Deliberately not stored**

| Not stored | Why |
|---|---|
| User keys and passkeys | We never receive them |
| Prompts and answers | We do not need them to bill |
| Gateway tokens | Only a hash, so a stolen database cannot be used to log in |
| Balances and caps | Stellar is the only truth; a copy could be wrong |
| Any secret in logs | Logs hold only request id, model, token counts, state and transaction hash |

Provider keys and the gateway key live in `.env`, never in the database or the repository.

## 6. On-chain design

### 6.1 Contracts we call

We write none. I read all of these on testnet on 26 December, except where noted.

| Contract | Written by | Address | Status |
|---|---|---|---|
| USDC token | Stellar (built in), issued by Circle | `CBIELTK6YBZJU5UP2WWQEUCYKLPU6AUNZ2BQ4WWFEIE3USCIHMXQDAMA` | Live, 7 decimals |
| EURC token | same | `CCUUDM434BMZMYWYDITHFXHDMIVTGGD6T2I5UKNX5BSLXLW7HVR4MCGZ` | Live, 7 decimals |
| XLM token | Stellar | `CDLZFC3SYJYDZT7K67VZ75HPJVIEUVNIXF47ZG2FB2RMQQVU2HHGCYSC` | Live, 7 decimals |
| DUSD token | Stellar's built-in contract, issued by `demo.py` | made at setup | Demo only |
| Smart account program | OpenZeppelin, v0.8.0 | hash `c514d35e...04b9e1` | Uploaded; each user gets their own copy |
| Passkey and Ed25519 verifiers | OpenZeppelin, commit [`1e513890`](https://github.com/OpenZeppelin/stellar-contracts/commit/1e513890ecf79833c9d6e7ef38a9358001c0b111), which is earlier than v0.8.0 ([record](https://github.com/stellar/smart-account-kit/blob/main/docs/deployments-protocol-27-2026-07-09.md)) | DEV 6.3 | In use |
| Spending-limit policy | OpenZeppelin, v0.8.0 | `CC3CEYQAP6NPNFIYSWL5MVZRCPJZGWX4XO7WDEJOUVGO2FZX5OONYPA5` | Live and in regular use by others |
| Recipient policy (FR-16) | OpenZeppelin, commit `bb10b0a` | `CDG4KCV4A7WEV4RKGJMYCCBCGX7WMQN3H5VOT5UV4IMYJBPYYQE2SKIS` | Deployed by us, unchanged, on 28 December 2026. Works with this account ([DECISIONS.md](../docs/project/DECISIONS.md#the-recipient-limit-fr-16)) |
| Reflector price feed | Reflector | `CCYOZJCOPG34LLQQ7N24YXBM7LL62R7ONMZ3G6WZAAYPB5OYKOMJRN63` | Live; has XLM **and EURC** |
| RedStone adapter | RedStone | `CBIHT4HVRIT5OMVLSXZ44J2ZAXYBDDGOSCN3LTN2DOC6SWHDS5IP6BK3` | Live; has XLM, not EURC |

For FR-16 we deployed OpenZeppelin's published source unchanged. You approved that as a "should". No other contract is deployed except the DUSD token.

### 6.2 Transactions

| Transaction | Call | Signed by | Fee paid by |
|---|---|---|---|
| Hold an asset | `changeTrust` | whoever will hold it | same |
| Grant, Layer 1 | `approve(from, spender, amount, live_until_ledger)` | User's wallet | User |
| Charge, Layer 1 | `transfer_from(spender, from, to, amount)` | Gateway | Gateway, repaid in the charge |
| Cancel, Layer 1 | `approve(from, spender, 0, current ledger)` | User's wallet | User |
| Create account, Layer 2 | deploy from the program hash | Throwaway fee key | Throwaway fee key |
| Fund account, Layer 2 | `transfer(user, account, amount)` | User's wallet | User |
| Grant, Layer 2 | `add_context_rule(context_type, name, valid_until, signers, policies)` | Passkey | Throwaway fee key |
| Charge, Layer 2 | `transfer(account, receiver, amount)` | Gateway, twice: as limited signer and as sender | Gateway, repaid in the charge |
| Cancel, Layer 2 | `remove_context_rule(context_rule_id)` | Passkey | Throwaway fee key |

The throwaway fee key is made in the browser and filled with free test XLM. It pays fees and has no power over the account.

In both layers `to` is a **separate receiving address** whose secret the server does not have. You approved this; section 7 says why.

Reads (`allowance`, `balance`, `get_context_rule`, `get_spending_limit_data`, `lastprice`, `read_price_data_for_feed`) are simulations. They cost nothing and are never sent.

### 6.3 Transactions in a typical session

| Session with 5 questions | Setup | Charges | Cancel | Total |
|---|---|---|---|---|
| Layer 1 | 1 grant | 5 | 1 | **7** |
| Layer 2 | 3 (create, fund, grant) | 5 | 1 | **9** |

A brand-new test wallet also needs a few free setup transactions, which `demo.py` or the page does.

### 6.4 What a charge costs in network fees

These are other people's transactions, read from testnet on 26 December. Our own, measured on 28 December: usually 0.0009 XLM in Layer 1, and in Layer 2 0.007 XLM, or up to 0.09 for a first payment ([DECISIONS.md](../docs/project/DECISIONS.md#the-recipient-limit-fr-16)).

| Kind of charge | Sample | Fee in XLM | In dollars |
|---|---|---|---|
| Layer 1, `transfer_from` on a Stellar token | 2 plain XLM pulls | 0.0009 each | $0.0001 |
| Layer 2, usual | middle of 86 payments under our spending policy | 0.0053 | $0.0006 |
| Layer 2, highest in that sample | first payments, which also pay storage rent | 0.068 | $0.008 |
| Layer 2, highest I came across | one payment from earlier in the week | 0.26 | $0.030 |

Dollar values use Reflector's testnet price, 0.1158 per XLM. **The fee is often larger than the AI cost of a short answer ($0.0002).** The page shows it on its own line.

**Decision (you approved this):** a charge never includes more than 0.1 XLM of fee. We absorb anything above that.

## 7. Security and trust

**Who trusts whom**

| Who | Trusts | For what |
|---|---|---|
| User | Stellar | To enforce the cap and honour a cancellation |
| User | Us | To send prompts to the right model, report token counts honestly, and serve an honest page. **The chain cannot check any of these** |
| User | OpenZeppelin, in Layer 2 | That the account and policy programs are correct. The kit is unaudited |
| Us | The user | For the cost of one answer at a time. With `ANSWERS_PER_PAYMENT` above 1: for that many answers in each asset the wallet has a permission for, which is the operator's risk |
| Us | AI providers | For correct token counts |
| Us | Reflector and RedStone, in Layer 3 | For correct prices |

**What our server key can do with a user's money**

| | Layer 1 | Layer 2 |
|---|---|---|
| Take up to the cap | Yes | Yes, up to the daily budget |
| Take more than the cap | No, Stellar refuses | No, Stellar refuses |
| Send it to any address | **Yes** | Yes without FR-16; **no with it** |
| Move other assets | No | No, the rule names one token |
| Change the rules or the limit | No | No, only the passkey can |
| Act after cancel or expiry | No | No |

**The worst case if our server is taken over**

| | Layer 1 | Layer 2 without FR-16 | Layer 2 with FR-16 |
|---|---|---|---|
| Stolen gateway key | Every user's whole remaining cap, to the thief | Every user's daily budget, **every day** until they cancel or the rule expires | The same amounts can be moved, but only to our receiving address, which the thief cannot open |
| Loss per user at default settings | 0.10 | up to about 0.80 over seven days | none to the thief; we would owe refunds |
| Thief changes our web page | Could ask the wallet to sign something harmful; Varial shows it first | **Could trick a user into a passkey approval that empties the smart account** | Same |
| Provider keys | Stolen; limited by the low spending limit you set with each provider | Same | Same |

Two limits to know:
1. **A daily budget is not automatically safer than a one-off cap.** Its total exposure grows with time. Its advantages are that it renews without a new grant, and that it can also limit the destination.
2. **The recipient limit only helps if the receiving address is not controlled by the same key.** DEV uses one key for everything, so a thief could collect the money and forward it. That is why this design separates them.

**Handling secrets**
- The secrets are the gateway key, two provider keys and, in demo mode, the DUSD issuer key. All are in `.env`, which is never committed.
- `demo.py` creates the receiving account and writes its secret to `data/receiver.json`. Gateway code never opens that file, but it sits on the same computer in the demo. In real use it must be kept elsewhere.
- Requests containing a Stellar secret key are refused and not logged.
- The server listens only on the local computer by default.

## 8. Failure handling

"One answer" means at most about $0.002 at list price, with our 16 KB and 1,024-token limits. With `ANSWERS_PER_PAYMENT` above 1, read "one answer" in the last two columns as up to that many answers in each asset.

| Failure | How we notice | What the user sees | User can lose | We can lose |
|---|---|---|---|---|
| Cap or balance too small | Check before the model | 402 with both numbers | nothing | nothing |
| Stellar unreachable before the answer | Read fails | 503, try again | nothing | nothing |
| Provider error, timeout, or an answer that is not JSON | Provider library | 502, not charged | nothing | up to one answer |
| Provider gives no token counts | Field missing | 502, not charged | nothing | one answer |
| User cancels or spends the money mid-answer | Simulation refused | Answer arrives; next request gets 402 with the amount | nothing | one answer |
| Payment sent, no reply from Stellar | Hash not found yet | Next request may get 429 | nothing | nothing |
| Crash before the record is saved | No record exists | Connection error, no charge | nothing | one answer |
| Crash after saving, before replying | Record is "answered" at restart | Connection error, **and is charged** | one answer | nothing |
| Crash while paying | Record is "submitted" at restart | Nothing unusual | nothing; never charged twice | nothing |
| Network fee above our limit | Simulation | Nothing unusual | nothing | the excess |
| Payment fails on chain after sending | Stellar says failed | Next request retries it | nothing | that fee, plus one answer if never paid |
| Price stale before the answer | Age check | 503; use USDC | nothing | nothing |
| Price stale after the answer | Age check | Charged at the earlier price | a small price movement | the same |
| Gateway account out of XLM | Sending fails | Next request gets 402 or 429 | nothing | one answer per wallet |
| Browser data or passkey lost | The user notices | Cannot reach the smart account | **the account's balance** | nothing |

## 9. Design decisions

You have already made these, and they are not reopened here: Python gateway, signing once for a token, list price plus fee, no streaming, separate payment methods behind one interface, the fallback for stale prices, one source for EURC, serving the page to cancel, and the four small fixes (only the grant and cancel module differs on the page, linking endpoints live in the smart-account module, price code sits beside billing, and known "no permission" errors count as zero).

**New in this document**

| Decision | Options considered | Chosen, and why |
|---|---|---|
| **Decision:** receiving address (you approved this) | One key for everything / separate address | **Separate.** Otherwise the recipient limit protects nothing when the server key leaks |
| **Decision:** highest fee charged (you approved this) | 0.07 XLM / 0.1 XLM / no limit | **0.1 XLM.** It covers all 86 recent payments sampled. No limit would break FR-6's promise |
| **Decision:** where charging runs | Before replying / after replying, in the same process / a queue | **After replying, same process.** Users do not wait for Stellar, and saved records already survive a crash, so a queue adds nothing |
| **Decision:** one payment at a time from the gateway account | One at a time / several sending accounts | **One at a time.** Stellar numbers each account's transactions in order. The cost is roughly one charge per 5 to 10 seconds across all users, which is enough for a demo |
| **Decision:** EURC price | Treat it as one euro / read EURC itself | **Read EURC itself.** Reflector's testnet feed lists it, which removes an assumption, and one feed then serves both assets |
| **Decision:** bringing back archived contract data | Separate repair transaction / Stellar's built-in way | **Built-in.** Since [Protocol 23](https://developers.stellar.org/docs/build/guides/archival/restore-data) it happens inside the payment. The Python library's separate repair is turned off, because it would send a transaction we had not recorded |
| **Decision:** finding the user's rule | The kit's online index / our own copy of the rule id | **Our own copy,** so cancelling does not depend on another company's service |

**Carried over from DEV, still open to overrule**

| Decision | Options considered | Chosen, and why |
|---|---|---|
| **Decision:** payments per answer | One each / combine several | **One each.** Every answer matches one transaction. Combining lowers fees but allows several unpaid answers. **Overruled on 29 December 2026:** combining is built (FR-22, section 3.2), and one each is still the default |
| **Decision:** Layer 2 signing | Python / a small Node helper | **Python,** which keeps one server process. Fallback in section 12 |
| **Decision:** demo money | Circle's USDC / our own DUSD | **DUSD** for the one command, so nobody visits a faucet first |
| **Decision:** Layer 3 | Firm / optional | **Optional,** only after Layer 2 works |

## 10. What changes per layer

| Component | Layer 1 | Layer 2 | Layer 3 |
|---|---|---|---|
| `main` | New | Changed: one more choice of payment method | Changed: picks the oracle rates, builds the list of assets, reads the header `X-Payment-Asset` and `?asset=` |
| `auth` | New | Untouched | Untouched |
| `chat` | New | Untouched | Changed: takes the asset from `main`, and passes the price agreed at acceptance on to the record |
| `providers` | New | Untouched | Untouched |
| `billing` | New | Untouched | Changed: fixes the price at acceptance, adds the 5% margin, saves the price with the answer, and falls back to it if the new one is stale or more than 5% away |
| `rates` | New: fixed rate | Untouched | Changed: adds `OracleRates`. `FixedRates` now refuses EURC and XLM |
| Payment interface | New | Untouched | Untouched |
| `AllowancePayment` | New | Untouched | Changed: keeps back the XLM an account must hold |
| `SmartAccountPayment` | absent | New | Untouched: already takes an asset |
| `store` | New | Changed: two more tables | Untouched |
| Page core (`index.html`, `main.js`, `stellar.js`, `gateway.js`, `style.css`) | New | Untouched | Changed: the selector **Pay in**, the price in the usage table, a trustline for EURC |
| Page permission module | New: allowance | New second version; the first is untouched | Untouched: `approve` goes to the contract of the chosen asset, so each asset has its own cap |
| `demo.py` | New | Changed: Layer 2 checks | Changed: one line of its usage text |

Layer 3 also changed four files that are not in this table: `gateway/settings.py` with `.env.example` (`PRICE_MAX_AGE_SECONDS`), `customer/simulated.py` (a permission and one paid answer in XLM, and the cancel closes both permissions), `tools/testnet.py` (a EURC trustline on the receiving account) and `tools/prove.py` (the proof of the cap names its asset, the dollar).

**The shared payment (FR-22, 29 December)** is not a layer and has no column in the table. It changed `chat` (with `ANSWERS_PER_PAYMENT` above 1: the cover check with what waits, the payment when enough wait, the timer, and the recovery of groups), `billing` (the functions with "group" in their name, beside those for one answer, which are unchanged but for one condition in `_save_result`; `require_cover` takes the units that wait, 0 for one answer), `store` (four functions; no new table and no new column), `main` (passes the two settings on, starts and stops the timer with the server, and `/v1/usage` has `waiting` and sums `unpaid`) and `gateway/settings.py` with `.env.example` (`ANSWERS_PER_PAYMENT`, `PAY_AFTER_SECONDS`). It added `tests/test_shared_payment.py`. `providers`, `rates`, the payment interface and both payment classes are untouched. With `ANSWERS_PER_PAYMENT=1`, the default, `chat` takes the earlier path and the timer is not started.

**Cutting a layer.** Layer 2 only adds files and two unused tables, so setting `PAYMENT_METHOD=allowance` gives back Layer 1. Layer 3 edits a few shared files, so it is built on its own branch and merged only when it passes. With a smart account, or when no feed answers at the start, the gateway takes the fixed-rate path and offers only the dollar.

## 11. Requirements coverage

| Requirement | Component | Flow or section |
|---|---|---|
| FR-1 One OpenAI-style address | `chat` | 3.2, 4.3 |
| FR-2 Two real models and a labelled fake | `providers` | 4.2 |
| FR-3 Sign once for a token | `auth` | 3.1 |
| FR-4 Grant with amount and expiry | page, `AllowancePayment` | 3.1 |
| FR-5 Exact cost from reported tokens | `billing`, `payments` | 3.2 |
| FR-6 Refuse before the model if not covered | `chat` | 3.2 |
| FR-7 Block after an unpaid answer | `chat`, `billing` | 3.3 |
| FR-8 Cancel without us | page, `demo.py --cancel` | 3.4 |
| FR-9 One page with balance, cap and usage | page, `store` | 4.3 |
| FR-10 Fee on its own line | `billing` | 6.4 |
| FR-11 Credit the fee difference | `billing`, `fee_credits` | 5 |
| FR-12 One-command demo | `demo.py`, `customer` | 6.3 |
| FR-13 Throwaway wallet | page | 3.1 |
| FR-14 Passkey account and limited signer | page, `SmartAccountPayment` | 3.1 |
| FR-15 Daily budget enforced by Stellar | spending-limit policy, `--prove-cap` | 6.1 |
| FR-16 Only our address can be paid | recipient policy, separate receiver | 7 |
| FR-17 Remove our access | page | 3.4 |
| FR-18 Same behaviour under both methods | payment interface, `main` | 2, 10 |
| FR-19 Pay in three assets | `rates`, `payments` | 3.5 |
| FR-20 Refuse old prices | `rates` | 3.5 |
| FR-21 Compare a second XLM price | `rates` | 3.5 |
| NFR-1 Never hold user keys | `auth`, page | 5, 7 |
| NFR-2 Caps enforced by Stellar | token contract, policy | 7 |
| NFR-3 No secrets leaked | all | 5, 7 |
| NFR-4 Size limits | `chat` | 3.2 |
| NFR-5 Never charge twice | `billing`, `store` | 3.3 |
| NFR-6 Plain refusals | `chat` | 4.3 |
| NFR-7 Fresh clone works | `demo.py` | 6.3 |
| NFR-8 One offline test command | in-memory payment and fake providers | 4.1 |
| NFR-9 Honest README | written at the end | 7, 12 |
| NFR-10 Testnet only | `main` | 2 |

**Not fully covered**
- **FR-20** is met before the model runs. After an answer is served, the earlier price may be used. You approved this, and the wording needs updating.
- **FR-16** is checked when a smart account is linked. An owner who takes the recipient limit off the rule afterwards is not noticed ([DECISIONS.md](../docs/project/DECISIONS.md#layer-2)).
- **NFR-9** is a writing task. The design supplies the facts for it.

**`--prove-cap` in Layer 2.** A normal send would stop at simulation, before reaching the chain. To get a failed transaction that anyone can open, the check takes the resource settings from an in-budget simulation and submits the over-budget payment with them. Another project got its refusal on chain [this way](https://github.com/JoseCToscano/stellar-x402-policies/blob/main/docs/testnet-results-kit.md).

## 12. Open risks and questions

### Unconfirmed items, now checked

| Item in DEV | Now | Fallback |
|---|---|---|
| USDC and EURC contracts exist | **Confirmed** on testnet | DUSD |
| Price feeds are updating | **Confirmed.** Reflector was about 3 minutes old. RedStone's XLM price was 3.7 hours old, within its normal schedule, and 0.2% away | Ship without Layer 3 |
| Varial's signing format | **Confirmed** in its [source](https://github.com/stellar/freighter/blob/master/extension/src/background/messageListener/handlers/signBlob.ts); it matches the Python library | Throwaway wallet |
| Cost of a Layer 1 pull | **Measured** on testnet, 28 December 2026: usually 9,333 to 9,335 stroops | The 0.1 XLM limit covers surprises |
| Python can sign for a smart account | **Confirmed** in both sides' source code, and on testnet since 28 December 2026 | Not needed |
| OpenAI's answer limit works on Luna with reasoning off | **Not confirmed.** The API reference shows both settings in examples. An older model once [ignored "reasoning off"](https://community.openai.com/t/gpt-5-4-ignores-reasoning-effort-none-when-max-completion-tokens-is-used/1378362) when both were set; OpenAI says it is fixed. The adapter has never run against the real service | Another OpenAI model |
| Recipient policy works with the deployed account | **Confirmed** on testnet, 28 December 2026 | Not needed |
| Circle's faucet gives EURC on Stellar | **Not confirmed.** The page lists both, but not which pairs | Pay in XLM; list EURC as untested |
| Exact Python packages install together | **Confirmed.** `demo.py` installs them in every fresh clone | Not needed |

### Risks
1. **Time.** Settled for Layers 1 and 2: both are built, with FR-11 (fee credit), FR-13 (throwaway wallet) and FR-16 (recipient limit).
2. **Fees above the AI cost.** True in both layers for very short answers, and more so in Layer 2. We say so openly. Combining payments is built since 29 December 2026 and switched off by default (FR-22, section 3.2, [DECISIONS.md](../docs/project/DECISIONS.md#one-payment-for-several-answers)).
3. **First Layer 2 payment.** It is charged up to 0.0118 dollars in fees, more than a tenth of a 0.10 daily budget. What Stellar does not take comes back as credit. Later payments are far cheaper.
4. **Provider terms.** Unchanged from REQUIREMENTS section 8.

### Questions for you
None open. You answered every decision card on 26 December. Anything marked "Decision:" can still be overruled.
