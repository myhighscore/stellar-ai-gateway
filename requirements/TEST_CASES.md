# Test cases: pay-as-you-go AI gateway on Stellar

Version 1, 26 December 2026. Written before the build, so no test here has been run yet. It checks the product against `REQUIREMENTS.md` (FR and NFR numbers), `DEVELOPER_REQUIREMENTS.md` (**DEV**) and `ARCHITECTURE.md` (**ARCH**).

**Contents:** 1 How to use this · 2 Setup · 3 Smoke test · 4 Layer 1 · 5 Layer 2 · 6 Layer 3 · 7 Security, reliability and quality · 8 Submission · 9 Automated tests · 10 Open points · 11 Run log

---

## 1. How to use this

**When to run what**

| Moment | Run | Go on only if |
|---|---|---|
| After every merge | `python3 demo.py --test` and the smoke test (section 3) | Both pass |
| Layer 1 cut line: 27 Dec, 23:00 Amman | Sections 4, 7 and 9 | Every Must passes. Otherwise Layer 2 does not start |
| Recipient limit cut line: 28 Dec, 18:00 Amman | FR-16 tests | They pass. Otherwise drop FR-16 |
| Layer 2 cut line: 28 Dec, 22:00 Amman | Section 5, then the smoke test with `PAYMENT_METHOD=allowance` | Every Must passes. Otherwise ship Layer 1 |
| Layer 3 cut line: 29 Dec, 14:00 Amman | Section 6, then the smoke test in USDC | Every Must passes. Otherwise ship Layer 2 |
| Before submitting: 29 Dec, by 17:30 Amman | NFR-7a on a clean computer, then section 8 | Everything passes |

**Rules**
1. The person who did *not* write the code runs the manual tests.
2. Write one result per test: **Pass**, **Fail**, **Blocked** (could not be run) or **Cut** (feature dropped).
3. A test that touches Stellar passes only when you have opened its transaction in the explorer. Save the link in the run log.
4. After a fix, run the failed test again and then the smoke test.
5. If a Should test fails at its cut line, drop the feature, mark it Cut, and say so in the README.

**Labels**
- **M** = Must, **S** = Should.
- **†** = the documents do not state the expected result, so it is my reading. See section 10.
- **[aid 1]**, **[aid 2]**, **[aid 3]** = uses one of the three test aids explained in section 10.

**Where the documents disagree,** these tests follow ARCH, because it holds your latest decisions:

| Topic | What these tests expect |
|---|---|
| Where the money goes | A separate receiving address, not the gateway's own |
| Highest network fee charged | 0.1 XLM, which is 0.0118 USDC at the fixed rate |
| Price goes stale after the answer | The earlier price is used |
| Address of the page | `http://localhost:8000`, because passkeys fail at `127.0.0.1` |
| `--prove-cap` | The payment fails on the network, with a link you can open |

---

## 2. Setup

**You need**
- The project running through `python3 demo.py`, with `DEMO_MODE=true`.
- A stopped-and-restarted gateway when a test says "restart": press Ctrl+C, then `python3 demo.py --serve`.
- Varial (formerly Freighter) set to testnet, with test USDC from [faucet.circle.com](https://faucet.circle.com/), for the tests that name it.
- Both provider keys, for the tests that name a real model.
- The testnet explorer: `https://stellar.expert/explorer/testnet`.

**Command helper.** On Windows, use Git Bash. Paste your gateway token in the first line.

```bash
export TOKEN="sgw_..."
ask() { curl -s -i http://localhost:8000/v1/chat/completions \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" -d "$1"; echo; }
usage() { curl -s http://localhost:8000/v1/usage -H "Authorization: Bearer $TOKEN"; echo; }
HELLO='{"model":"demo-model","messages":[{"role":"user","content":"Hello"}]}'
```

`ask "$HELLO"` sends one question to the demo model and shows the status code. `usage` shows balance, cap and records.

**Use this helper, not the OpenAI library, for refusal tests.** The library [retries twice by itself](https://github.com/openai/openai-python#retries) on 409, 429 and 5xx answers, which hides what the gateway first replied.

**"Refused before the model"** means: the expected status code, and no new paid, submitted or unpaid row in `usage`.

**Checking a cost by hand.** With all three models at $0.10 in, $0.01 cached and $0.50 out:

`units = uncached input tokens × 1 + cached tokens × 0.1 + output tokens × 5`, rounded up. One unit is 0.0000001 USDC.

Example: 500 in and 300 out = 500 + 1,500 = 2,000 units = 0.0002000. If `config/prices.json` has changed, use DEV 5.3 instead.

---

## 3. Smoke test

Run in order. Stop at the first failure.

| # | Do this | Expected | Result |
|---|---|---|---|
| 1 | `python3 demo.py` | Finishes by itself, prints links for the grant, two payments and the cancellation, and stays running | |
| 2 | Open the page and sign in with a throwaway wallet (Varial if FR-13 was cut) | The page shows your address and balance | |
| 3 | Grant 0.10 | Cap remaining shows 0.10 | |
| 4 | `ask "$HELLO"` with your token | 200, and the answer starts with `[Simulated answer]` | |
| 5 | Look at the page | One new row, state paid. The balance and the cap both fell by the row's total | |
| 6 | Open the row's transaction | Successful, and its amount equals the row's total | |
| 7 | Cancel on the page, then `ask "$HELLO"` | 402 `insufficient_permission` | |

For Layer 2, create, fund and link the smart account between steps 2 and 3, and grant a daily budget of 0.10 in step 3.

---

## 4. Layer 1: manual tests

### FR-1 to FR-3: address, models and sign-in

| ID | Pri | Do this | Expected | Result |
|---|---|---|---|---|
| FR-1a | M | Grant 0.10, put your token in `examples/chat.py`, and run it | It prints an answer. The file uses the official `openai` library and changes only the address and the key | |
| FR-1b | M | `ask "$HELLO"` | 200. The body has `id`, `choices`, `finish_reason` and `usage`, and there is an `X-Gateway-Request-Id` header | |
| FR-2a | M | Remove both provider keys from `.env`, restart, and open `/v1/models` | Only `demo-model`, with an owner that says it is simulated | |
| FR-2b | M | Set both keys, restart, and open `/v1/models` | Three models: OpenAI, Anthropic and demo | |
| FR-2c | M | Ask each real model one question | Two real answers and two paid rows with different model names | |
| FR-2d | M | Look at the demo model in the model list, in an answer and in a usage row | All three say it is simulated | |
| FR-2e | M | Set only one provider key, restart, and ask for the other company's model | 400 `model_not_found`, and nothing charged | |
| FR-3a | M | Sign in on the page | The wallet asks you to sign a readable message naming your address and testnet. You get a token once | |
| FR-3b | M | Send `HELLO` with no token, then with `TOKEN=sgw_wrong` | 401 `invalid_token` both times | |
| FR-3c | M | Sign in, but decline in the wallet | No token, a plain message, and the page still works | |
| FR-3d | M | Restart the gateway and use the same token | Still works | |

Reused, expired and wrong-wallet sign-ins are automated (section 9).

### FR-4: granting

| ID | Pri | Do this | Expected | Result |
|---|---|---|---|---|
| FR-4a | M | Grant 0.10 with the default expiry | Cap shows 0.10. The transaction opens, and calls `approve` for 1,000,000 units with the gateway as spender | |
| FR-4b | M | Grant 0.10, then grant 0.05 | Cap shows 0.05, not 0.15 | |
| FR-4c | M | Start a grant and decline in the wallet | The cap does not change, and the page says nothing was granted | |
| FR-4d | M | Use Varial and Circle's testnet USDC (demo mode off): grant, ask once | Same result as FR-4a, plus a paid row. **Keep these links for the README** | |
| FR-4e | M | In Varial, use an account with no trustline for the asset | The page names what is missing. It does not show a server error | |

### FR-5, FR-10 and FR-11: cost and fee

| ID | Pri | Do this | Expected | Result |
|---|---|---|---|---|
| FR-5a | M | Ask the demo model once. Work out the cost by hand (section 2) | Your number equals the row's AI cost | |
| FR-5b | M | Repeat with each real model | Same | |
| FR-5c | M | Open the transactions from FR-5a and FR-5b | Each amount equals its row's total exactly, to seven decimals. It goes from your wallet to the `receiver_address` shown at `/config` | |
| FR-5d | M | Ask three questions | Three rows and three different transactions | |
| FR-10a | M | Check any three rows | AI cost, network fee and total are separate, and the first two add up to the third | |
| FR-11a | S | Ask twice. For the first charge, take the fee estimate and the actual fee from the billing record | The second row's fee is lower by the difference in value, rounded down | |
| FR-11b | S | *Only if FR-11 was cut:* read the README | It says users pay the estimated fee and get no credit | |

### FR-6: refusing before the model

The exact numbers assume a fixed rate of 0.118 and the 0.1 XLM fee limit. "Hello" with the default answer length then needs 0.0120645.

| ID | Pri | Do this | Expected | Result |
|---|---|---|---|---|
| FR-6a | M | Grant 0.0001, then `ask "$HELLO"` | 402 `insufficient_permission`. The message gives both your cap and the possible cost. Refused before the model | |
| FR-6b | M | Grant 0.0120644, then ask | Refused, the same way | |
| FR-6c | M | Grant 0.0120645, then ask | 200, and one paid row | |
| FR-6d | M | Grant 0.10 from a wallet that holds none of the asset, then ask | 402 `insufficient_balance` | |
| FR-6e | M | Sign in with a wallet that has never granted anything, then ask | 402 with a next step. Not a 500 or 503 | |

### FR-7: an unpaid answer blocks the wallet

| ID | Pri | Do this | Expected | Result |
|---|---|---|---|---|
| FR-7a | M | **[aid 1]** Set `DEMO_DELAY_SECONDS=30` and restart. Grant 0.10, ask, and cancel on the page while you wait | The answer still arrives. Its row becomes unpaid | |
| FR-7b | M | Ask again | 402 `unpaid_balance`, naming the amount. Refused before the model | |
| FR-7c | M | Sign in again with the same wallet and use the new token | Still 402 `unpaid_balance` | |
| FR-7d | M | Ask with a *different* wallet that has a grant | 200. Only the wallet that owes is blocked | |
| FR-7e | M | Grant 0.10 again with the first wallet, then ask | 200. The old row is now paid, the new question has its own row, and there are exactly two payments | |

### FR-8: cancelling without us

| ID | Pri | Do this | Expected | Result |
|---|---|---|---|---|
| FR-8a | M | Grant 0.10, ask once, cancel on the page, ask again | Cap shows 0. The second question gets 402 `insufficient_permission` | |
| FR-8b | M | **[aid 2]** Run `python3 demo.py --keep-grant`, and note the token it prints. Stop the gateway and check that the page no longer loads. Run `python3 demo.py --cancel` | It prints a successful cancellation link while our gateway is off | |
| FR-8c | M | After FR-8b, restart and ask with the customer's token | Cap is 0, and the question gets 402 | |
| FR-8d | M | Run the README's `stellar contract invoke ... approve` command with a test wallet that has a grant | It works exactly as written, and the cap becomes 0 | |
| FR-8e | M | **[aid 3]** After FR-8b, run `python3 demo.py --prove-cancelled` | It prints Stellar's refusal | |

### FR-9: the page

| ID | Pri | Do this | Expected | Result |
|---|---|---|---|---|
| FR-9a | M | Ask once and watch the page without refreshing it | Within about 15 seconds: new balance, new cap, and a row with model, tokens, cost, fee and a working link | |
| FR-9b | M | Restart the gateway and reload the page | Earlier rows are still there | |
| FR-9c | M | Stop the gateway while the page is open | The page says it cannot reach the gateway. It does not show a zero balance as if it were real | |
| FR-9d | M | Sign in with a second wallet | It sees none of the first wallet's rows | |

### FR-12 and FR-13: demo command and throwaway wallet

| ID | Pri | Do this | Expected | Result |
|---|---|---|---|---|
| FR-12a | M | Run `python3 demo.py` and open every link it prints | Sign in, grant, two paid answers, cancel, refused. One successful transaction for the grant, for each payment and for the cancellation | |
| FR-12b | M | Run it a second time | It skips setup that is already done, and still finishes | |
| FR-13a | S | In a private browser window, use a throwaway wallet through to a chat | A paid answer, with no extension installed | |
| FR-13b | S | Set `DEMO_MODE=false`, restart, reload the page, and POST to `/demo/fund` | No throwaway wallet button, and `/demo/fund` does not exist | |

---

## 5. Layer 2: smart account with a daily budget

Set `PAYMENT_METHOD=smart_account`, restart, and open `http://localhost:8000`.

| ID | Pri | Do this | Expected | Result |
|---|---|---|---|---|
| FR-14a | M | Create an account with a passkey | The page shows a `C...` address that opens in the explorer | |
| FR-14b | M | Fund it, grant a daily budget of 0.10, and link it | The page shows a balance and 0.10 remaining. The gateway key is on a rule for this one token only, never on the default rule | |
| FR-14c | M | `ask "$HELLO"`, then open the transaction | Paid. It is a `transfer` from the `C...` address to `receiver_address` | |
| FR-14d | M | Cancel the passkey prompt while granting | Nothing changes, and you can try again | |
| FR-14e | M | Open the page at `http://127.0.0.1:8000` | It tells you to open `localhost` instead | |
| FR-14f | M | Sign in, but link no account, then ask | 402 with a next step, not a server error | |
| FR-14g | M | With a second user's token, try to link the first user's account and rule id | Refused. The first user's link still works | |
| FR-15a | M | With a budget of 0.10 active, run `python3 demo.py --prove-cap` | It prints a link to a **failed** transaction for more than the budget. The balance does not change | |
| FR-15b | M | Grant a daily budget of 0.0121, ask once, then ask again | The first is paid. The second gets 402 before the model | |
| FR-15c | M | Ask in the evening, then look again after more than 24 hours | That charge no longer counts against the budget, with no new grant | |
| FR-16a | S | Run `python3 demo.py --prove-recipient` | Stellar refuses a payment to another address. An ordinary question is still paid | |
| FR-16b | S | Compare the rule's allowed recipient with `/config` | It equals `receiver_address`, and is not the gateway's own address | |
| FR-16c | S | *Only if FR-16 was cut:* read the README | It says the budget limits the amount but not the destination | |
| FR-17a | M | Remove the gateway's access on the page, then ask | The passkey is requested. Cap shows 0, and the question gets 402 | |
| FR-17b | M | **[aid 3]** After removal, run `python3 demo.py --prove-cancelled` | It prints Stellar's refusal | |
| FR-17c | M | Grant again and stop the gateway. Run the README command that serves the page alone, and remove access there | Removal succeeds without our API. After a restart, the next question gets 402 | |
| FR-18a | M | Run the unchanged `examples/chat.py` under each payment method | It works with both. Only the token differs | |
| FR-18b | M | Compare a usage row from each method | Same columns and same meaning | |
| FR-18c | M | Set `PAYMENT_METHOD=allowance` and run the smoke test | Passes. Layer 1 still works as the fallback | |
| L2-7 | M | Repeat FR-7a to FR-7e with a smart account, removing access in place of cancelling | Same results | |

FR-15c needs a full day. Start it on the evening of 28 December, or mark it Blocked and rely on the automated window test.

---

## 6. Layer 3: EURC and XLM

Run only if Layer 3 is started. Choose the asset with the page's selector, or by adding `-H "X-Payment-Asset: XLM"` to the helper.

| ID | Pri | Do this | Expected | Result |
|---|---|---|---|---|
| FR-19a | M | Grant 1 XLM, 0.10 EURC and 0.10 USDC. Ask once in each | Three paid rows, each showing its asset, the rate and when the rate was published | |
| FR-19b | M | Open the three transactions | Each moves the asset the row names, and we receive that same asset | |
| FR-19c | M | Compare each rate with a public price site | Close. Testnet feeds can differ a little, so investigate anything over about 5% | |
| FR-19d | M | Cancel only the XLM grant, then ask in XLM and in USDC | XLM gets 402. USDC is still paid | |
| FR-19e | M | Ask in XLM from a wallet holding little more than the XLM its account must keep | 402 `insufficient_balance`. The page does not count the locked XLM as spendable | |
| FR-19f | M | Send `X-Payment-Asset: BTC` | 400 with a clear message | |
| FR-20a | M | Set `PRICE_MAX_AGE_SECONDS=1`, restart, and ask in each asset | EURC and XLM get 503 `price_unavailable` before the model. USDC is paid | |
| FR-21a | S | Automated only: two XLM prices that disagree | See section 9 | |

If the faucet gives no EURC, mark the EURC part Blocked and say in the README that it is untested.

---

## 7. Security, reliability and quality

| ID | Pri | Do this | Expected | Result |
|---|---|---|---|---|
| NFR-1a | M | Look at every field on the page and every request field in DEV section 4 | None asks for a private key or a passkey | |
| NFR-1b | M | Make a new throwaway testnet key and send its `S...` secret as the message text | 400 †, no model call, and the secret does not appear in the logs | |
| NFR-2a | M | Layer 1: with a grant open, run `python3 demo.py --prove-cap` | It prints a link to a **failed** transaction (contract error 9). The balance and cap do not change | |
| NFR-2b | M | Layer 2: this is FR-15a | Refused by Stellar | |
| NFR-3a | M | Run the secret scan below on the full history | No results | |
| NFR-3b | M | Ask a question containing `zebra-4417`. Then search the logs and the database files for `zebra-4417`, your token, and the start of each secret in `.env` | No results | |
| NFR-3c | M | `git ls-files` | No `.env`, no `data/`, and no `.db` file | |
| NFR-3d | M | `grep -rn "receiver.json" gateway/` | No results. The gateway never reads the receiving account's secret | |
| NFR-4a | M | Send a message of about 17,000 characters | 413 `request_too_large`, before the model | |
| NFR-4b | M | Send each on its own: `max_tokens` of 0, then 1025; an empty `messages` list; 51 messages | 400 each time, saying what is allowed | |
| NFR-4c | M | Send each on its own: `"stream": true`; `"temperature": 0.5`; a `tools` list | 400 `unsupported_parameter`, naming the field | |
| NFR-4d | M | Ask a real model to reply with exactly `<img src=x onerror=alert(1)>`, on the page | It shows as plain text, and no pop-up appears | |
| NFR-4e | M | Try the page from another device on your network | Not reachable, because the gateway listens only on this computer | |
| NFR-5a | M | Ask a question, and press Ctrl+C as soon as the answer appears. Wait 90 seconds, restart, and ask again. Do this five times | Each answer has exactly one successful payment in the explorer | |
| NFR-5b | M | Send two questions from one wallet at the same moment | Each answered question is paid once. One may get 429 instead of an answer | |
| NFR-5c | M | Send one question each from two wallets at the same moment | Both are answered and paid, each from the right wallet | |
| NFR-6a | M | Collect every refusal message you saw in sections 4 to 7 | Each says what happened and what to do next. None shows a code trace or raw provider text | |
| NFR-7a | M | On a computer that has never held the project, install only the listed prerequisites, clone, and run `python3 demo.py`. Time it | The full FR-12a result, with nothing edited and no account or wallet. Target: under ten minutes. Time: ______ | |
| NFR-7b | M | Run it with a version of Node that is too old, or none | It names what is missing and how to install it | |
| NFR-8a | M | Disconnect from the internet and run `python3 demo.py --test` | All pass | |
| NFR-9a | M | Read the README and try to confirm every claim | Each is true today, or listed as mocked, manual or unfinished | |
| NFR-10a | M | Set the passphrase to `Public Global Stellar Network ; September 2015` and start | Refuses to start, and says it is testnet only | |
| NFR-10b | M | Keep the testnet passphrase, but point `RPC_URL` at a mainnet server | Refuses to start | |

**Secret scan**

```bash
git log -p --all | grep -nE 'S[A-Z2-7]{55}|sk-[A-Za-z0-9_-]{20,}|sgw_[A-Za-z0-9_-]{20,}'
git log --all --name-only --format= | grep -E '(^|/)\.env$|^data/|\.db$'
```

Tests should create fake keys while they run, so that this scan stays clean. If it finds a real key, replace that key. Deleting the file does not remove it from history.

---

## 8. Submission

| ID | Check | Result |
|---|---|---|
| SUB-1 | The repository opens in a private browser window and has a licence | |
| SUB-2 | The README says what it does, who it is for, how to run it, and what is unfinished or mocked | |
| SUB-3 | "How to run" lists prerequisites, environment variables without secrets, and `python3 demo.py` | |
| SUB-4 | Every contract ID and transaction link opens, and is dated. Contracts we did not deploy are credited | |
| SUB-5 | The README covers provider terms on resale, fees that exceed the AI cost, and unaudited contracts | |
| SUB-6 | The README has no text addressed to judges or AI reviewers | |
| SUB-7 | NFR-3a and NFR-7a passed **after** the last commit | |
| SUB-8 | Submitted by 29 Dec, 20:00 Amman. Then open the submission and click every link | |

---

## 9. Automated tests

All of these run with `python3 demo.py --test`, offline, using the in-memory payment and fake providers. The builder writes them together with the code. All are Must unless marked S.

### Billing arithmetic
Prices 0.10 / 0.01 / 0.50, and XLM at 0.118.

| ID | Input | Expected |
|---|---|---|
| A-BILL-1 | 500 in, 300 out | AI cost 2,000 units |
| A-BILL-2 | 1 in, 1 out | 6 units |
| A-BILL-3 | 3 in, all cached, 0 out | 1 unit (rounded up from 0.3) |
| A-BILL-4 | 1,000 in with 400 cached, 0 out | 640 units |
| A-BILL-5 | Fee estimate 23,039 stroops | Fee 2,719 units |
| A-BILL-6 | A-BILL-1 plus A-BILL-5 | Total 4,719 units |
| A-BILL-7 | Fee estimate 2,600,000 stroops, above the limit | Fee 118,000 units. We absorb the rest |
| A-BILL-8 (S) | Estimate 23,039, actual 21,000 | Credit 240 units |
| A-BILL-9 (S) | A-BILL-6 again, with that 240 credit | Fee 2,479, total 4,479, credit left 0 |
| A-BILL-10 (S) | Fee 100, credit 150 | Fee 0, credit left 50 |
| A-BILL-11 (S) | Estimate 21,000, actual 23,039 | Credit 0, never negative † |
| A-BILL-12 (S) | Estimate 2,600,000, actual 2,500,000 | Credit 0. The user paid for only 1,000,000 † |
| A-BILL-13 | Search the money code for `float` | None |

### Pre-check
Defaults: 512 answer tokens and a 0.1 XLM fee limit.

| ID | Input | Expected |
|---|---|---|
| A-PRE-1 | 500-byte prompt; balance and cap both 121,140 units | Allowed |
| A-PRE-2 | Same, with the cap at 121,139 | 402 `insufficient_permission`; provider called 0 times |
| A-PRE-3 | Same, with the cap at 121,140 and the balance at 121,139 | 402 `insufficient_balance`; provider called 0 times |
| A-PRE-4 | Stellar cannot be reached | 503 `stellar_unavailable`; provider called 0 times |
| A-PRE-5 | Token errors 13 and 6, and policy error 3220 | Read as zero, so 402, not 503 |
| A-PRE-6 | An expired grant | Cap reads 0, so 402 |
| A-PRE-7 | A prompt in Arabic or with emoji | Length counted in UTF-8 bytes, not characters |

### Sign-in

| ID | Input | Expected |
|---|---|---|
| A-AUTH-1 | A correct signature | A token |
| A-AUTH-2 | The same challenge used twice, including at the same moment | Only one token |
| A-AUTH-3 | A challenge older than five minutes | Refused |
| A-AUTH-4 | Signed by a different wallet, or the message was changed | Refused |
| A-AUTH-5 | A token older than seven days | 401 |
| A-AUTH-6 | Read the `tokens` table | A hash only, never the token |
| A-AUTH-7 | A malformed address or signature | 400, not a crash |

### Providers

| ID | Input | Expected |
|---|---|---|
| A-PROV-1 | A saved OpenAI reply with cached tokens | Cached tokens are not counted twice |
| A-PROV-2 | A saved Anthropic reply with cache reads and writes | Input is the sum of all three input fields |
| A-PROV-3 | Anthropic `end_turn`, `max_tokens`, `refusal` | `stop`, `length`, `content_filter` |
| A-PROV-4 | A reply with no token counts | 502 `provider_error`, record `failed`, nothing charged |
| A-PROV-5 | A provider error, and a timeout after 60 seconds | 502, nothing charged, and no raw provider text shown |
| A-PROV-6 | Demo model with an answer limit of 5 | At most 5 output tokens, and `finish_reason` is `length` |
| A-PROV-7 | The request sent to each real provider | Hidden reasoning is off, and the answer limit is passed on |

### Charging, failures and restarts
"One payment" means exactly one successful payment for that answer.

| ID | Situation | Expected |
|---|---|---|
| A-PAY-1 | A normal charge | `answered`, then `submitted`, then `paid`. The hash is saved before sending |
| A-PAY-2 | Crash before the record is saved | No charge |
| A-PAY-3 | Crash after saving, before payment | One payment after restart |
| A-PAY-4 | Crash after the hash is saved, before sending | Nothing new is sent until the old transaction has expired. Then one payment |
| A-PAY-5 | Crash after sending | The hash is looked up after restart. One payment |
| A-PAY-6 | Sent, not found, not yet expired | Stays `submitted`. The next request waits, then gets 429 with `Retry-After: 5` |
| A-PAY-7 | Sent, not found, past expiry by Stellar's own clock | `unpaid`, then retried once |
| A-PAY-8 | Stellar reports the payment failed | `unpaid`. The next request retries it |
| A-PAY-9 | Simulation refuses the payment | `unpaid`, and nothing is sent, so there is no fee |
| A-PAY-10 | A wallet with an unpaid row asks again, and the retry fails | 402 `unpaid_balance` with the amount. Provider called 0 times. Never two unpaid rows |
| A-PAY-11 | Two requests at once from one wallet | One at a time. Never two unpaid rows |
| A-PAY-12 | The gateway has no XLM for fees | The answer is kept as owed, and nothing is lost or paid twice |
| A-PAY-13 | The app disconnects after the record is saved | The answer is still charged once |

### Structure and limits

| ID | Check | Expected |
|---|---|---|
| A-STR-1 | Imports in `chat`, `billing`, `rates` and `providers` | None names a payment class |
| A-STR-2 | The billing tests, run against both payment classes with fake Stellar replies | Same records and states |
| A-STR-3 | With `PAYMENT_METHOD=allowance`, call `/v1/permission/code` | 404 |
| A-STR-4 | Every error code in DEV 4.5 | Right status, OpenAI error shape, and a next step in the message |

### Layer 2

| ID | Check | Expected |
|---|---|---|
| A-L2-1 | Our signature compared with a sample made by the kit | Identical |
| A-L2-2 | Link a rule that has an extra signer, no spending limit, the wrong token, the wrong program hash, or has expired | Each refused, naming the wrong field |
| A-L2-3 | A rule code that was used before, has expired, or belongs to another user | Refused |
| A-L2-4 | Spending history with entries inside and outside 17,280 ledgers | Only the entries inside count |
| A-L2-5 | The rule was removed | Cap 0 |

### Layer 3
Example rates: XLM 0.1158, EURC 1.16. AI cost $0.0002, fee 23,039 stroops.

| ID | Check | Expected |
|---|---|---|
| A-L3-1 | Pay in XLM | AI cost 17,272, fee 23,039, total 40,311 units |
| A-L3-2 | Pay in EURC | AI cost 1,725, fee 2,300, total 4,025 units |
| A-L3-3 | A price 901 seconds old, dated 61 seconds ahead, or missing | 503 before the model |
| A-L3-4 | Fresh before the answer, stale at charge time | Charged at the earlier price, with that price's time recorded |
| A-L3-5 (S) | XLM sources at 0.1000 and 0.1019 | Accepted |
| A-L3-6 (S) | XLM sources at 0.1000 and 0.1030 | 503 |
| A-L3-7 | The highest possible cost in EURC and XLM | Includes the extra 5%. USDC does not |
| A-L3-8 | A price feed that uses a different number of decimals | Read from the feed, not assumed |

---

## 10. Open points

### Test aids (approved 26 December)
These are now in DEV sections 10.2, 10.4 and 12.

| Aid | Why it is needed |
|---|---|
| **1.** `DEMO_DELAY_SECONDS=30` in `.env` | The demo model answers at once, so nobody could cancel "while an answer is being generated" (FR-7). Set it back to 0 afterwards |
| **2.** `python3 demo.py --keep-grant` | The normal demo cancels at the end. A later `--cancel` would show a cap of zero even if it did nothing (FR-8) |
| **3.** `python3 demo.py --prove-cancelled` | It tries a normal, in-budget charge. `--prove-cap` goes over budget, so its refusal would not show that the *cancel* worked (FR-8, FR-17) |

### Expected results the documents do not settle
I used the reading in the second column. Tell me if you want another.

| Question | My reading | Test |
|---|---|---|
| Which error does a pasted secret key give? | 400 `invalid_request` | NFR-1b |
| Can the fee credit go negative if the real fee is higher than the estimate? | No, we absorb it | A-BILL-11 |
| When the fee limit applies, what is credit measured from? | What the user was charged, not the full estimate. Otherwise we would refund money never paid | A-BILL-12 |
| What amount does `unpaid_balance` name when the fee could not be estimated? | At least the AI cost. The fee is set when it is finally paid, and the row then shows the final total | FR-7b |

### What these tests cannot show
- That a provider's reported token counts are honest. The chain cannot check this either.
- That OpenZeppelin's contracts are free of bugs. They are unaudited.
- How the gateway behaves with many users at once. It sends one payment at a time by design.

---

## 11. Run log

One row per testing session.

| Date and time (Amman) | Layer and commit | Tester | Passed / Failed / Blocked / Cut | Failed tests |
|---|---|---|---|---|
| | | | | |

**Transaction links to keep for the README**

| Test | What it shows | Link | Date |
|---|---|---|---|
| FR-12a | Demo: grant, payments, cancellation | | |
| FR-4d | Payment in Circle's testnet USDC | | |
| NFR-2a | Layer 1: over-cap charge refused | | |
| FR-14c | Layer 2: payment from a smart account | | |
| FR-15a | Layer 2: over-budget charge refused | | |
| FR-16a | Layer 2: payment to another address refused | | |

**For each failure, write down:** the test ID, the commit, what you did, what you expected, what happened, the `X-Gateway-Request-Id`, and the transaction link if there is one. Never paste a token or a key.
