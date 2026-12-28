# Test cases: pay-as-you-go AI gateway on Stellar

Version 1, 26 December 2026, written before the build. The results are from 28 December 2026, see section 11. It checks the product against `REQUIREMENTS.md` (FR and NFR numbers), `DEVELOPER_REQUIREMENTS.md` (**DEV**) and `ARCHITECTURE.md` (**ARCH**).

**Contents:** 1 How to use this · 2 Setup · 3 Smoke test · 4 Layer 1 · 5 Layer 2 · 6 Layer 3 · 7 Security, reliability and quality · 8 Submission · 9 Automated tests · 10 Open points · 11 Run log · 12 Checks that are not in the plan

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
- **Simulated passkey** = Chrome's virtual authenticator approved in place of a real device.
- **Software key** = the scripted customer signed with an ordinary key in place of a passkey.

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
| 1 | `python3 demo.py` | Finishes by itself, prints links for the grant, two payments and the cancellation, and stays running | Pass in both layers. Layer 2: software key |
| 2 | Open the page and sign in with a throwaway wallet (Varial if FR-13 was cut) | The page shows your address and balance | Pass in both layers. Layer 2: simulated passkey |
| 3 | Grant 0.10 | Cap remaining shows 0.10 | Pass in both layers. Layer 2: simulated passkey |
| 4 | `ask "$HELLO"` with your token | 200, and the answer starts with `[Simulated answer]` | Pass in both layers |
| 5 | Look at the page | One new row, state paid. The balance and the cap both fell by the row's total | Pass in both layers |
| 6 | Open the row's transaction | Successful, and its amount equals the row's total | Pass in both layers |
| 7 | Cancel on the page, then `ask "$HELLO"` | 402 `insufficient_permission` | Pass in both layers. Layer 2: simulated passkey |

For Layer 2, create, fund and link the smart account between steps 2 and 3, and grant a daily budget of 0.10 in step 3.

---

## 4. Layer 1: manual tests

### FR-1 to FR-3: address, models and sign-in

| ID | Pri | Do this | Expected | Result |
|---|---|---|---|---|
| FR-1a | M | Grant 0.10, put your token in `examples/chat.py`, and run it | It prints an answer. The file uses the official `openai` library and changes only the address and the key | Pass |
| FR-1b | M | `ask "$HELLO"` | 200. The body has `id`, `choices`, `finish_reason` and `usage`, and there is an `X-Gateway-Request-Id` header | Pass |
| FR-2a | M | Remove both provider keys from `.env`, restart, and open `/v1/models` | Only `demo-model`, with an owner that says it is simulated | Pass |
| FR-2b | M | Set both keys, restart, and open `/v1/models` | Three models: OpenAI, Anthropic and demo | Blocked: no provider keys. With two made-up keys, all three models were listed |
| FR-2c | M | Ask each real model one question | Two real answers and two paid rows with different model names | Blocked: no provider keys. With a local stand-in for both companies: two answers, two paid rows |
| FR-2d | M | Look at the demo model in the model list, in an answer and in a usage row | All three say it is simulated | Pass |
| FR-2e | M | Set only one provider key, restart, and ask for the other company's model | 400 `model_not_found`, and nothing charged | Pass |
| FR-3a | M | Sign in on the page | The wallet asks you to sign a readable message naming your address and testnet. You get a token once | Pass, with a stand-in for the Varial extension |
| FR-3b | M | Send `HELLO` with no token, then with `TOKEN=sgw_wrong` | 401 `invalid_token` both times | Pass |
| FR-3c | M | Sign in, but decline in the wallet | No token, a plain message, and the page still works | Pass, with a stand-in for the Varial extension |
| FR-3d | M | Restart the gateway and use the same token | Still works | Pass |

Reused, expired and wrong-wallet sign-ins are automated (section 9).

### FR-4: granting

| ID | Pri | Do this | Expected | Result |
|---|---|---|---|---|
| FR-4a | M | Grant 0.10 with the default expiry | Cap shows 0.10. The transaction opens, and calls `approve` for 1,000,000 units with the gateway as spender | Pass |
| FR-4b | M | Grant 0.10, then grant 0.05 | Cap shows 0.05, not 0.15 | Pass |
| FR-4c | M | Start a grant and decline in the wallet | The cap does not change, and the page says nothing was granted | Pass, with a stand-in for the Varial extension |
| FR-4d | M | Use Varial and Circle's testnet USDC (demo mode off): grant, ask once | Same result as FR-4a, plus a paid row. **Keep these links for the README** | Blocked: needs the Varial extension. With a stand-in for it, a payment in Circle's testnet USDC equalled its row |
| FR-4e | M | In Varial, use an account with no trustline for the asset | The page names what is missing. It does not show a server error | Blocked: needs the Varial extension. With a stand-in for it, the page named the missing trustline |

### FR-5, FR-10 and FR-11: cost and fee

| ID | Pri | Do this | Expected | Result |
|---|---|---|---|---|
| FR-5a | M | Ask the demo model once. Work out the cost by hand (section 2) | Your number equals the row's AI cost | Pass |
| FR-5b | M | Repeat with each real model | Same | Blocked: no provider keys. With a local stand-in for both companies, four rows equalled the cost by hand |
| FR-5c | M | Open the transactions from FR-5a and FR-5b | Each amount equals its row's total exactly, to seven decimals. It goes from your wallet to the `receiver_address` shown at `/config` | Pass for the demo model. The real models are blocked, as in FR-5b |
| FR-5d | M | Ask three questions | Three rows and three different transactions | Pass |
| FR-10a | M | Check any three rows | AI cost, network fee and total are separate, and the first two add up to the third | Pass |
| FR-11a | S | Ask twice. For the first charge, take the fee estimate and the actual fee from the billing record | The second row's fee is lower by the difference in value, rounded down | Pass |
| FR-11b | S | *Only if FR-11 was cut:* read the README | It says users pay the estimated fee and get no credit | Cut: FR-11 was built, so this does not apply |

### FR-6: refusing before the model

The exact numbers assume a fixed rate of 0.118 and the 0.1 XLM fee limit. "Hello" with the default answer length then needs 0.0120645.

| ID | Pri | Do this | Expected | Result |
|---|---|---|---|---|
| FR-6a | M | Grant 0.0001, then `ask "$HELLO"` | 402 `insufficient_permission`. The message gives both your cap and the possible cost. Refused before the model | Pass |
| FR-6b | M | Grant 0.0120644, then ask | Refused, the same way | Pass |
| FR-6c | M | Grant 0.0120645, then ask | 200, and one paid row | Pass |
| FR-6d | M | Grant 0.10 from a wallet that holds none of the asset, then ask | 402 `insufficient_balance` | Pass |
| FR-6e | M | Sign in with a wallet that has never granted anything, then ask | 402 with a next step. Not a 500 or 503 | Pass |

### FR-7: an unpaid answer blocks the wallet

| ID | Pri | Do this | Expected | Result |
|---|---|---|---|---|
| FR-7a | M | **[aid 1]** Set `DEMO_DELAY_SECONDS=30` and restart. Grant 0.10, ask, and cancel on the page while you wait | The answer still arrives. Its row becomes unpaid | Pass |
| FR-7b | M | Ask again | 402 `unpaid_balance`, naming the amount. Refused before the model | Pass. The amount named is the AI cost only. The network fee came on top when it was paid, see NFR-6a |
| FR-7c | M | Sign in again with the same wallet and use the new token | Still 402 `unpaid_balance` | Pass |
| FR-7d | M | Ask with a *different* wallet that has a grant | 200. Only the wallet that owes is blocked | Pass |
| FR-7e | M | Grant 0.10 again with the first wallet, then ask | 200. The old row is now paid, the new question has its own row, and there are exactly two payments | Pass |

### FR-8: cancelling without us

| ID | Pri | Do this | Expected | Result |
|---|---|---|---|---|
| FR-8a | M | Grant 0.10, ask once, cancel on the page, ask again | Cap shows 0. The second question gets 402 `insufficient_permission` | Pass |
| FR-8b | M | **[aid 2]** Run `python3 demo.py --keep-grant`, and note the token it prints. Stop the gateway and check that the page no longer loads. Run `python3 demo.py --cancel` | It prints a successful cancellation link while our gateway is off | Pass |
| FR-8c | M | After FR-8b, restart and ask with the customer's token | Cap is 0, and the question gets 402 | Pass |
| FR-8d | M | Run the README's `stellar contract invoke ... approve` command with a test wallet that has a grant | It works exactly as written, and the cap becomes 0 | Pass |
| FR-8e | M | **[aid 3]** After FR-8b, run `python3 demo.py --prove-cancelled` | It prints Stellar's refusal | Pass. The command simulates the payment and sends nothing |

### FR-9: the page

| ID | Pri | Do this | Expected | Result |
|---|---|---|---|---|
| FR-9a | M | Ask once and watch the page without refreshing it | Within about 15 seconds: new balance, new cap, and a row with model, tokens, cost, fee and a working link | Pass |
| FR-9b | M | Restart the gateway and reload the page | Earlier rows are still there | Pass |
| FR-9c | M | Stop the gateway while the page is open | The page says it cannot reach the gateway. It does not show a zero balance as if it were real | Pass |
| FR-9d | M | Sign in with a second wallet | It sees none of the first wallet's rows | Pass |

### FR-12 and FR-13: demo command and throwaway wallet

| ID | Pri | Do this | Expected | Result |
|---|---|---|---|---|
| FR-12a | M | Run `python3 demo.py` and open every link it prints | Sign in, grant, two paid answers, cancel, refused. One successful transaction for the grant, for each payment and for the cancellation | Pass |
| FR-12b | M | Run it a second time | It skips setup that is already done, and still finishes | Pass |
| FR-13a | S | In a private browser window, use a throwaway wallet through to a chat | A paid answer, with no extension installed | Pass |
| FR-13b | S | Set `DEMO_MODE=false`, restart, reload the page, and POST to `/demo/fund` | No throwaway wallet button, and `/demo/fund` does not exist | Pass |

---

## 5. Layer 2: smart account with a daily budget

Set `PAYMENT_METHOD=smart_account`, restart, and open `http://localhost:8000`.

| ID | Pri | Do this | Expected | Result |
|---|---|---|---|---|
| FR-14a | M | Create an account with a passkey | The page shows a `C...` address that opens in the explorer | Fail: while testnet was busy, creating an account failed on the first try and worked on the second. Later it worked three times out of three, but the cause was still there. Being fixed. Simulated passkey |
| FR-14b | M | Fund it, grant a daily budget of 0.10, and link it | The page shows a balance and 0.10 remaining. The gateway key is on a rule for this one token only, never on the default rule | Pass. Simulated passkey. Two later grants failed for the reason in FR-14a, and the third worked |
| FR-14c | M | `ask "$HELLO"`, then open the transaction | Paid. It is a `transfer` from the `C...` address to `receiver_address` | Pass. Simulated passkey |
| FR-14d | M | Cancel the passkey prompt while granting | Nothing changes, and you can try again | Pass. Simulated passkey |
| FR-14e | M | Open the page at `http://127.0.0.1:8000` | It tells you to open `localhost` instead | Pass |
| FR-14f | M | Sign in, but link no account, then ask | 402 with a next step, not a server error | Pass. But the next step it names, a higher cap, does not fit someone who has no smart account |
| FR-14g | M | With a second user's token, try to link the first user's account and rule id | Refused. The first user's link still works | Pass. Software key |
| FR-15a | M | With a budget of 0.10 active, run `python3 demo.py --smart-account --prove-cap` | It prints a link to a **failed** transaction for more than the budget. The balance does not change | Pass, error 3221. Software key |
| FR-15b | M | Grant a daily budget of 0.0121, ask once, then ask again | The first is paid. The second gets 402 before the model | Pass. Simulated passkey |
| FR-15c | M | Ask in the evening, then look again after more than 24 hours | That charge no longer counts against the budget, with no new grant | Blocked: needs more than 24 hours. FR-15c-short in section 12 shows it with two minutes |
| FR-16a | S | Run `python3 demo.py --smart-account --prove-recipient` | Stellar refuses a payment to another address. An ordinary question is still paid | Pass, error 3245. Software key |
| FR-16b | S | Compare the rule's allowed recipient with `/config` | It equals `receiver_address`, and is not the gateway's own address | Pass. Simulated passkey |
| FR-16c | S | *Only if FR-16 was cut:* read the README | It says the budget limits the amount but not the destination | Cut: FR-16 was built, so this does not apply |
| FR-17a | M | Remove the gateway's access on the page, then ask | The passkey is requested. Cap shows 0, and the question gets 402 | Pass. Simulated passkey |
| FR-17b | M | **[aid 3]** After removal, run `python3 demo.py --smart-account --prove-cancelled` | It prints Stellar's refusal | Pass, error 3000. Software key. The command simulates the payment and sends nothing |
| FR-17c | M | Grant again and stop the gateway. Run the README command that serves the page alone, and remove access there | Removal succeeds without our API. After a restart, the next question gets 402 | Pass. Simulated passkey |
| FR-18a | M | Run the unchanged `examples/chat.py` under each payment method | It works with both. Only the token differs | Pass. Software key |
| FR-18b | M | Compare a usage row from each method | Same columns and same meaning | Pass |
| FR-18c | M | Set `PAYMENT_METHOD=allowance` and run the smoke test | Passes. Layer 1 still works as the fallback | Pass |
| L2-7 | M | Repeat FR-7a to FR-7e with a smart account, removing access in place of cancelling | Same results | Pass. Simulated passkey. The 402 named a far smaller amount than was collected, see NFR-6a |

FR-15c needs a full day. Start it on the evening of 28 December, or mark it Blocked and rely on the automated window test.

---

## 6. Layer 3: EURC and XLM

Run only if Layer 3 is started. Choose the asset with the page's selector, or by adding `-H "X-Payment-Asset: XLM"` to the helper.

| ID | Pri | Do this | Expected | Result |
|---|---|---|---|---|
| FR-19a | M | Grant 1 XLM, 0.10 EURC and 0.10 USDC. Ask once in each | Three paid rows, each showing its asset, the rate and when the rate was published | Cut: Layer 3 is not built |
| FR-19b | M | Open the three transactions | Each moves the asset the row names, and we receive that same asset | Cut: Layer 3 is not built |
| FR-19c | M | Compare each rate with a public price site | Close. Testnet feeds can differ a little, so investigate anything over about 5% | Cut: Layer 3 is not built |
| FR-19d | M | Cancel only the XLM grant, then ask in XLM and in USDC | XLM gets 402. USDC is still paid | Cut: Layer 3 is not built |
| FR-19e | M | Ask in XLM from a wallet holding little more than the XLM its account must keep | 402 `insufficient_balance`. The page does not count the locked XLM as spendable | Cut: Layer 3 is not built |
| FR-19f | M | Send `X-Payment-Asset: BTC` | 400 with a clear message | Cut: Layer 3 is not built |
| FR-20a | M | Set `PRICE_MAX_AGE_SECONDS=1`, restart, and ask in each asset | EURC and XLM get 503 `price_unavailable` before the model. USDC is paid | Cut: Layer 3 is not built |
| FR-21a | S | Automated only: two XLM prices that disagree | See section 9 | Cut: Layer 3 is not built |

If the faucet gives no EURC, mark the EURC part Blocked and say in the README that it is untested.

---

## 7. Security, reliability and quality

| ID | Pri | Do this | Expected | Result |
|---|---|---|---|---|
| NFR-1a | M | Look at every field on the page and every request field in DEV section 4 | None asks for a private key or a passkey | Pass in both layers |
| NFR-1b | M | Make a new throwaway testnet key and send its `S...` secret as the message text | 400 †, no model call, and the secret does not appear in the logs | Pass |
| NFR-2a | M | Layer 1: with a grant open, run `python3 demo.py --prove-cap` | It prints a link to a **failed** transaction (contract error 9). The balance and cap do not change | Pass at `64b7a73`, error 9. At `a315eb0` the payment failed for another reason |
| NFR-2b | M | Layer 2: this is FR-15a | Refused by Stellar | Pass, error 3221. Software key |
| NFR-3a | M | Run the secret scan below on the full history | No results | Pass |
| NFR-3b | M | Ask a question containing `zebra-4417`. Then search the logs and the database files for `zebra-4417`, your token, and the start of each secret in `.env` | No results | Pass in both layers |
| NFR-3c | M | `git ls-files` | No `.env`, no `data/`, and no `.db` file | Pass |
| NFR-3d | M | `grep -rn "receiver.json" gateway/` | No results. The gateway never reads the receiving account's secret | Pass |
| NFR-4a | M | Send a message of about 17,000 characters | 413 `request_too_large`, before the model | Pass |
| NFR-4b | M | Send each on its own: `max_tokens` of 0, then 1025; an empty `messages` list; 51 messages | 400 each time, saying what is allowed | Pass |
| NFR-4c | M | Send each on its own: `"stream": true`; `"temperature": 0.5`; a `tools` list | 400 `unsupported_parameter`, naming the field | Pass |
| NFR-4d | M | Ask a real model to reply with exactly `<img src=x onerror=alert(1)>`, on the page | It shows as plain text, and no pop-up appears | Pass, with a local stand-in for the model |
| NFR-4e | M | Try the page from another device on your network | Not reachable, because the gateway listens only on this computer | Pass. There was no second device. A connection to this computer's own network address was refused |
| NFR-5a | M | Ask a question, and press Ctrl+C as soon as the answer appears. Wait 90 seconds, restart, and ask again. Do this five times | Each answer has exactly one successful payment in the explorer | Pass in both layers. Layer 2: software key. But two gateways in one folder can charge twice, see EXTRA-7 |
| NFR-5b | M | Send two questions from one wallet at the same moment | Each answered question is paid once. One may get 429 instead of an answer | Pass in both layers. Layer 2: software key |
| NFR-5c | M | Send one question each from two wallets at the same moment | Both are answered and paid, each from the right wallet | Pass in both layers. Layer 2: software key |
| NFR-6a | M | Collect every refusal message you saw in sections 4 to 7 | Each says what happened and what to do next. None shows a code trace or raw provider text | Fail in both layers: a few refusals name a wrong cause or a wrong amount. Partly being fixed |
| NFR-7a | M | On a computer that has never held the project, install only the listed prerequisites, clone, and run `python3 demo.py`. Time it | The full FR-12a result, with nothing edited and no account or wallet. Target: under ten minutes. Time: 106.9 seconds | Pass. An empty folder and home directory, but not a new computer. Only the port and the branch were changed |
| NFR-7b | M | Run it with a version of Node that is too old, or none | It names what is missing and how to install it | Pass |
| NFR-8a | M | Disconnect from the internet and run `python3 demo.py --test` | All pass | Pass |
| NFR-9a | M | Read the README and try to confirm every claim | Each is true today, or listed as mocked, manual or unfinished | Blocked: the README was still being changed |
| NFR-10a | M | Set the passphrase to `Public Global Stellar Network ; September 2015` and start | Refuses to start, and says it is testnet only | Pass |
| NFR-10b | M | Keep the testnet passphrase, but point `RPC_URL` at a mainnet server | Refuses to start | Pass, with a local stand-in for a mainnet server |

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
| SUB-1 | The repository opens in a private browser window and has a licence | Blocked: not checked yet. It is due after the last commit |
| SUB-2 | The README says what it does, who it is for, how to run it, and what is unfinished or mocked | Blocked: not checked yet. It is due after the last commit |
| SUB-3 | "How to run" lists prerequisites, environment variables without secrets, and `python3 demo.py` | Blocked: not checked yet. It is due after the last commit |
| SUB-4 | Every contract ID and transaction link opens, and is dated. Contracts we did not deploy are credited | Blocked: not checked yet. It is due after the last commit |
| SUB-5 | The README covers provider terms on resale, fees that exceed the AI cost, and unaudited contracts | Blocked: not checked yet. It is due after the last commit |
| SUB-6 | The README has no text addressed to judges or AI reviewers | Blocked: not checked yet. It is due after the last commit |
| SUB-7 | NFR-3a and NFR-7a passed **after** the last commit | Blocked: not checked yet. It is due after the last commit |
| SUB-8 | Submitted by 29 Dec, 20:00 Amman. Then open the submission and click every link | Blocked: not submitted yet |

---

## 9. Automated tests

All of these run with `python3 demo.py --test`, offline, using the in-memory payment and fake providers. The builder writes them together with the code. All are Must unless marked S.

### Billing arithmetic
Prices 0.10 / 0.01 / 0.50, and XLM at 0.118.

| ID | Input | Expected | Result |
|---|---|---|---|
| A-BILL-1 | 500 in, 300 out | AI cost 2,000 units | Pass |
| A-BILL-2 | 1 in, 1 out | 6 units | Pass |
| A-BILL-3 | 3 in, all cached, 0 out | 1 unit (rounded up from 0.3) | Pass |
| A-BILL-4 | 1,000 in with 400 cached, 0 out | 640 units | Pass |
| A-BILL-5 | Fee estimate 23,039 stroops | Fee 2,719 units | Pass |
| A-BILL-6 | A-BILL-1 plus A-BILL-5 | Total 4,719 units | Pass |
| A-BILL-7 | Fee estimate 2,600,000 stroops, above the limit | Fee 118,000 units. We absorb the rest | Pass |
| A-BILL-8 (S) | Estimate 23,039, actual 21,000 | Credit 240 units | Pass |
| A-BILL-9 (S) | A-BILL-6 again, with that 240 credit | Fee 2,479, total 4,479, credit left 0 | Pass |
| A-BILL-10 (S) | Fee 100, credit 150 | Fee 0, credit left 50 | Pass, with other numbers than these |
| A-BILL-11 (S) | Estimate 21,000, actual 23,039 | Credit 0, never negative † | Pass |
| A-BILL-12 (S) | Estimate 2,600,000, actual 2,500,000 | Credit 0. The user paid for only 1,000,000 † | Pass |
| A-BILL-13 | Search the money code for `float` | None | Fail: the code has no float, but the test looks at only a small part of it. Being fixed |

### Pre-check
Defaults: 512 answer tokens and a 0.1 XLM fee limit.

| ID | Input | Expected | Result |
|---|---|---|---|
| A-PRE-1 | 500-byte prompt; balance and cap both 121,140 units | Allowed | Pass |
| A-PRE-2 | Same, with the cap at 121,139 | 402 `insufficient_permission`; provider called 0 times | Pass |
| A-PRE-3 | Same, with the cap at 121,140 and the balance at 121,139 | 402 `insufficient_balance`; provider called 0 times | Pass |
| A-PRE-4 | Stellar cannot be reached | 503 `stellar_unavailable`; provider called 0 times | Pass |
| A-PRE-5 | Token errors 13 and 6, and policy error 3220 | Read as zero, so 402, not 503 | Pass |
| A-PRE-6 | An expired grant | Cap reads 0, so 402 | Pass. For Layer 1 the test only pretends that Stellar answers 0. EXTRA-23 shows it with a real grant |
| A-PRE-7 | A prompt in Arabic or with emoji | Length counted in UTF-8 bytes, not characters | Pass |

### Sign-in

| ID | Input | Expected | Result |
|---|---|---|---|
| A-AUTH-1 | A correct signature | A token | Pass |
| A-AUTH-2 | The same challenge used twice, including at the same moment | Only one token | Pass |
| A-AUTH-3 | A challenge older than five minutes | Refused | Pass |
| A-AUTH-4 | Signed by a different wallet, or the message was changed | Refused | Pass |
| A-AUTH-5 | A token older than seven days | 401 | Pass |
| A-AUTH-6 | Read the `tokens` table | A hash only, never the token | Pass |
| A-AUTH-7 | A malformed address or signature | 400, not a crash. 401 for a signature that can be read but has the wrong length | Pass |

### Providers

| ID | Input | Expected | Result |
|---|---|---|---|
| A-PROV-1 | A saved OpenAI reply with cached tokens | Cached tokens are not counted twice | Pass |
| A-PROV-2 | A saved Anthropic reply with cache reads and writes | Input is the sum of all three input fields | Pass |
| A-PROV-3 | Anthropic `end_turn`, `max_tokens`, `refusal` | `stop`, `length`, `content_filter` | Pass |
| A-PROV-4 | A reply with no token counts | 502 `provider_error`, record `failed`, nothing charged | Pass |
| A-PROV-5 | A provider error, and a timeout after 60 seconds | 502, nothing charged, and no raw provider text shown | Pass. The 60 seconds are checked as a setting, not by waiting |
| A-PROV-6 | Demo model with an answer limit of 5 | At most 5 output tokens, and `finish_reason` is `length` | Pass |
| A-PROV-7 | The request sent to each real provider | Hidden reasoning is off, and the answer limit is passed on | Pass |

### Charging, failures and restarts
"One payment" means exactly one successful payment for that answer.

| ID | Situation | Expected | Result |
|---|---|---|---|
| A-PAY-1 | A normal charge | `answered`, then `submitted`, then `paid`. The hash is saved before sending | Pass |
| A-PAY-2 | Crash before the record is saved | No charge | Pass |
| A-PAY-3 | Crash after saving, before payment | One payment after restart | Pass. But no test notices if the gateway skips this step when it starts |
| A-PAY-4 | Crash after the hash is saved, before sending | Nothing new is sent until the old transaction has expired. Then one payment | Pass |
| A-PAY-5 | Crash after sending | The hash is looked up after restart. One payment | Pass |
| A-PAY-6 | Sent, not found, not yet expired | Stays `submitted`. The next request waits, then gets 429 with `Retry-After: 5` | Pass. The wait is not covered by the test. By hand it was 15 seconds |
| A-PAY-7 | Sent, not found, past expiry by Stellar's own clock | `unpaid`, then retried once | Pass |
| A-PAY-8 | Stellar reports the payment failed | `unpaid`. The next request retries it | Pass. But no test checks this with the real payment class. EXTRA-20 shows it on testnet |
| A-PAY-9 | Simulation refuses the payment | `unpaid`, and nothing is sent, so there is no fee | Pass |
| A-PAY-10 | A wallet with an unpaid row asks again, and the retry fails | 402 `unpaid_balance` with the amount. Provider called 0 times. Never two unpaid rows | Pass |
| A-PAY-11 | Two requests at once from one wallet | One at a time. Never two unpaid rows | Pass. The test does not check "never two unpaid rows" |
| A-PAY-12 | The gateway has no XLM for fees | The answer is kept as owed, and nothing is lost or paid twice | Pass |
| A-PAY-13 | The app disconnects after the record is saved | The answer is still charged once | Pass |

### Structure and limits

| ID | Check | Expected | Result |
|---|---|---|---|
| A-STR-1 | Imports in `chat`, `billing`, `rates` and `providers` | None names a payment class | Fail: the code keeps this rule, but the test misses one ordinary form of import. Being fixed |
| A-STR-2 | The billing tests, run against both payment classes with fake Stellar replies | Same records and states | Pass |
| A-STR-3 | With `PAYMENT_METHOD=allowance`, call `/v1/permission/code` | 404 | Pass. The test does not use the setting itself. By hand, the gateway with this setting answered 404 |
| A-STR-4 | Every error code in DEV 4.5 | Right status, OpenAI error shape, and a next step in the message | Fail: the test checks three refusals, not every code. By hand, all codes met were right. Being fixed |

### Layer 2

| ID | Check | Expected | Result |
|---|---|---|---|
| A-L2-1 | Our signature compared with a sample made by the kit | Identical | Pass |
| A-L2-2 | Link a rule that has an extra signer, no spending limit, the wrong token, the wrong program hash, or has expired | Each refused, naming the wrong field | Pass |
| A-L2-3 | A rule code that was used before, has expired, or belongs to another user | Refused | Pass |
| A-L2-4 | Spending history with entries inside and outside 17,280 ledgers | Only the entries inside count | Pass. The test would not notice a gateway that ignores the rule's own period. FR-15c-short shows that it is read |
| A-L2-5 | The rule was removed | Cap 0 | Pass |

### Layer 3
Example rates: XLM 0.1158, EURC 1.16. AI cost $0.0002, fee 23,039 stroops.

| ID | Check | Expected | Result |
|---|---|---|---|
| A-L3-1 | Pay in XLM | AI cost 17,272, fee 23,039, total 40,311 units | Cut: Layer 3 is not built |
| A-L3-2 | Pay in EURC | AI cost 1,725, fee 2,300, total 4,025 units | Cut: Layer 3 is not built |
| A-L3-3 | A price 901 seconds old, dated 61 seconds ahead, or missing | 503 before the model | Cut: Layer 3 is not built |
| A-L3-4 | Fresh before the answer, stale at charge time | Charged at the earlier price, with that price's time recorded | Cut: Layer 3 is not built |
| A-L3-5 (S) | XLM sources at 0.1000 and 0.1019 | Accepted | Cut: Layer 3 is not built |
| A-L3-6 (S) | XLM sources at 0.1000 and 0.1030 | 503 | Cut: Layer 3 is not built |
| A-L3-7 | The highest possible cost in EURC and XLM | Includes the extra 5%. USDC does not | Cut: Layer 3 is not built |
| A-L3-8 | A price feed that uses a different number of decimals | Read from the feed, not assumed | Cut: Layer 3 is not built |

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

| Date and time (UTC) | Layer and commit | Tester | Passed / Failed / Blocked / Cut | Failed tests |
|---|---|---|---|---|
| 28 Dec 2026, 15:48 to 17:15 | Layer 2 (sections 3, 5, 7 and 9), attacks on it, and its contracts. `a315eb0`, then `64b7a73` | A | 62 / 4 / 1 / 1 | FR-14a, NFR-6a, ATTACK-15, A-STR-1 |
| 28 Dec 2026, 15:48 to 17:12 | Layer 1 (sections 3, 4, 7 and 9), and 31 checks of robustness. `a315eb0`, then `64b7a73` | B | 132 / 15 / 6 / 1 | NFR-6a, EXTRA-5, EXTRA-7, EXTRA-10, EXTRA-12, EXTRA-13, EXTRA-17, EXTRA-18, EXTRA-19, EXTRA-24, EXTRA-25, EXTRA-27, EXTRA-30, A-BILL-13, A-STR-4 |

Testers A and B are two AI agents, the quality managers in [PLAN.md](../PLAN.md). Neither wrote the code. They worked separately, each in its own clone, on one cloud computer with Linux, Python 3.13, Node 22 and Chrome, against Stellar testnet and with the demo model.

**Totals in this file**

| Section | Pass | Fail | Blocked | Cut | Rows |
|---|---|---|---|---|---|
| 3 Smoke test | 7 | 0 | 0 | 0 | 7 |
| 4 Layer 1 | 40 | 0 | 5 | 1 | 46 |
| 5 Layer 2 | 17 | 1 | 1 | 1 | 20 |
| 6 Layer 3 | 0 | 0 | 0 | 8 | 8 |
| 7 Security, reliability and quality | 21 | 1 | 1 | 0 | 23 |
| 8 Submission | 0 | 0 | 8 | 0 | 8 |
| 9 Automated tests | 53 | 3 | 0 | 8 | 64 |
| **Planned tests** | **138** | **5** | **15** | **18** | **176** |
| 12 Checks that are not in the plan | 43 | 13 | 0 | 0 | 56 |

This counts the results in the tables, by section:

```bash
awk '/^## / {s = $2}
  match($0, /\| (Pass|Fail|Blocked|Cut)[ .,:][^|]*\|$/) {
    split(substr($0, RSTART + 2), w, /[^A-Za-z]/); n[s " " w[1]]++ }
  END {for (k in n) print k, n[k]}' requirements/TEST_CASES.md | sort -n
```

- The testers' own lists have 222 rows. Both ran the smoke test, NFR-1a, NFR-3b, NFR-5a, NFR-5b, NFR-5c, NFR-6a and A-PRE-5, with the same results. Each of these is one row here, which leaves 152 planned and 56 other rows.
- The other 24 planned rows were not run. The 16 for Layer 3 are Cut, because it is not built. The 8 of section 8 are Blocked until the last commit.

**How to read the results**

- **Commits.** Of Layer 2, FR-14g, FR-15b, FR-16b, FR-17c, L2-7, NFR-5a, NFR-5b, NFR-5c, FR-15c-short and the attacks ran at `a315eb0`, the rest at `64b7a73`. Tester B worked at `a315eb0`. The results of NFR-2a, NFR-3a, NFR-3c, NFR-3d, A-PRE-6, A-PAY-12, A-PAY-13, EXTRA-14 and EXTRA-17 are from `64b7a73`, and so are those whose rows say so. Between the two commits, `demo.py`, `gateway/plain_errors.py`, two scripts in `tools/`, tests and DECISIONS.md changed, but not the code that takes payments and not the page.
- **Failed.** The cause of every failure is still in `64b7a73`. What is marked "Being fixed" was corrected later the same day, by 18:36. [STATUS.md](../STATUS.md#independent-check) names the commits. What is marked "Not fixed" is still open at `5a1222c`. Of NFR-6a, the causes of EXTRA-18 and EXTRA-30 are corrected, the rest is not. The failed tests are being run again, and the second result will be added.
- **No real passkey was used.** On the page, Chrome's virtual authenticator took its place: "simulated passkey". The scripted customer signed with a software key. The attacks used software keys too.
- **Not run on 28 December:** an OpenAI or Claude model, the Varial extension, Windows, macOS, a new computer, a phone, or a browser other than Chrome. Where a row says "stand-in", the tester's own small program took the place of the AI companies, of Varial or of a mainnet server.
- **Run earlier by the founders,** on their own Windows computer: Layer 1 from a fresh clone, and three questions to Claude Haiku 5.5, two of them paid in Circle's testnet USDC by a script, without Varial. [VERIFICATION.md](../VERIFICATION.md) has the details. Nobody has run the OpenAI model, Varial or a passkey on a real device so far ([STATUS.md](../STATUS.md)), and there is no record of a run on macOS.
- **Rule 3, the explorer.** The test computer cannot reach it. The testers read each transaction from Stellar's RPC server (`getTransaction`) instead, and every transaction below was read there again for this log. The links were not opened.
- **Changed wording.** FR-15a, FR-16a and FR-17b now name the command with `--smart-account`, which it needs for Layer 2. A-AUTH-7 named only 400. A signature that can be read but has the wrong length gets 401, like any other wrong signature, and the row now says so. Section 9 got a Result column, and section 12 is new.

**Failures in the planned tests**

**For each failure, write down:** the test ID, the commit, what you did, what you expected, what happened, the `X-Gateway-Request-Id`, and the transaction link if there is one. Never paste a token or a key.

| Test | Commit | What was done | Expected | What happened | Request ID or transaction |
|---|---|---|---|---|---|
| FR-14a | Seen at `a315eb0` | Pressed **Create smart account** while testnet was busy | The page shows a `C...` address | "No smart account was created. The smart account could not be reached or changed. Check your connection and try again in a minute." The transaction never reached a ledger. The page offered the lowest network fee, 100 stroops. It also happened in the project's own browser check, and to two grants (FR-14b) | None, the page sends this directly to Stellar. The second try: [be6cf21c…](https://stellar.expert/explorer/testnet/tx/be6cf21c8dedcee938db6937d570e245fbc826810cf6c6cce3909995c8c792bb) |
| NFR-6a, Layer 2 | Both | Asked with an empty smart account, while the wallet held 5 test dollars | A refusal that says what is wrong | "Your wallet holds 0.0000000 …". The wallet was not empty, the smart account was | None in the refusal. The 5 test dollars in the wallet: [438900a4…](https://stellar.expert/explorer/testnet/tx/438900a46dc830d7b351ea8df10186286795d10fb518aa565f29266877f210b5) |
| NFR-6a, both layers | Both | Asked again after an unpaid answer | The refusal names the amount that is collected | It named the AI cost without the network fee. Layer 2: 0.0000221 named and 0.0118221 collected, and in L2-7 0.0000227 and 0.0116482. Layer 1: 0.0000221 and 0.0002007 | `req_c1ed923fa27c9e5db8341091` [a2c3e26e…](https://stellar.expert/explorer/testnet/tx/a2c3e26e03126a3286c5db636380a56e78643843d8ba5d500792c19f829cc8a9), `req_3ece902fa6ae92af2cf6c571` [a8301735…](https://stellar.expert/explorer/testnet/tx/a8301735ecede423e5ad5bfb147fbbd75299dd351bc8d3e98f9262f770ceefdc), `req_6f1815072da846afd5d76128` [52e5aa8d…](https://stellar.expert/explorer/testnet/tx/52e5aa8d4a80f4027035e0b26be245b62a0650edc5de490ef44348ca89ffd207) |
| NFR-6a, both layers | Both | EXTRA-18, EXTRA-19 and EXTRA-30 in section 12 | A refusal that names the cause | "Stellar testnet cannot be reached" and "Make sure your wallet holds enough", when neither was the cause | None in the refusal |
| A-BILL-13 | Both | Worked out the fee and the AI cost with floats, in a copy | The test fails | All tests passed. The test looked at 24 of the 277 lines of `billing.py` | |
| A-STR-1 | Both | Used a payment class in `chat.py`, in a copy, after `from gateway.payments import smart_account` | The test fails | All tests passed | |
| A-STR-4 | Both | Removed the next step from a message, and gave every error the same type, in a copy | The test fails | All tests passed | |

**Transactions behind the Must tests**

FR-16a is a Should, and FR-4d is blocked. Both were in this table from the start. Amounts are in DUSD, our own test dollar, except in FR-4d. All of these succeeded on Stellar, except the five that are marked as failed.

| Test | What it shows | Transactions | 28 Dec 2026, UTC |
|---|---|---|---|
| Smoke test, Layer 1 | Steps 3 to 7 on the page: `approve` 0.1000000, payment of 0.0002007, `approve` 0. Step 1 is FR-12a | [a8747d4d…](https://stellar.expert/explorer/testnet/tx/a8747d4db43bd3241a8fb5d3799b5eb2dfd2d914a4e5bad54849263709f3373f) [6846cbeb…](https://stellar.expert/explorer/testnet/tx/6846cbebf5623d082abd5516d31437304c006bddb3f083309c000befaffa89fb) [642ec9ed…](https://stellar.expert/explorer/testnet/tx/642ec9eddf5449d7565ee5aadccb7eb75acdd8e1dae7091d0f57106cf32bd583) | 15:57 |
| Smoke test, Layer 2 | Step 1, `python3 demo.py --smart-account`: 5.0000000 to the smart account, the rule, payments of 0.0114152 and 0.0000225, one over the budget (**failed** as intended, error 3221), one to another address (**failed** as intended, error 3245), rule removed | [c9ad6d70…](https://stellar.expert/explorer/testnet/tx/c9ad6d70d5273388ea088d44478c8a333c62f0638378cf40dca9ea2a701b655d) [8e59d60a…](https://stellar.expert/explorer/testnet/tx/8e59d60a2eeff3e3c86e1e7bf9825207a2a5c3e5bc04128b821c14e7fa1a88db) [c8c13e64…](https://stellar.expert/explorer/testnet/tx/c8c13e646d218dd6bc807c882eb9ae3af132fd5377e0c0f62eb1132662574ea5) [d0b2275d…](https://stellar.expert/explorer/testnet/tx/d0b2275d4bb432e7a9ccb2796ee65a8b89fe8fe19da497cfb21f03fa9509ae5d) [02d2583f…](https://stellar.expert/explorer/testnet/tx/02d2583f3479830ffa2b0d1e074d1e3a80a4e36581987ded333387d1b43c1ac5) [2ce24f43…](https://stellar.expert/explorer/testnet/tx/2ce24f43df558c7ec7e0b58fa433441a735bdecb7a071e053af3ab4d97392d33) [a969892a…](https://stellar.expert/explorer/testnet/tx/a969892aebda48a5ac30b248f7381202d040b90f03bb2edcf0fe197f017da88d) | 16:48 to 16:49 |
| Smoke test, Layer 2 | Steps 2 to 7 on the page: account created, 5.0000000 added, the rule, payment of 0.0118221, rule removed | [d759ee21…](https://stellar.expert/explorer/testnet/tx/d759ee2120bd5ab656ea2e302cdbaed7d8e0de08caa5ebd5b5dad4d05df463d8) [36619182…](https://stellar.expert/explorer/testnet/tx/366191821935544947f1f94720529dad8bf8f9f6ae218167f13785bbbe57545a) [bb479675…](https://stellar.expert/explorer/testnet/tx/bb479675c2111d8515d0f1eb7ed021f23bef0b9df0f21665794c8169bb216c3c) [18678613…](https://stellar.expert/explorer/testnet/tx/18678613d2dba9acca9578808e9a0aa08d38ca306dd16b963ff1904224b5dd6d) [1d25988b…](https://stellar.expert/explorer/testnet/tx/1d25988b39f76cf49a81a38c0e449bf2dad1f37b5e8475987e2e040cac705a61) | 16:51 to 16:52 |
| FR-1a | Payment of 0.0001324 for the answer of `examples/chat.py` | [84cdc8db…](https://stellar.expert/explorer/testnet/tx/84cdc8db2086a9e8b20264370c77e0cb7d0b9aa5d1f617430df5f4a5b8f187f1) | 15:58 |
| FR-1b, FR-5c | Payment of 0.0002007 from the wallet to the receiving address, equal to the row's total | [0738d7f5…](https://stellar.expert/explorer/testnet/tx/0738d7f5ec74b8965bc929e877ba4f7b4e3855bc584ed7a1efe7baa39c54c69f) | 15:55 |
| FR-3d | Payment of 0.0001436, asked with a token from before the restart | [1982559c…](https://stellar.expert/explorer/testnet/tx/1982559c554c550a237062382c7a6c375ee8110942ffbc1a24c2129b72e581a9) | 16:06 |
| FR-4a | `approve` 0.1000000 with the gateway as spender | [a8747d4d…](https://stellar.expert/explorer/testnet/tx/a8747d4db43bd3241a8fb5d3799b5eb2dfd2d914a4e5bad54849263709f3373f) | 15:57 |
| FR-4b | `approve` 0.1000000, then `approve` 0.0500000 | [dcd07582…](https://stellar.expert/explorer/testnet/tx/dcd075828b80a4e35fa4e05e39edfd46321020dffe24ceddecdf575f3057b7e4) [70a22aaa…](https://stellar.expert/explorer/testnet/tx/70a22aaa0b669951278898b71a8440f8e361ed88dcb2b4ab70989176403969d8) | 16:01 |
| FR-4d, blocked | In part, with a stand-in for Varial. Circle's testnet USDC: `approve` 0.1000000, payment of 0.0002036, `approve` 0 | [87cdabbc…](https://stellar.expert/explorer/testnet/tx/87cdabbc7e4f3a856d52598e8450a72fcfd8f5d0976f041916f8462625a0b901) [6485939b…](https://stellar.expert/explorer/testnet/tx/6485939b8f24520192e5d12c6777daf0d0112da1b144b6655b1cbf8870602d9c) [e5222dd1…](https://stellar.expert/explorer/testnet/tx/e5222dd15514d0984d6ad2e5d996a6f9cfbbada85fce0158852d0850c5d135e9) | 16:06 to 16:07 |
| FR-5d | Three questions, three payments: 0.0002007, 0.0001430 and 0.0001324 | [0738d7f5…](https://stellar.expert/explorer/testnet/tx/0738d7f5ec74b8965bc929e877ba4f7b4e3855bc584ed7a1efe7baa39c54c69f) [9b6e15b6…](https://stellar.expert/explorer/testnet/tx/9b6e15b63957fcf1e5f704d23b1a8b2f2ae89cd26d4f173b60cea49b6f2715ac) [6b91e5ed…](https://stellar.expert/explorer/testnet/tx/6b91e5ed147d4184b99e65e1e688ce81f84d31b49e474507cddf06be9adcf4e8) | 15:55 |
| FR-6a, FR-6b | `approve` 0.0001000 and 0.0120644. The question was refused both times | [df97d0db…](https://stellar.expert/explorer/testnet/tx/df97d0dbcec3f4fd10b8cc3ad5f0d6d4bdc877fd38a74f5e73ba8d3213c3d40e) [d35b00df…](https://stellar.expert/explorer/testnet/tx/d35b00df2f2d63685f50b160349b114d28ec414febc3dbdac38639e3b4242a2e) | 15:56 |
| FR-6c | `approve` 0.0120645, and the payment of 0.0002007 | [bfa6f3e0…](https://stellar.expert/explorer/testnet/tx/bfa6f3e08978fc56658840ea726910b912bffb97c4be96e50f90b23bc6f4be8b) [2051626e…](https://stellar.expert/explorer/testnet/tx/2051626e1490fb42c45cf991365983457202eb4809b3a76c4ab17b5e996d1575) | 15:56 |
| FR-6d | `approve` 0.1000000 from two wallets that hold none of the asset | [def64e3f…](https://stellar.expert/explorer/testnet/tx/def64e3fd34e165882ce601a550a5f78f0f0b79559bd9a9e011f25e1979ff923) [23e8fa4c…](https://stellar.expert/explorer/testnet/tx/23e8fa4cfd598f53c8be3317ba721882e648262f17a15fb383a744b5d7e93bcd) | 15:56 |
| FR-7a | `approve` 0.1000000, then `approve` 0 before the answer came | [9ad1920d…](https://stellar.expert/explorer/testnet/tx/9ad1920d72a875a6fea6e5733ec0e39ab6ca83a8cb9fe838e556494981c83d4e) [52afcea1…](https://stellar.expert/explorer/testnet/tx/52afcea1f9387fab697c27c96368064c0ce1152810ba717247bd2930bba9c07b) | 15:58 |
| FR-7d | Another wallet: `approve` 0.1000000, and its payment of 0.0002007 | [dcf721f4…](https://stellar.expert/explorer/testnet/tx/dcf721f4c116448135a77c576772a5bf8587eaa6582c3992d5f7b5edca0c1287) [a2f6a224…](https://stellar.expert/explorer/testnet/tx/a2f6a224df384cb55f92a3eb17b543259dd21c63a9288fbe9412a20c45f35900) | 15:58 to 15:59 |
| FR-7e | `approve` 0.1000000 again, then the old answer and the new one paid: 0.0002013 and 0.0001330 | [6dcee1fb…](https://stellar.expert/explorer/testnet/tx/6dcee1fb1d365a71bd448b37e195bda8a78f8b0a7bdb4a33a47be0c2716c75c8) [b6e474c4…](https://stellar.expert/explorer/testnet/tx/b6e474c4de685556914f680151569bd9386e1886531e9555eed41c8c5daeb3c0) [01fb7e86…](https://stellar.expert/explorer/testnet/tx/01fb7e86e031b8c8e52de2106259c40ab932a80d3c2df713358d6d7b1fa633b8) | 15:59 to 16:00 |
| FR-8a | `approve` 0 from the page | [642ec9ed…](https://stellar.expert/explorer/testnet/tx/642ec9eddf5449d7565ee5aadccb7eb75acdd8e1dae7091d0f57106cf32bd583) | 15:57 |
| FR-8b | `approve` 0.1000000 and two payments, then `approve` 0 while the gateway was off | [ceba98b1…](https://stellar.expert/explorer/testnet/tx/ceba98b1f7b5013d65b6f02f9c0e16fa26ec6949d0e86185a1f0c288e42cc971) [beff5bac…](https://stellar.expert/explorer/testnet/tx/beff5bac50ae2f7476444f2f2439b973e51e4ef7f7f5bfff1278c6f1d5587da2) [d132af8f…](https://stellar.expert/explorer/testnet/tx/d132af8f858ee1f16080d5bee634517d29149f2bcbab1b479050d1f540751396) [ebdc043b…](https://stellar.expert/explorer/testnet/tx/ebdc043b19f0a6b96c21130faebb63028832f3fdd082c6750b9d76dbe252e7ac) | 16:03 to 16:04 |
| FR-8d | `approve` 0 by the README's Stellar CLI command | [536f97b8…](https://stellar.expert/explorer/testnet/tx/536f97b87b9bd59f9a72049da5fec278fa70dfa7776346de914b41947ff3bf36) | 16:05 |
| FR-9a | Payment of 0.0002011, linked in the row on the page | [e14cb82a…](https://stellar.expert/explorer/testnet/tx/e14cb82a86cdf941576212541a0c0187ec3a497462e3dbec4a1a304b4479e231) | 16:01 |
| FR-9b | The two payments whose rows were still there after the restart: 0.0002008 and 0.0001325 | [22cf614e…](https://stellar.expert/explorer/testnet/tx/22cf614ebc2ed8bb474cfdf2611e21123367a81167dc05e30f6e18bd36e38e31) [6f6b0064…](https://stellar.expert/explorer/testnet/tx/6f6b0064deb23d85404321d32b5b993db958d28805a4dc67e51fdef31d853806) | 16:06 |
| FR-9c | `approve` 0 from the open page while the gateway was off | [95a51426…](https://stellar.expert/explorer/testnet/tx/95a514265b73384eac10ed6833722e078df4b1374f684794c95c9c7e21dde7ba) | 16:02 |
| FR-12a, NFR-7a | `python3 demo.py`: `approve` 0.1000000, payments of 0.0002013 and 0.0001328, `approve` 0 | [44b79813…](https://stellar.expert/explorer/testnet/tx/44b79813bc9b3ca4c677178e08d542c597617649e19df238ddb384f1fb8f8dc3) [1870a7cf…](https://stellar.expert/explorer/testnet/tx/1870a7cfad9df19c307ed36eb330e9bcce654983306a7dc4860e782db823eff7) [2750df6e…](https://stellar.expert/explorer/testnet/tx/2750df6ec60e70800c9e632e34d1bf517bad2c555323b309f076d86599b1970b) [6dd82879…](https://stellar.expert/explorer/testnet/tx/6dd828790f77af3e8a7cf80010e68ecd782e2127f7d905aca3a9ec7c90ba9676) | 15:50 |
| FR-12b | The second run: `approve` 0.1000000, payments of 0.0001330 and 0.0001328, `approve` 0 | [8b72cadb…](https://stellar.expert/explorer/testnet/tx/8b72cadbd947989ef940b7d79a1101c8d26bbe6b2a78679e5bde8ccd8964b649) [7b40c29b…](https://stellar.expert/explorer/testnet/tx/7b40c29be9cfbb46c28f32416754265b78ec390f8bbce54bba2776a427de60b8) [7a5526e7…](https://stellar.expert/explorer/testnet/tx/7a5526e7196ee24f81abf710af1c6f4a865c2a38d4f6b3a608b76fd7688fa246) [758a8fe4…](https://stellar.expert/explorer/testnet/tx/758a8fe4fafd09b7d3fac84b4d5ae1e9651538aeb1cd3021728e3e7d7c63e3b1) | 15:51 |
| FR-14a | Four smart accounts created on the page. The first is the second try after the failure | [be6cf21c…](https://stellar.expert/explorer/testnet/tx/be6cf21c8dedcee938db6937d570e245fbc826810cf6c6cce3909995c8c792bb) [d759ee21…](https://stellar.expert/explorer/testnet/tx/d759ee2120bd5ab656ea2e302cdbaed7d8e0de08caa5ebd5b5dad4d05df463d8) [0f11cf73…](https://stellar.expert/explorer/testnet/tx/0f11cf7362b4764349f0424804e34a75603c2c98aa378caedb703259cf8ce083) [cebe64e8…](https://stellar.expert/explorer/testnet/tx/cebe64e8593dd95697642a691d1d2307f979af8d8bc1881582b75a081fd15bde) | 15:55 to 16:58 |
| FR-14b | On two accounts: 5.0000000 added, and the rule with 0.1000000 a day for this one token | [9923fbed…](https://stellar.expert/explorer/testnet/tx/9923fbed14734e39f108e2c1d85b28b207188270ab6ed9c32f078ffb319df55e) [f85559c5…](https://stellar.expert/explorer/testnet/tx/f85559c5d229216820fdc0a4869bf40e4a47c5cfb96e0d50480143879ffe469c) [36619182…](https://stellar.expert/explorer/testnet/tx/366191821935544947f1f94720529dad8bf8f9f6ae218167f13785bbbe57545a) [bb479675…](https://stellar.expert/explorer/testnet/tx/bb479675c2111d8515d0f1eb7ed021f23bef0b9df0f21665794c8169bb216c3c) | 15:55 to 16:52 |
| FR-14c | `transfer` of 0.0118221 and of 0.0118221, each from a smart account to the receiving address | [abd34407…](https://stellar.expert/explorer/testnet/tx/abd34407ea29605ec5a56f22a9eba30af24f945330a1cc7e08ebb9937febba92) [18678613…](https://stellar.expert/explorer/testnet/tx/18678613d2dba9acca9578808e9a0aa08d38ca306dd16b963ff1904224b5dd6d) | 16:00 to 16:52 |
| FR-15a, NFR-2b | **Failed** as intended, error 3221: `transfer` of 0.0884381, one unit more than was left | [2c0e4022…](https://stellar.expert/explorer/testnet/tx/2c0e4022485aa31cccf15d376ecdd0c0cbe9ba077a74a7f258638e6737749750) | 16:50 |
| FR-15b | The rule with 0.0121000 a day, and the one payment that fitted: 0.0113760 | [dbd9af21…](https://stellar.expert/explorer/testnet/tx/dbd9af2188350b933441a1baea4745e38e53ffea89e3969ae0f8e0b9b6e8dda7) [f6dff73a…](https://stellar.expert/explorer/testnet/tx/f6dff73af9847eb13fb761b1b89bcdb441e79863b21b983e1c561b24641561d2) | 16:01 |
| FR-16a | **Failed** as intended, error 3245: `transfer` of 0.0005000 to the gateway's own address. Then an ordinary payment of 0.0007881 | [7cc39bb9…](https://stellar.expert/explorer/testnet/tx/7cc39bb9a3c4655822264c72e0f78f0a976c460ec0f4ee8299f809b6c815a09b) [4cc7cbb9…](https://stellar.expert/explorer/testnet/tx/4cc7cbb952b3c015661c8d5a8e69cdd8f40d4a11d0aae32323875215aef71c60) | 16:51 |
| FR-17a | The rule removed on the page, on two accounts | [03924625…](https://stellar.expert/explorer/testnet/tx/0392462524d0c4c59b41837de2069219921fadf86c2570ea98450ffa4949fc6a) [1d25988b…](https://stellar.expert/explorer/testnet/tx/1d25988b39f76cf49a81a38c0e449bf2dad1f37b5e8475987e2e040cac705a61) | 16:00 to 16:52 |
| FR-17b | The rule removed by `--cancel`. The refusal afterwards is a simulation | [3c6f41d5…](https://stellar.expert/explorer/testnet/tx/3c6f41d55020cb81bee712ed33affe1fb886505ca8bef66587435dbf7af6b79b) | 16:51 |
| FR-17c | The rule added, then removed on the page while the gateway was off | [355594c4…](https://stellar.expert/explorer/testnet/tx/355594c4341e4a9435d3c275ce1ad0cef1a6f34478d78571ad9d1cacaf2b45f5) [465383da…](https://stellar.expert/explorer/testnet/tx/465383da5ad2115609e5e3fca14e65723e290ec32fcce023d153be64d2d832e2) | 16:06 to 16:21 |
| FR-18a | `examples/chat.py` paid from a smart account, 0.0007901, and from an allowance, 0.0001324 | [848cbf9c…](https://stellar.expert/explorer/testnet/tx/848cbf9c137b684dfdb9018d25cc15fe0c2445a75f74ee8c46286771fb19c3c1) [0a90b0ee…](https://stellar.expert/explorer/testnet/tx/0a90b0ee52ef73e8cafa0fa8e7695dc051b7ad88d83a30049db86a66a5c0c28b) | 16:54 to 16:58 |
| FR-18c | Smoke test with the allowance. `demo.py`: `approve` 0.1000000, payments of 0.0000256 and 0.0001328, `approve` 0. On the page: `approve` 0.1000000, payment of 0.0002007, `approve` 0 | [7c81a1cb…](https://stellar.expert/explorer/testnet/tx/7c81a1cb0794528d293b54a2c97394043e93feace23242c7687f87a10fa4c5cb) [82071189…](https://stellar.expert/explorer/testnet/tx/82071189a3051c31dc152679e6cb3450b5e2794ef683cab453cb28a110cd5d3e) [dd5cbdb4…](https://stellar.expert/explorer/testnet/tx/dd5cbdb41df9b4378ebf1e447a0bc719d082c4140f2fbf9db24cdffcd35f7e0b) [29f92b5b…](https://stellar.expert/explorer/testnet/tx/29f92b5bd6651d2916745ae1e85b11503bbd061e52f69277bbf7f297cfba64c3) [5bf977ee…](https://stellar.expert/explorer/testnet/tx/5bf977ee3795f2aa55abb1f87ae42a01a3f4220c69db73a417625622c1d9c042) [8a8a9df7…](https://stellar.expert/explorer/testnet/tx/8a8a9df703487c0389fb8edb164285b7cef0035a407ccc01e8e276fc70710089) [f6119cdc…](https://stellar.expert/explorer/testnet/tx/f6119cdc4756967703b218be29fbb1a9543cce96c8a00eff60d58bd63b727eb0) | 16:53 to 16:54 |
| L2-7 | The rule added, and removed before the answer came. Another wallet's payment of 0.0105039. The rule added again, then the old answer and the new one paid: 0.0116482 and 0.0000224 | [a00f2c9f…](https://stellar.expert/explorer/testnet/tx/a00f2c9faadb8f8403a4fcad20ff878036ce3208479efc389c382909c980f2df) [7cf0c1fd…](https://stellar.expert/explorer/testnet/tx/7cf0c1fd8aa0a4a40cf8012df5719c359586e0ebc7d2438153ede196f1fcb53a) [54253e60…](https://stellar.expert/explorer/testnet/tx/54253e60aed5d65d06fe6eb8615ec70d5c54e75aa402f3e3680dffb1e012fd4d) [bf410308…](https://stellar.expert/explorer/testnet/tx/bf410308ed39286e78557e0fd4f3ebcd1404b571e686939d62edf6d56981eedc) [a8301735…](https://stellar.expert/explorer/testnet/tx/a8301735ecede423e5ad5bfb147fbbd75299dd351bc8d3e98f9262f770ceefdc) [9169cb24…](https://stellar.expert/explorer/testnet/tx/9169cb24452182386071ea0487cd3635311d9861e2213914ab6bd95c1b83605e) | 16:32 to 16:35 |
| NFR-2a | **Failed** as intended, error 9: `transfer_from` of 0.0997237, one unit more than the cap that was left. Before it `approve` 0.1000000 and two payments, after it `approve` 0 | [96908e2c…](https://stellar.expert/explorer/testnet/tx/96908e2c982a85757be17ad4e86980d7a381436ccaa47625dd904e0ee75dbe6f) [fd95e760…](https://stellar.expert/explorer/testnet/tx/fd95e760dfaf638719020f4e95470ad5114e4eee197fa30cb7f68f237fd2da6e) [7e2a54fd…](https://stellar.expert/explorer/testnet/tx/7e2a54fde15b12a176e57d39f741138e219decd96c0beb0866e4654f37198f8b) [133d1820…](https://stellar.expert/explorer/testnet/tx/133d1820d1417bc21aeeea9cbdf5412d907ac0245f6068501b56eac3c4e18d73) [5321b00b…](https://stellar.expert/explorer/testnet/tx/5321b00b90c41703fb7ff73ff999e43f908c56c0ba5f475ac6aba59ebfa17c5a) | 16:34 to 16:35 |
| NFR-3b | Payment of 0.0001439 for the question that contained `zebra-4417` | [486374b0…](https://stellar.expert/explorer/testnet/tx/486374b0920b162439d257cb2f440140f88fb9e27cfd04920107517f2275f4b0) | 16:10 |
| NFR-5a, Layer 1 | Sixteen answers, sixteen payments, together 0.0022121 | [7e0093db…](https://stellar.expert/explorer/testnet/tx/7e0093dbe2f9823d5116965a7eb7ded9f68d24e7ede1a5db8c32b382b7837d32) [df0e51d0…](https://stellar.expert/explorer/testnet/tx/df0e51d0f0906588f9fa4db9e2c713ab1ad5ec9fd6d6f9f2f0c8a02cae9a2fd3) [58595e4b…](https://stellar.expert/explorer/testnet/tx/58595e4bd99080291d99ddc3bfb4608e3fdb30e5c2e399912030f0e7257a5b71) [9351a4cf…](https://stellar.expert/explorer/testnet/tx/9351a4cf55104892bb112e8cb20b431acd622600bdc3057501973291effc361c) [7e110d2a…](https://stellar.expert/explorer/testnet/tx/7e110d2a315caf56451d0484dd132001e3ee4480f87268276b83eed01ac68766) [509127c1…](https://stellar.expert/explorer/testnet/tx/509127c149d76f6a034ca0ef97ed50809e2e41251a552b9216f67fbad4298613) [e41981d0…](https://stellar.expert/explorer/testnet/tx/e41981d091ec56d142707b4dfde99bdd5e5e1128d683e9670e83603eca7e4bee) [6747ccd3…](https://stellar.expert/explorer/testnet/tx/6747ccd331fac55ecf01655a6470399596eb8f8ecdc09473de81e2e08d5036b9) [da7a36ad…](https://stellar.expert/explorer/testnet/tx/da7a36ad17ee63079e4c772284b3fcb64985ba4942d1be5d90216df115c6ec96) [b4269874…](https://stellar.expert/explorer/testnet/tx/b4269874f7a6d11853425a6cbd88351a4f4bbd37f662e26f7378aedc795fcf79) [774c529c…](https://stellar.expert/explorer/testnet/tx/774c529c402c3f4c8a89addeccc576b32051f1b5c5cd3d014d2ce0d72af8c0b0) [2d8bf20f…](https://stellar.expert/explorer/testnet/tx/2d8bf20f0d2c0a7e3e701f61ed6734ea68eccc59f9c52dcc0ecf8118695a4b18) [dc82ed7a…](https://stellar.expert/explorer/testnet/tx/dc82ed7adc27225472f39fd9729bfc8387ca9b616f7161e9a1b5cf2f609d57ae) [91d6d091…](https://stellar.expert/explorer/testnet/tx/91d6d0911501380fef7d139df0f8d9dc901ee06996c566caab98a7ce7e64ce59) [4fac2e23…](https://stellar.expert/explorer/testnet/tx/4fac2e238661b482231664c06c470793b3cfd06000c309a8f954613a14e879e0) [56c4e6e3…](https://stellar.expert/explorer/testnet/tx/56c4e6e35f703e5cf033b8af3c6301d055e6f283eec387ab31ae4879b21085d9) | 16:14 to 16:22 |
| NFR-5a, Layer 2 | Fourteen answers, fourteen payments, together 0.0114338 | [31ef0d1d…](https://stellar.expert/explorer/testnet/tx/31ef0d1dd3702ed63ee3c0f18555bd582477638ccc775a586fe13c3b34c1d675) [9f9c6656…](https://stellar.expert/explorer/testnet/tx/9f9c6656b570ad7ae59eb9a6c81b8371e35b4479052ef1edb4bf4b6fc1095110) [b446591f…](https://stellar.expert/explorer/testnet/tx/b446591f7e2a4730ce49c8235da7ec4e24337a11085aeedf33cd67a01922aa18) [ed08dd60…](https://stellar.expert/explorer/testnet/tx/ed08dd60d0e362f81992500c693dc893ed10368b4fd9736cc98996e8feec27b3) [ea812205…](https://stellar.expert/explorer/testnet/tx/ea812205290267838be012e11638469daa90e354386ad2062c7071ed170e03cc) [79a1ae21…](https://stellar.expert/explorer/testnet/tx/79a1ae21847814705adcc90baaf2a19b7bd54ef583c3d2231630b436637abf96) [eecd7156…](https://stellar.expert/explorer/testnet/tx/eecd71560ed2ab6c80cbf8e240cb6eee64e159b10b8ac26217b5b83d740ac571) [385cfd90…](https://stellar.expert/explorer/testnet/tx/385cfd90e027e3c7ae5972188b612e3dc044b124761f7e730630ca377a91d08a) [51acec39…](https://stellar.expert/explorer/testnet/tx/51acec39227cae6688e80f9b735401cddb9afb082478639c09c03176b92325e8) [8f287d75…](https://stellar.expert/explorer/testnet/tx/8f287d756fb9363b45815e8a999ae30a1870ced0e88fdb88c6d51410673d4909) [f9efdd17…](https://stellar.expert/explorer/testnet/tx/f9efdd1759c8480efd994fc9d14752abc9b3c2cb13811822ae48347cc52b745b) [593f4785…](https://stellar.expert/explorer/testnet/tx/593f47859294faa182b352265161f63008da7402a0d4c87fd4c4a643b3a19aa8) [bc346012…](https://stellar.expert/explorer/testnet/tx/bc346012b0f8f4725312121e6c3085d9a0c4738149ee9d427046ae51ace942eb) [d1cafc44…](https://stellar.expert/explorer/testnet/tx/d1cafc44dc4a2ec6e54595e15e511f09d24ffd4fecb4fe0e916aba7c5e4f4ae3) | 16:38 to 16:46 |
| NFR-5b, Layer 1 | Two questions at once: both paid, 0.0001430 and 0.0001324 | [7f2b6bb0…](https://stellar.expert/explorer/testnet/tx/7f2b6bb0cd5fc62af23cd71f65005472f8e58b3303d90db3a8b7e03ec7595c97) [11d4bc00…](https://stellar.expert/explorer/testnet/tx/11d4bc002657ed1bfc6c56eaee5d860a5124e40409c1a60d3446eadbe6b7fa86) | 16:13 |
| NFR-5b, Layer 2 | Two at once, one answered: 0.0074525. Five at once, three answered: 0.0000513, 0.0008857 and 0.0008967 | [748755f8…](https://stellar.expert/explorer/testnet/tx/748755f87c2aef3f64db2e84c0f4440e902954569d6f03132a1ccee690618b8c) [6169d9f2…](https://stellar.expert/explorer/testnet/tx/6169d9f242d1d965b7cf057d4a10764d6c53141854550c513cafb0b184fdb413) [2777a659…](https://stellar.expert/explorer/testnet/tx/2777a659ac66f0388601e6145d7bc3a4d278ff85b53f991469e147072e15901d) [35c9bfd9…](https://stellar.expert/explorer/testnet/tx/35c9bfd975dcb68437861f580f87087d60da3248af051e7bbff65d5303e2c2c4) | 16:07 to 16:08 |
| NFR-5c, Layer 1 | Two wallets at once: 0.0001325 and 0.0002008 | [f6dd0a6a…](https://stellar.expert/explorer/testnet/tx/f6dd0a6a5f3be31685a484a3b87124e5c6d2680794db3925d8a32b95e4567353) [bd4a8ea6…](https://stellar.expert/explorer/testnet/tx/bd4a8ea657ebf66455da88a43b344d20f85776b80fcffdd35230e5811043a18e) | 16:14 |
| NFR-5c, Layer 2 | Two smart accounts at once: 0.0118225 and 0.0008972 | [cf05ee80…](https://stellar.expert/explorer/testnet/tx/cf05ee80678c7dde57abac88ec00d52ca9b332bf276476ecfd324c5bafd22fa9) [f52e67c4…](https://stellar.expert/explorer/testnet/tx/f52e67c4b4b3392b64467c2e3fd98fa9e19a1ebe026ab21753cc38fa644bddaf) | 16:08 |

---

## 12. Checks that are not in the plan

The testers also tried 56 things that no row above asks for: attacks on the link between a wallet and a smart account (ATTACK), the contracts we use (CONTRACT), and what else a stranger might meet (EXTRA).

| ID | What was tried | Result |
|---|---|---|
| FIRST-CONTACT-L2 | A new clone with only the README to go by: `python3 demo.py --smart-account` | Pass, 137 seconds. Each of the seven transactions does what the printed line says |
| FR-15c-short | A budget that renews every 24 ledgers, about two minutes: used up, then asked again | Pass: refused, and two minutes later paid without a new grant |
| ATTACK-1 | Another user links the first user's account and rule | Pass: refused |
| ATTACK-2 | Another user is the first to link a new rule, whose code everyone can read on Stellar | Pass: refused |
| ATTACK-3 | The same rule linked again after its code was used | Pass: refused, for both users |
| ATTACK-4 | A user signs a rule that carries another person's code | Pass. Not refused: that person's questions are then paid from the user's account, up to the rule's budget and only to our receiving address |
| ATTACK-5 | A rule whose code had expired | Pass: refused |
| ATTACK-6 | Rules with a second signer, with another key, or with the gateway's key in another form | Pass: refused, one of them by Stellar itself |
| ATTACK-7 | Rules with one policy too many, without the recipient limit, without the daily budget, or with neither | Pass: refused |
| ATTACK-8 | Rules that may also pay the user, or only the user, or only the gateway's own address | Pass: refused |
| ATTACK-9 | A rule for every contract, and one for XLM instead of our token | Pass: refused |
| ATTACK-10 | Contracts that only look like a smart account, and an ordinary wallet address | Pass: refused |
| ATTACK-11 | A rule that had already expired | Pass: refused |
| ATTACK-12 | The owner changes a rule after linking it, in five ways | Pass. Nobody can take another user's money. But the gateway can lose one answer, and it does not notice when the owner removes the recipient limit |
| ATTACK-13 | A thief has the only key of a rule like the gateway's | Pass. An ordinary payment to our receiving address went through. The contracts refused everything else |
| ATTACK-14 | A user who owes for an answer links another smart account | Pass. The debt was collected from the new account before the next answer |
| ATTACK-15 | A rule whose budget renews every two minutes, not every 24 hours | Fail: accepted, and shown as a daily budget. Being fixed |
| CONTRACT-1 | The smart account's program is on testnet, with the hash in DEV 6.3 | Pass |
| CONTRACT-2 | The passkey verifier runs the program named in the kit's deployment record | Pass |
| CONTRACT-3 | The verifier for the gateway's key does too | Pass |
| CONTRACT-4 | The daily budget policy does too, and has no admin or upgrade function | Pass |
| CONTRACT-5 | The recipient policy runs the program named in DECISIONS.md, and has no admin or upgrade function | Pass. It was not built again from its source |
| CONTRACT-6 | The issuer of Circle's testnet USDC is an ordinary account, used only when `DEMO_MODE` is `false` | Pass |
| FINAL-TEST | `python3 demo.py --test` at the end, at `64b7a73` | Pass: 138 tests |
| FINAL-DEMO | `python3 demo.py --smart-account` at the end, at `64b7a73` | Pass, 57 seconds. An answer left open by an interrupted demonstration was paid once |
| EXTRA-1 | 31 requests with wrong, missing or odd JSON | Pass: 400 each time |
| EXTRA-2 | Very long tokens, and tokens with odd characters | Pass: 401 |
| EXTRA-3 | 22 unknown paths, wrong methods and path tricks | Pass: 404 or 405, and no file of the project |
| EXTRA-4 | The same question ten times at once from one wallet | Pass: three answered and paid once each, seven got 429 |
| EXTRA-5 | 45 or 90 questions at once from one wallet | Fail: the gateway stood still for everybody, for 14 to 30 seconds. The payments were right. Not fixed |
| EXTRA-6 | The gateway or the demonstration started twice on one port | Pass: a plain message, and nothing disturbed |
| EXTRA-7 | Two gateways started from one folder, on two ports | Fail: one answer was paid twice, in three tries out of three. Being fixed |
| EXTRA-8 | `.env` with Windows line endings, in a folder with a space in its name | Pass |
| EXTRA-9 | A folder with an Arabic name | Pass |
| EXTRA-10 | `.env` with a byte-order mark, or in UTF-16 | Fail: a setting on the first line is ignored without a word, or a traceback. Being fixed |
| EXTRA-11 | A system without the `python3-venv` package | Pass at `64b7a73`: a plain message. At `a315eb0` a traceback |
| EXTRA-12 | Ctrl+C in the first two seconds of the very first run | Fail: every later run stops until `.venv` is deleted by hand. Being fixed |
| EXTRA-13 | Python 3.9 | Fail: a traceback instead of "Python 3.11 or later is needed". Being fixed |
| EXTRA-14 | Python 3.11.15, 3.12.3 and 3.14.6, and Node 22.12.0 | Pass: the full demonstration with 3.11.15, only the automated tests with the other two, and only the build of the page with this Node |
| EXTRA-15 | `--prove-cap`, `--prove-cancelled` and `--cancel` before the first demonstration | Pass at `64b7a73`: a plain message. At `a315eb0` a traceback |
| EXTRA-16 | A mistyped `GATEWAY_SECRET` | Pass at `64b7a73`: the value is not shown. At `a315eb0` it was printed in full |
| EXTRA-17 | Wrong values in `.env`, such as `PORT=abc` | Fail: tracebacks, and one does not name the setting. Being fixed |
| EXTRA-18 | Three people ask for a throwaway test wallet at the same moment | Fail: two were told that Stellar cannot be reached. A second try signed them in without money and did not say so. Being fixed |
| EXTRA-19 | The gateway's account has no XLM left for fees | Fail: nothing was lost or paid twice, but customers waited 69 seconds and were told to check their own wallet. Not fixed |
| EXTRA-20 | A faulty server between us and Stellar: lost replies, silence, outages | Pass: seven answers, seven payments |
| EXTRA-21 | Stellar away before and during the demonstration | Pass: a plain message. The next run paid the open answer once |
| EXTRA-22 | An app that hangs up right after asking | Pass: one row, one payment |
| EXTRA-23 | A real grant that ran out | Pass: the cap reads 0, and the question gets 402 |
| EXTRA-24 | Another program on the port that does not speak HTTP | Fail: a traceback. Being fixed |
| EXTRA-25 | `http_proxy` is set, without an exception for localhost | Fail: "Something is already running", although nothing was. Being fixed |
| EXTRA-26 | Odd input on the page, and the width of a phone | Pass |
| EXTRA-27 | An AI company answers 200 with something that is not JSON | Fail: 500 instead of 502, and no failed row. Nothing was charged. Not fixed |
| EXTRA-28 | 103 paid rows of five gateways compared with Stellar, and their costs worked out again | Pass: no difference, except the double payments of EXTRA-7 |
| EXTRA-29 | The automated tests and the demonstration at the end, at `64b7a73` | Pass: 138 tests |
| EXTRA-30 | A computer clock that is two minutes slow | Fail: no payment succeeds, and the messages name other causes. With the right clock, the open answer was paid once. Being fixed |
| EXTRA-31 | The branch `main`, which a plain `git clone` gives | Pass: the demonstration finished. `main` has only Layer 1 until `layer2` is merged |

EXTRA-7 is the only failure in which somebody paid too much. These are the three answers that were paid twice:

| Request ID | First payment | Second payment |
|---|---|---|
| `req_cf6fed7e5a5ef049d84d20e6` | [9b109496…](https://stellar.expert/explorer/testnet/tx/9b1094966508cc51f5c87dd55e99f7fc3357c3568731e01eb27eb4766cf641fc) | [7f115897…](https://stellar.expert/explorer/testnet/tx/7f115897cf56144be212213919b17bfdcb292561bdca767fb73ce493e3f2572c) |
| `req_f4bae69e0f7adaa3f5d9fb1d` | [823dba04…](https://stellar.expert/explorer/testnet/tx/823dba0411c9f5d14eaddc2df253a95acebd9ec3e4d1510ce2942bd1fcb79f9b) | [066d59bc…](https://stellar.expert/explorer/testnet/tx/066d59bc343852811b5f227e5b0eef9cdce0858762ae499f8e86e8f4631cf01d) |
| `req_1f0302f2bb620b4dac7b8566` | [da068d4a…](https://stellar.expert/explorer/testnet/tx/da068d4aaa26cd9895719defdf55fc2644cf105bb335821d6a087267c4da65cc) | [c7108609…](https://stellar.expert/explorer/testnet/tx/c71086091d05625e86e7b68ab9c014aa361d554e6119afae4af6b7501deb7966) |
