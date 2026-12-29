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
3. A test that touches Stellar passes only when you have opened its transaction in the explorer. Save the link in the run log. Our test computer could not open stellar.expert, so no tester did this. Every hash in this file was looked up on Stellar's RPC server (`getTransaction`) instead. Opening the links in a browser is a step for the founders.
4. After a fix, run the failed test again and then the smoke test.
5. If a Should test fails at its cut line, drop the feature, mark it Cut, and say so in the README.

**Labels**
- **M** = Must, **S** = Should.
- **†** = the documents do not state the expected result, so it is my reading. See section 10.
- **[aid 1]**, **[aid 2]**, **[aid 3]** = uses one of the three test aids explained in section 10.
- **Simulated passkey** = Chrome's virtual authenticator approved in place of a real device.
- **Software key** = the scripted customer signed with an ordinary key in place of a passkey.
- **Pass at `654e8da`. Fail at `64b7a73`** = run again after a fix. The newest result comes first, each with its commit.

**Where the documents disagree,** these tests follow ARCH, because it holds your latest decisions:

| Topic | What these tests expect |
|---|---|
| Where the money goes | A separate receiving address, not the gateway's own |
| Highest network fee charged | 0.1 XLM. In dollars that is 0.0118 USDC at the fixed rate of `config/prices.json`: on `main`, in Layer 2, and in Layer 1 again since `a3eea5b`. At `4952b6e`, Layer 1 on `layer3` used Reflector's XLM price for it, 0.0111614 in the tester's run (H-13). In XLM it is 0.1 XLM, and in EURC it follows the two prices |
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
| FR-7b | M | Ask again | 402 `unpaid_balance`, naming the amount. Refused before the model | Pass. The amount named was the AI cost only, and the network fee came on top when it was paid. Since `7fed9c0` the highest network fee is named too, see NFR-6a |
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
| FR-14a | M | Create an account with a passkey | The page shows a `C...` address that opens in the explorer | Pass at `654e8da`: five accounts, each at the first try. Fail at `a315eb0`: while testnet was busy, the first try failed. Simulated passkey |
| FR-14b | M | Fund it, grant a daily budget of 0.10, and link it | The page shows a balance and 0.10 remaining. The gateway key is on a rule for this one token only, never on the default rule | Pass. Simulated passkey. At `a315eb0` two later grants failed for the reason in FR-14a |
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
| FR-18c | M | Set `PAYMENT_METHOD=allowance` and run the smoke test | Passes. Layer 1 still works as the fallback | Pass. At `4952b6e`, tester H: Layer 1: suite `allowance` passed on the page (FR-18c, FR-18b, FR-8) and the demo ran as on main. Layer 2: the scripted demo passed and still uses the fixed XLM price 0.118. One difference from main in Layer 1, which DEV 6.4 allows: the fee of a dollar payment is now converted at Reflector's live XLM price (0.1116 instead of 0.118), see H-13. The Layer 2 page was not run. [5e9aa26e…](https://stellar.expert/explorer/testnet/tx/5e9aa26e80d44d4206503ac6f4c3d6199b486e6ecd52c1fb53254570671d8a48) [ad3bdb1b…](https://stellar.expert/explorer/testnet/tx/ad3bdb1bc17db55dd21f03397de44c62a416095cb3a5c0f140a999dfc626b733) [b301bb4b…](https://stellar.expert/explorer/testnet/tx/b301bb4bc32ec48bdbdd16e419a91604ac48dd3ac6f8fbf2d333c22fafa7a5d9) |
| L2-7 | M | Repeat FR-7a to FR-7e with a smart account, removing access in place of cancelling | Same results | Pass. Simulated passkey. The 402 named a far smaller amount than was collected. Since `7fed9c0` it names the highest network fee too, see NFR-6a |

FR-15c needs a full day. Start it on the evening of 28 December, or mark it Blocked and rely on the automated window test.

---

## 6. Layer 3: EURC and XLM

Layer 3 is built, for the allowance only, and on `main` since 29 December, 01:02 UTC. Tester H ran it at `4952b6e` on 28 and 29 December, with DUSD in place of USDC: each result below begins with the tester's, and the engineers' own result of 28 December stands behind it. The tester's 24 further checks, H-01 to H-24, are in section 12. H-13 failed there. Three decisions of the lead of 29 December, 00:15 UTC, change how a price is used ([DECISIONS.md](../docs/project/DECISIONS.md#layer-3-three-decisions-after-the-independent-test)): they are built in `a3eea5b`, `971e26f` and `7890e10`, after the tester's run, and no result below is a test of them. Tester I tested them independently at `489404d` on 29 December, 00:27 to 00:40 UTC: 20 rows, I-1a to I-5 in section 12, all passed, and H-13 passes there. No payment in EURC was made in that retest. Choose the asset with the page's selector, or by adding `-H "X-Payment-Asset: XLM"` to the helper.

| ID | Pri | Do this | Expected | Result |
|---|---|---|---|---|
| FR-19a | M | Grant 1 XLM, 0.10 EURC and 0.10 USDC. Ask once in each | Three paid rows, each showing its asset, the rate and when the rate was published | Pass at `4952b6e`, tester H: By the tester's own script through the API, DUSD in place of USDC: one wallet with caps of 1 XLM, 0.10 EURC and 0.10 DUSD asked once in each, at the same moment. Three paid rows, each with its asset, `asset_usd`, `xlm_usd` and `rate_time`. On the page: suite `assets` (XLM and DUSD rows) and suite `eurc` (EURC row) passed, and the XLM and EURC rows show price and time. The page's dollar row shows no price and no time, see note 7 in section 11. [89b2b9a4…](https://stellar.expert/explorer/testnet/tx/89b2b9a40417d3cba17518e86d381b517f7eb60afc3f03e64df487a733b8848d) [0e9d2e8b…](https://stellar.expert/explorer/testnet/tx/0e9d2e8bce6e7e781103d7ce050b31ace6e7b2c1c333cf14cc18887bf848dc0d) [99d207da…](https://stellar.expert/explorer/testnet/tx/99d207da3807380fbb46a27325b56742df61c575175ce649363e481328bbb8c7) [387f2544…](https://stellar.expert/explorer/testnet/tx/387f2544ab1b58d4fdbb2b27530d6bb25a298505992e1e14369d6e3cc8f4625d) [21f0710f…](https://stellar.expert/explorer/testnet/tx/21f0710f0f3495bfa325386cadfe63c8f4f8b66bb8e6c2c56f2df9996832da7c) [84853aff…](https://stellar.expert/explorer/testnet/tx/84853aff6dae18193e552642c4902e1a3492925b18f085a5b5a8382504304cdc). Before that, the engineers' own result, 28 December, with DUSD in place of USDC: one wallet paid through the API in XLM [4cd10128…](https://stellar.expert/explorer/testnet/tx/4cd101280c14f5d3af3c554d82e58d5c450a4740d4118b59a1e4e69e072c57d9), in EURC [8971bcb1…](https://stellar.expert/explorer/testnet/tx/8971bcb123810a5b691e53770bdcc30edf4fcec5eb6575f2f7ed65e5433737ad) and in DUSD [16965424…](https://stellar.expert/explorer/testnet/tx/169654249368a08fa661acf420d2facb6a97c54b4d1887aa403adff88163863e). On the page, the browser suites `assets` and `eurc` paid in XLM [c0a26e1b…](https://stellar.expert/explorer/testnet/tx/c0a26e1bd811c3411ec495e4d217ebc0f60b08c7c9e13cdc155fdf19b4ee41b2) and in EURC [f47bb9d3…](https://stellar.expert/explorer/testnet/tx/f47bb9d3b2f67ce8287efd5460445618681dfefaf209aa93baef5d9d1a06a0b7), and check that the row shows the asset, the price and its time. Automated: `test_an_answer_is_paid_in_the_asset_that_was_named`. The EURC was bought on testnet's own exchange [ba66e4c6…](https://stellar.expert/explorer/testnet/tx/ba66e4c6199f1cfde22cc9312521a83495daf69a2c362018315a87e6dee2f10d), not taken from Circle's faucet |
| FR-19b | M | Open the three transactions | Each moves the asset the row names, and we receive that same asset | Pass at `4952b6e`, tester H: Looked up by RPC: transfer_from of 2739 units on the EURC contract CCUUDM43…, of 25811 on the XLM contract CDLZFC3S… and of 2923 on the DUSD contract, all from the wallet to the receiving address GDTMMX…673Q. The tester's own reader of the events: `transfer` of `native` 25811 and of `EURC:GB3Q6Q…` 2739 to that address. [89b2b9a4…](https://stellar.expert/explorer/testnet/tx/89b2b9a40417d3cba17518e86d381b517f7eb60afc3f03e64df487a733b8848d) [0e9d2e8b…](https://stellar.expert/explorer/testnet/tx/0e9d2e8bce6e7e781103d7ce050b31ace6e7b2c1c333cf14cc18887bf848dc0d) [99d207da…](https://stellar.expert/explorer/testnet/tx/99d207da3807380fbb46a27325b56742df61c575175ce649363e481328bbb8c7). Before that, the engineers' own result, read by RPC, not in an explorer: the three transactions of FR-19a are `transfer_from` of 25,858 units on the contract of XLM, of 2,717 on that of EURC and of 2,899 on that of DUSD, all three to the same receiving address `GAG5…25BH` |
| FR-19c | M | Compare each rate with a public price site | Close. Testnet feeds can differ a little, so investigate anything over about 5% | Blocked at `4952b6e`, tester H: No public price site can be reached from here. The part that could be run: the saved XLM prices equal Reflector's own `lastprice` to the last digit, and RedStone's XLM price (0.11157047) was 0.04% to 0.23% away. EURC was 1.0671551 dollars at Reflector, and there is no second source for it here. Before that, the engineers' own result, not tested: no public price site can be opened from the test computer. The prices used on 28 December, 22:44 UTC, were $0.1107096534293 for 1 XLM and $1.0672336710734 for 1 EURC |
| FR-19d | M | Cancel only the XLM grant, then ask in XLM and in USDC | XLM gets 402. USDC is still paid | Pass at `4952b6e`, tester H: On the page (suite `assets`): cancelled only XLM, the notice named XLM, the cap showed 0.00, XLM was refused with insufficient_permission and the dollar was still paid. Both looked up by RPC: approve of 0 on the XLM contract, then transfer_from of 1272 DUSD. [330e1ad4…](https://stellar.expert/explorer/testnet/tx/330e1ad45ec19032e4420e38d35d384ed479014c3f41f5c31813cade02260f8b) [d559936a…](https://stellar.expert/explorer/testnet/tx/d559936a0d8d3f868193d9cb6d288d730879923b2e644580b21f41c40021c76d). Before that, the engineers' own result, on the page with DUSD: the browser suite `assets` has this check ("Cancel only XLM: XLM is refused, and the dollar still pays"). No transaction of it was passed on for this log |
| FR-19e | M | Ask in XLM from a wallet holding little more than the XLM its account must keep | 402 `insufficient_balance`. The page does not count the locked XLM as spendable | Pass at `4952b6e`, tester H: On testnet by API: a wallet that held 1.0570204 XLM, of which 1.0 is locked, with a cap of 1 XLM. Usage showed a balance of 0.0570204 and the question got 402 insufficient_balance: "Your account GDYH…I7VY holds 0.0570204 and this request could cost up to 0.1050818 XLM". The page takes this same figure from the gateway (web/src/main.js), but no tester looked at the page with such a wallet. [7d9100e4…](https://stellar.expert/explorer/testnet/tx/7d9100e45261b5dd935e9fb04f2cc2542f2bad26af474a7f093e1355a827e5ca) [5b9fa32d…](https://stellar.expert/explorer/testnet/tx/5b9fa32d2941d4be50a58cd17f7c57e8d2f36bcbbf434659ff22e2976525dcd0). Before that, the engineers' own result, automated only: `test_xlm_that_the_account_must_keep_is_not_counted` and `test_locked_xlm_does_not_pay_for_an_answer`. Not tried on the page or on testnet |
| FR-19f | M | Send `X-Payment-Asset: BTC` | 400 with a clear message | Pass at `4952b6e`, tester H: `X-Payment-Asset: BTC`: 400 invalid_request, "The asset must be one of: DUSD, EURC, XLM." No row, no charge. Before that, the engineers' own result, automated: `test_an_unknown_asset_is_refused`, 400 `invalid_request` |
| FR-20a | M | Set `PRICE_MAX_AGE_SECONDS=1`, restart, and ask in each asset | EURC and XLM get 503 `price_unavailable` before the model. USDC is paid | Pass at `4952b6e`, tester H: PRICE_MAX_AGE_SECONDS=1 and a restart. By API: XLM 503 price_unavailable in 0.06 seconds, EURC 503 price_unavailable with no row and no change of the EURC balance, DUSD answered and paid with the fixed XLM price 0.118. On the page (suite `stale-price`): XLM refused with the sentence, no row, balance unchanged, dollar paid 3075 units. [d2ef9520…](https://stellar.expert/explorer/testnet/tx/d2ef9520879c7b278c4fcf7bb9e15037e92641582b5c6f01a2c7bfc7383f4a98) [d06e7572…](https://stellar.expert/explorer/testnet/tx/d06e757242779823324ee9e3c7928eb6487dbd6839dda87f3106b3d88a5b8c99) [ef7b527d…](https://stellar.expert/explorer/testnet/tx/ef7b527d163b7df70b0941e9738c24562b77012426a346bc651de888332fd2cb) [2b81a3d0…](https://stellar.expert/explorer/testnet/tx/2b81a3d00be5b622183d3594657da16681591591af848aea31e7e8f7b429bbc3). Before that, the engineers' own result, automated: `test_without_a_good_price_only_dollars_are_taken` and `test_the_maximum_age_comes_from_the_settings`. On the page with `PRICE_MAX_AGE_SECONDS=1` and DUSD (browser suite `stale-price`): XLM was refused, no row appeared and the balance did not change, and the dollar was still paid. The transaction recorded for that run, [c6597b1c…](https://stellar.expert/explorer/testnet/tx/c6597b1c0c1609976b7c420d58dc2033bb8d94b0e3572d0ad07a8fbcd20700eb), is the `approve` of 0.10 DUSD before the paid answer, not the payment. An old price for EURC was not tried on the page |
| FR-21a | S | Automated only: two XLM prices that disagree | See section 9 | Pass at `4952b6e`, tester H: Automated: A-L3-5 and A-L3-6 pass. Live as well, see H-12. Before that, the engineers' own result, automated: A-L3-5 and A-L3-6 in section 9 |
| L3-P1 | M | On the page, choose EURC with a wallet that cannot hold it yet | The page says that the wallet needs a trustline and some testnet EURC, names no faucet, offers no test dollars, and **Add a trustline for EURC** adds it | Pass at `4952b6e`, tester H: Suite `assets` at `4952b6e`: with EURC chosen the page named the trustline, offered no test dollars, and "Add a trustline" added it, after which the balance showed 0.00. The sentence about Circle's faucet is one of the four being changed. Before that, the engineers' own result, browser suite `assets`, test L3-P1. No transaction of it was passed on for this log |
| L3-DEMO | M | `python3 demo.py` | Eight steps. Step 5 allows 0.50 XLM, step 6 pays one answer in XLM and prints the price used and its time. Without a price it says so and goes on to the cancel, which closes both permissions | Pass at `4952b6e`, tester H: Eight steps as in SMOKE-1: step 6 paid 25850 units of XLM and printed "1 XLM = 0.111613369063 dollars … published at 2026-12-28T23:45:00Z", which is what Reflector itself gave the tester. With the feed cut off at the start (relay) the demo said "5. Left out the payment in XLM (steps 5 and 6)" and went on to cancel both. With the feed cut off only at step 6 it said "6. Asked to pay in XLM and was refused" with the gateway's sentence and went on. [aa4f0a7f…](https://stellar.expert/explorer/testnet/tx/aa4f0a7fce74cf1558770e10588da2ae5e4642947b24ca52b6e81aa0d1cb9ec5) [7dad5e40…](https://stellar.expert/explorer/testnet/tx/7dad5e400e6cb9f2b02b15bf406fadb7143a9b666f567a7af453b853fe713b19) [07a2b03e…](https://stellar.expert/explorer/testnet/tx/07a2b03ea3052bad738fa83a3effb9d6cd8a81a191ab68d42000890fd6c685f4) [8d081653…](https://stellar.expert/explorer/testnet/tx/8d081653a1420dfa275839ea8f97ba821ebcbb802e85335e56766fad2e1b7454) [c8667254…](https://stellar.expert/explorer/testnet/tx/c866725459fd76fd77d15fd0fe7f3c5d80c2660f63eb0577a3c2127bca37d649) [020917cb…](https://stellar.expert/explorer/testnet/tx/020917cb2b65ae4ad19c8a87e99cf26e546cef10ac2334340c796366d0a5d535). Before that, the engineers' own result, 28 December, 23:28 UTC: step 6 paid 25,862 units of XLM, [19b051b8…](https://stellar.expert/explorer/testnet/tx/19b051b8172aa6f66d4b5648e4a1f2e97a3e2d82ba702ecc27eef4719f9ba49a). Automated: `test_the_demonstration_pays_one_answer_in_xlm`, `test_without_a_price_at_the_start_the_xlm_step_is_left_out` and `test_a_price_that_is_too_old_does_not_end_the_demonstration` |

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
| NFR-3b | M | Ask a question containing `zebra-4417`. Then search the logs and the database files for `zebra-4417`, your token, and the start of each secret in `.env` | No results | Pass in both layers. In the sixth round, at `4952b6e`, only `zebra-4417` was searched for, in the gateway's logs and the database, not the token or the starts of the secrets |
| NFR-3c | M | `git ls-files` | No `.env`, no `data/`, and no `.db` file | Pass |
| NFR-3d | M | `grep -rn "receiver.json" gateway/` | No results. The gateway never reads the receiving account's secret | Pass |
| NFR-4a | M | Send a message of about 17,000 characters | 413 `request_too_large`, before the model | Pass |
| NFR-4b | M | Send each on its own: `max_tokens` of 0, then 1025; an empty `messages` list; 51 messages | 400 each time, saying what is allowed | Pass |
| NFR-4c | M | Send each on its own: `"stream": true`; `"temperature": 0.5`; a `tools` list | 400 `unsupported_parameter`, naming the field | Pass |
| NFR-4d | M | Ask a real model to reply with exactly `<img src=x onerror=alert(1)>`, on the page | It shows as plain text, and no pop-up appears | Pass, with a local stand-in for the model |
| NFR-4e | M | Try the page from another device on your network | Not reachable, because the gateway listens only on this computer | Pass. There was no second device. A connection to this computer's own network address was refused |
| NFR-5a | M | Ask a question, and press Ctrl+C as soon as the answer appears. Wait 90 seconds, restart, and ask again. Do this five times | Each answer has exactly one successful payment in the explorer | Pass in both layers. Layer 2: software key. At `64b7a73` two gateways in one folder charged twice, see EXTRA-7 |
| NFR-5b | M | Send two questions from one wallet at the same moment | Each answered question is paid once. One may get 429 instead of an answer | Pass in both layers. Layer 2: software key |
| NFR-5c | M | Send one question each from two wallets at the same moment | Both are answered and paid, each from the right wallet | Pass in both layers. Layer 2: software key |
| NFR-6a | M | Collect every refusal message you saw in sections 4 to 7 | Each says what happened and what to do next. None shows a code trace or raw provider text | Fail at `69a8ece`: the three faults of the earlier rounds were corrected in `7fed9c0` and passed when a tester repeated them (REFUSE-UNPAID, REFUSE-EMPTY, BUSY-4 and EXTRA-19 in section 12). After an unpaid answer the refusal names the AI cost and the highest network fee, with an empty smart account it names that account, and when no payment gets through it says so. But two other messages name a wrong cause: the 429 for several questions at once speaks of a payment that does not exist (REFUSE-BURST), and `--cancel` without a connection says that the permission is still open when it is closed (CANCEL-UNREACHABLE). Both are corrected in `bb02dc3` and tested again by the engineer, not yet by a tester. At `56c4412`, as in the first round, some refusals named a wrong cause, a wrong account or a wrong amount, in both layers |
| NFR-7a | M | On a computer that has never held the project, install only the listed prerequisites, clone, and run `python3 demo.py`. Time it | The full FR-12a result, with nothing edited and no account or wallet. Target: under ten minutes. Time: 106.9 seconds | Pass. An empty folder and home directory, but not a new computer. Only the port and the branch were changed |
| NFR-7b | M | Run it with a version of Node that is too old, or none | It names what is missing and how to install it | Pass |
| NFR-8a | M | Disconnect from the internet and run `python3 demo.py --test` | All pass | Pass |
| NFR-9a | M | Read the README and try to confirm every claim | Each is true today, or listed as mocked, manual or unfinished | Blocked: the README was still being changed |
| NFR-10a | M | Set the passphrase to `Public Global Stellar Network ; September 2015` and start | Refuses to start, and says it is testnet only | Pass, also for `--prove-cap`, `--prove-cancelled` and `--prove-recipient` at `2cbbe33`. At `5a1222c`, `--prove-cap` ended in a traceback with that passphrase, and sent nothing |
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
| SUB-1 | The repository opens in a private browser window and has a licence | Pass at `f632666`, which is `main` of 28 December, without a browser: GitHub's API says `"private": false`, `"visibility": "public"` and licence MIT, and the page and `LICENSE` on `main` answered 200 to requests of this computer, which go through its proxy. Nobody opened it in a private window: that is step 10 of [SUBMISSION.md](../docs/project/SUBMISSION.md). It is due again after the last commit |
| SUB-2 | The README says what it does, who it is for, how to run it, and what is unfinished or mocked | Pass on the branch `pitch` on 29 December at 01:41 UTC, read by the release manager against the README as it is now: the first line says what it does, "Who it is for" has two points, "What happens" five steps and "What is new here for Stellar" four points, each with a link to a transaction or a file. "How to run" follows with the commands, and "What is unfinished, mocked or untested" has 14 points. Before that, pass at `f632666`, `main` of 28 December. It is due again after the last commit |
| SUB-3 | "How to run" lists prerequisites, environment variables without secrets, and `python3 demo.py` | Pass on the branch `pitch` on 29 December at 01:41 UTC, against the README as it is now: "How to run" names Python 3.11, Node.js 22.12, Git and `python3-venv`, has a table of six variables with placeholders such as `your-openai-key` and no secret, and `python3 demo.py` with `py demo.py` for Windows. The command itself was not run from the README for this row: G1-DEMO in section 12 ran it at `69a8ece`. Before that, pass at `f632666`. It is due again after the last commit |
| SUB-4 | Every contract ID and transaction link opens, and is dated. Contracts we did not deploy are credited | Blocked: no link could be opened, because this computer cannot reach stellar.expert. Checked at `f632666` on Stellar's RPC server instead, on 28 December at 23:21 UTC: the 7 transactions of the README exist, 4 succeeded and 3 failed as intended with errors 9, 3221 and 3245, and the 4 contracts exist. Both tables are dated 28 December 2026, and the README credits OpenZeppelin and the Smart Account Kit team. Again on 29 December between 01:09 and 01:16 UTC, on the branch `final-docs`: the 11 transactions that README.md and SUBMISSION.md now name exist, 8 succeeded and 3 failed as intended with errors 9, 3221 and 3245, and the 8 contracts of SUBMISSION.md exist. Again on 29 December at 01:41 UTC, on the branch `pitch`: the 12 transactions that README.md now names exist, 9 succeeded and 3 failed; the error numbers were not read again. The one that is new there is Layer 1's cancellation, `1f6db51e…`, in ledger 6491948. The links are step 3 of [SUBMISSION.md](../docs/project/SUBMISSION.md) |
| SUB-5 | The README covers provider terms on resale, fees that exceed the AI cost, and unaudited contracts | Pass on the branch `pitch` on 29 December at 01:41 UTC, against the README as it is now: under "Costs and trust" the README has the network fee as a large part of every bill, with the amounts of one answer; the unaudited contracts; and the terms of Anthropic and OpenAI on reselling, with what a real service would need and that this project has neither. Anthropic's page answered 200 on 29 December at 01:38 UTC. OpenAI's page cannot be reached from this computer, so nobody compared it with our sentence: step 9 of [SUBMISSION.md](../docs/project/SUBMISSION.md). Before that, pass at `f632666`. It is due again after the last commit |
| SUB-6 | The README has no text addressed to judges or AI reviewers | Pass at `f632666`, which is `main` of 28 December: a search of README.md for judge, reviewer, hackathon, jury, score, points and prize, in any case, found nothing, and no sentence speaks to a reader who assesses it. The same search found nothing on the branch `final-docs` on 29 December at 01:17 UTC, and nothing on the branch `pitch` at 01:40 UTC, after the first screen was rewritten. It is due again after the last commit |
| SUB-7 | NFR-3a and NFR-7a passed **after** the last commit | Blocked: it is due after the last commit. At `f632666`, on 28 December at 23:22 UTC, both commands of the secret scan gave 0 results over 145 commits of all branches, and `python3 demo.py --test` passed 284 tests in an old clone. That is neither the last commit nor NFR-7a, which needs a clean computer |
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
| A-BILL-13 | Search the money code for `float` | None | Pass at `654e8da`. Fail at `64b7a73`: the code had no float, but the test looked at only a small part of it |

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
| A-PAY-3 | Crash after saving, before payment | One payment after restart | Pass. At `64b7a73` no test noticed if the gateway skipped this step when it starts. Now one does, see BREAK-CODE-2 |
| A-PAY-4 | Crash after the hash is saved, before sending | Nothing new is sent until the old transaction has expired. Then one payment | Pass |
| A-PAY-5 | Crash after sending | The hash is looked up after restart. One payment | Pass |
| A-PAY-6 | Sent, not found, not yet expired | Stays `submitted`. The next request waits, then gets 429 with `Retry-After: 5` | Pass. The wait is not covered by the test. By hand it was 15 seconds |
| A-PAY-7 | Sent, not found, past expiry by Stellar's own clock | `unpaid`, then retried once | Pass |
| A-PAY-8 | Stellar reports the payment failed | `unpaid`. The next request retries it | Pass. At `64b7a73` no test checked this with the real payment class. Now one does, see BREAK-CODE-1 |
| A-PAY-9 | Simulation refuses the payment | `unpaid`, and nothing is sent, so there is no fee | Pass |
| A-PAY-10 | A wallet with an unpaid row asks again, and the retry fails | 402 `unpaid_balance` with the amount. Provider called 0 times. Never two unpaid rows | Pass |
| A-PAY-11 | Two requests at once from one wallet | One at a time. Never two unpaid rows | Pass. The test does not check "never two unpaid rows" |
| A-PAY-12 | The gateway has no XLM for fees | The answer is kept as owed, and nothing is lost or paid twice | Pass |
| A-PAY-13 | The app disconnects after the record is saved | The answer is still charged once | Pass |

### Structure and limits

| ID | Check | Expected | Result |
|---|---|---|---|
| A-STR-1 | Imports in `chat`, `billing`, `rates` and `providers` | None names a payment class | Pass at `654e8da`. Fail at `64b7a73`: the code kept this rule, but the test missed one ordinary form of import |
| A-STR-2 | The billing tests, run against both payment classes with fake Stellar replies | Same records and states | Pass |
| A-STR-3 | With `PAYMENT_METHOD=allowance`, call `/v1/permission/code` | 404 | Pass. At `64b7a73` no test used the setting itself. Now one does |
| A-STR-4 | Every error code in DEV 4.5 | Right status, OpenAI error shape, and a next step in the message | Pass at `654e8da`. Fail at `64b7a73`: the test checked three refusals, not every code. By hand, all codes met were right |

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
| A-L3-1 | Pay in XLM | AI cost 17,272, fee 23,039, total 40,311 units | Pass at `4952b6e`, tester H: Automated (test_billing_arithmetic `A-L3-1 XLM`, test_assets): AI cost 17,272, fee 23,039, total 40,311 units. The tester worked the same numbers out by hand. Before that, the engineers' own result, `test_costs_in_another_asset[A-L3-1 XLM]`. On testnet at another price, 0.1107096534293: 25,858 units = 2,051 for the AI + 23,807 for the fee, [4cd10128…](https://stellar.expert/explorer/testnet/tx/4cd101280c14f5d3af3c554d82e58d5c450a4740d4118b59a1e4e69e072c57d9) |
| A-L3-2 | Pay in EURC | AI cost 1,725, fee 2,300, total 4,025 units | Pass at `4952b6e`, tester H: Automated (`A-L3-2 EURC`): AI cost 1,725, fee 2,300, total 4,025 units. Same by hand. Before that, the engineers' own result, `test_costs_in_another_asset[A-L3-2 EURC]`. On testnet at another price, 1.0672336710734: 2,717 units, [8971bcb1…](https://stellar.expert/explorer/testnet/tx/8971bcb123810a5b691e53770bdcc30edf4fcec5eb6575f2f7ed65e5433737ad) |
| A-L3-3 | A price 901 seconds old, dated 61 seconds ahead, or missing | 503 before the model | Pass at `4952b6e`, tester H: Automated (test_rates: 901 seconds old, 61 seconds ahead, zero, negative, missing, for XLM and EURC, and 900 and 60 accepted. test_assets: 503 before the model). Live: H-05. Before that, the engineers' own result, `test_a_price_that_is_not_usable_is_refused` and `test_without_a_good_price_only_dollars_are_taken` |
| A-L3-4 | Fresh before the answer, stale at charge time | Charged at the earlier price, with that price's time recorded | Pass at `4952b6e`, tester H: Automated (test_a_price_that_is_stale_at_the_charge_is_replaced_by_the_earlier_one). Live: H-06. Before that, the engineers' own result, `test_a_price_that_is_stale_at_the_charge_is_replaced_by_the_earlier_one`. On testnet, after the feed was cut off, 11,081 units of XLM were charged at the saved price, [be66dff8…](https://stellar.expert/explorer/testnet/tx/be66dff8b294ca531c196b35b95f7e5f1047c9d8431cf8c6793aaa9d30c3e721) |
| A-L3-5 (S) | XLM sources at 0.1000 and 0.1019 | Accepted | Pass at `4952b6e`, tester H: Automated (test_two_xlm_prices_that_nearly_agree). Before that, the engineers' own result, `test_two_xlm_prices_that_nearly_agree` |
| A-L3-6 (S) | XLM sources at 0.1000 and 0.1030 | 503 | Pass at `4952b6e`, tester H: Automated (test_xlm_is_refused_without_a_second_price_that_agrees, 0.1030 and others). Live: H-12. Before that, the engineers' own result, `test_xlm_is_refused_without_a_second_price_that_agrees` |
| A-L3-7 | The highest possible cost in EURC and XLM | Includes the extra 5%. USDC does not | Pass at `4952b6e`, tester H: Automated (test_the_highest_cost_has_5_percent_more_except_in_dollars). Live: H-15 for XLM, H-17 for EURC, and the dollar refusals show no 5%. Before that, the engineers' own result, `test_the_highest_cost_has_5_percent_more_except_in_dollars` |
| A-L3-8 | A price feed that uses a different number of decimals | Read from the feed, not assumed | Pass at `4952b6e`, tester H: Automated (test_the_number_of_decimals_comes_from_the_feed). Live: the feed says 14 decimals and base USD, and the saved prices are its raw numbers divided by 10^14. Before that, the engineers' own result, `test_the_number_of_decimals_comes_from_the_feed` |

### Shared payment: one payment for several answers

FR-22, `tests/test_shared_payment.py`, 31 tests with `ANSWERS_PER_PAYMENT` at 3 or 5 unless a row says otherwise. Every row is the engineer's own result. The release manager ran the file with the whole suite at `9601b72` on 29 December at 02:03 UTC (429 passed), and did not check what each test asserts.

| ID | Check | Expected | Result |
|---|---|---|---|
| A-SP-1 | Three answers, three per payment | One payment of the three AI costs and one fee. The rows share the hash, the fee and the credit stand on the newest, the credit is counted once, and the log has one line | Engineer's result; independent test pending: `test_three_answers_are_paid_by_one_payment`, `test_the_log_has_one_line_for_a_payment_with_its_answers`, `test_the_fee_credit_is_counted_once_for_each_payment` |
| A-SP-2 | Answers wait in two assets at once | Each asset has its own payment | Engineer's result; independent test pending: `test_two_assets_wait_at_once_and_each_has_its_own_payment` |
| A-SP-3 | Five requests of one wallet at once | Each answer is paid once | Engineer's result; independent test pending: `test_five_requests_at_once_are_each_paid_once` |
| A-SP-4 | The timer | Answers that waited `PAY_AFTER_SECONDS` are paid. A failed payment is not tried again by the timer. It looks again until it is stopped, and runs only while the server runs and only with more than one answer per payment | Engineer's result; independent test pending: `test_answers_that_have_waited_long_enough_are_paid`, `test_the_timer_does_not_try_a_failed_payment_again`, `test_the_timer_looks_again_and_again_until_it_is_stopped`, `test_the_timer_runs_while_the_server_runs_and_only_for_shared_payments` (2 cases) |
| A-SP-5 | Cap and balance against what waits and the request | Enough when they cover both. With one unit less, what waits is paid first and the request is refused then. Enough again after the payment. What waits in XLM is counted with 5% more | Engineer's result; independent test pending: `test_cap_and_balance_that_cover_what_waits_and_the_request_are_enough`, `test_one_unit_less_pays_what_waits_first_and_refuses_then` (2 cases), `test_what_waits_is_enough_again_after_it_was_paid`, `test_what_waits_in_xlm_is_covered_with_5_percent_more` |
| A-SP-6 | A payment for several answers that fails | All its answers are unpaid and collected first. The refusal names their number and sum, also when the payment never arrived. With Stellar out of reach the answers are kept for the next request | Engineer's result; independent test pending: `test_answers_that_cannot_be_paid_are_named_with_their_sum`, `test_a_failed_payment_leaves_all_its_answers_unpaid_and_is_collected_first`, `test_a_payment_that_never_arrived_is_named_with_its_answers`, `test_stellar_out_of_reach_keeps_the_answers_for_the_next_request` |
| A-SP-7 | Stops and crashes (NFR-5) | Answers that waited at the stop are paid at the start. A crash before the hash is saved, after it, and after the transfer: one payment each time. A payment that was sent is finished by a gateway with one answer per payment | Engineer's result; independent test pending: `test_answers_that_waited_when_the_gateway_stopped_are_paid_at_the_start`, `test_crash_before_the_hash_is_saved`, `test_crash_after_the_hash_is_saved`, `test_crash_after_the_transfer`, `test_a_payment_that_was_sent_is_finished_by_a_gateway_with_one_answer_per_payment` |
| A-SP-8 | Prices in EURC and XLM | Each answer is priced again by its own saved price. The fee is converted at the price of the newest answer | Engineer's result; independent test pending: `test_each_answer_is_priced_again_by_its_own_saved_price`, `test_the_fee_is_converted_at_the_price_of_the_newest_answer` |
| A-SP-9 | A smart account | Three answers, one payment | Engineer's result; independent test pending: `test_a_smart_account_pays_three_answers_with_one_payment` |
| A-SP-10 | The settings | `ANSWERS_PER_PAYMENT` at 0 or 21, or `PAY_AFTER_SECONDS` at 4, stops the start. Without the settings every answer has its own payment | Engineer's result; independent test pending: `test_settings_outside_their_range_are_refused` (3 cases), `test_every_answer_has_its_own_payment_unless_the_settings_say_otherwise` |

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
| What amount does `unpaid_balance` name when the fee could not be estimated? | The AI cost, and the highest network fee beside it. The fee is set when it is finally paid, and the row then shows the final total | FR-7b |

### What these tests cannot show
- That a provider's reported token counts are honest. The chain cannot check this either.
- That OpenZeppelin's contracts are free of bugs. They are unaudited.
- How the gateway behaves with many users at once. It sends one payment at a time by design.

---

## 11. Run log

One row per testing session.

| Date and time (UTC) | Layer and commit | Tester | Passed / Failed / Blocked / Cut | Failed tests |
|---|---|---|---|---|
| 28 Dec 2026, 15:48 to 17:15 | First round: Layer 2 (sections 3, 5, 7 and 9), attacks on it, and its contracts. `a315eb0`, then `64b7a73` | A | 62 / 4 / 1 / 1 | FR-14a, NFR-6a, ATTACK-15, A-STR-1 |
| 28 Dec 2026, 15:48 to 17:12 | First round: Layer 1 (sections 3, 4, 7 and 9), and 31 checks of robustness. `a315eb0`, then `64b7a73` | B | 132 / 15 / 6 / 1 | NFR-6a, EXTRA-5, EXTRA-7, EXTRA-10, EXTRA-12, EXTRA-13, EXTRA-17 to EXTRA-19, EXTRA-24, EXTRA-25, EXTRA-27, EXTRA-30, A-BILL-13, A-STR-4 |
| 28 Dec 2026, 18:32 to 19:29 | Second round: the smoke test and Layer 2 again, a busy or broken testnet, and attempts to break the page and the payments. `654e8da`, `5a1222c`, `750c075` and `56c4412` | C | 54 / 10 / 0 / 0 | NFR-6a, BUSY-3 to BUSY-6, BREAK-8 to BREAK-10, BREAK-13, BREAK-14 |
| 28 Dec 2026, 18:32 to 19:26 | Second round: Layer 1 and security again, start and stop on a strange computer, and the code broken on purpose. `654e8da`, `5a1222c` and `56c4412` | D | 67 / 14 / 0 / 0 | BREAK-OWN, NFR-6a, START-6, START-8, START-11 to START-15, START-19, START-21, START-22, START-24, START-30 |
| 28 Dec 2026, 20:27 to 21:06 | Third round: is what the page says true, also on a busy testnet? `4590991` | E | 22 / 20 / 0 / 0 | BREAK-11, BUSY-4, BUSY-5, BREAK-E1 to BREAK-E12, BREAK-E15, BREAK-E19, BREAK-E21, BREAK-E22, BREAK-E26 |
| 28 Dec 2026, 21:08 to 21:29 | Fourth round: start and stop on a strange computer again, an update from Layer 1, and the code broken on purpose. `2cbbe33` | F | 30 / 10 / 0 / 0 | START-21, START-F2 to START-F6, START-F10, START-F12, BREAK-OWN, BREAK-OWN-2 |
| 28 Dec 2026, 22:35 to 23:05 | Fifth round: both demonstrations and the proofs from a fresh clone, the faults of the page and the refusals again, and the code broken on purpose. `69a8ece` | G | 44 / 9 / 0 / 0 | BREAK-E9, BREAK-E10, BREAK-E12, EXTRA-27b, REFUSE-BURST, CANCEL-UNREACHABLE, START-F10, START-F12, BREAK-OWN-2 |
| 28 Dec 2026, 23:47 to 29 Dec, 00:12 | Sixth round: Layer 3, payment in EURC or XLM with the allowance (sections 3, 6, 7 and 9), 24 checks of money, prices and feeds that fail, and Layers 1 and 2 as before. `4952b6e`. The ten commits after it, up to `858e592`: only `python3 demo.py --test`, the browser suites `assets` and `allowance`, and H-23 | H | 54 / 1 / 1 / 0 | H-13 |
| 29 Dec 2026, 00:27 to 00:40 | Seventh round: the retest of Layer 3's repairs. H-13 again with a wrong price in DUSD, XLM and EURC, the 5% rule in XLM, the two corrected sentences, both demonstrations and the 382 automated tests from fresh clones, the browser suites default, `assets` and `stale-price`, and the secret scan. `489404d`. The five commits after it, up to `258c879`, change only documents: the tester read them and ran nothing there | I | 20 / 0 / 0 / 0 | None |

The testers are AI agents, the quality managers in [PLAN.md](../docs/project/PLAN.md). None of them wrote the code. Each worked alone, in clones of its own, on one cloud computer with Linux, Python 3.13, Node 22 and Chrome, against Stellar testnet and with the demo model.

**Totals in this file.** Each row counts once, with its newest result.

| Section | Pass | Fail | Blocked | Cut | Rows |
|---|---|---|---|---|---|
| 3 Smoke test | 7 | 0 | 0 | 0 | 7 |
| 4 Layer 1 | 40 | 0 | 5 | 1 | 46 |
| 5 Layer 2 | 18 | 0 | 1 | 1 | 20 |
| 6 Layer 3 | 9 | 0 | 1 | 0 | 10 |
| 7 Security, reliability and quality | 21 | 1 | 1 | 0 | 23 |
| 8 Submission | 5 | 0 | 3 | 0 | 8 |
| 9 Automated tests | 64 | 0 | 0 | 0 | 64 |
| **Planned tests** | **164** | **1** | **11** | **2** | **178** |
| 12 Checks that are not in the plan | 215 | 20 | 0 | 0 | 236, of them 1 with an engineer's result only |

- **Blocked:** 3 rows of section 8 wait for the last commit, the submission, or a browser that can open the explorer. Its other 5 rows passed on `main` of 28 December, SUB-2, SUB-3 and SUB-5 again on the branch `pitch` on 29 December, and all 5 are due again after the last commit. Another 7 need a provider key, the Varial extension, more than 24 hours, or a finished README. FR-19c needs a public price site, and the test computer can open none.
- **Cut:** FR-11b and FR-16c apply only if a feature was dropped, and neither was.
- **Engineer's result only:** TWO-GATEWAYS in section 12. The engineers ran it on 28 December. No tester has, so it is in no other column. The 18 rows of Layer 3 that stood here until the sixth round now carry tester H's result.
- **Payments:** in the second and the third round no answer was paid twice, and no payment was lost. Tester C compared 159 paid rows with Stellar: 159 transfers, and 0.5485610 DUSD on both sides. Tester E did the same with 48 rows and 48 transfers. In the fourth round, two answers that were open when the gateway was killed were paid once each. In the fifth round, tester G compared 85 paid rows with Stellar: 85 transfers, with the same hash, payer and amount. In the sixth round, tester H worked out every charge by hand in XLM, DUSD and EURC: each equals its row and the transfer on Stellar to the last unit, and every answer was paid once, also after a kill and with a debt. The one exception is H-13, where the tester's relay gave a wrong price and a dollar payment took 11,966 units where about 1,175 were due. In the seventh round, tester I worked out every charge by hand again, in DUSD and XLM: each equals its row and the transfer on Stellar. With the same wrong price as in H-13, the dollar payment took 3,070 units, at the fixed price.

**Open faults: 21 rows, 1 of them in the plan.** The worst come first. None of them lost or took money. H-13 stood first here after the sixth round, and took money while the tester's relay gave the gateway a wrong price: it passed in the seventh round (I-1a) and is no longer in this table.

| Fault | Tests | State |
|---|---|---|
| The 429 for several questions at once names a payment that does not exist. Low to medium: the user looks for a payment that is not there. The advice to wait is right | NFR-6a, REFUSE-BURST | Corrected in `bb02dc3` (commit `82e7ece`), tested again by the engineer. Not a pass until a tester repeats it |
| `--cancel` without a connection says that the permission is still open, also when it is closed. Low, and wrong in the safe direction | CANCEL-UNREACHABLE | Corrected in `bb02dc3` (commit `0e2d863`), tested again by the engineer. Not a pass until a tester repeats it |
| An AI company's answer that is valid JSON with holes gives error 500, not 502. Low: nothing is charged | EXTRA-27b | Corrected in `bb02dc3` (commit `9f04bac`), tested again by the engineer. Not a pass until a tester repeats it |
| The page shows a daily budget of 0.00, without a notice, while one is open on Stellar: when every transaction arrives 70 seconds late, or after a reload | BUSY-5, BREAK-11 | Being fixed |
| `--cancel` says that there is nothing to cancel while a permission is open (Python 3.14, files of another user) | START-F4 | Corrected in `bd1710e` |
| "Cancelled" or "There was nothing to remove" is on the page while another budget is open: of another tab or another gateway key | BREAK-E2, BREAK-E7, BREAK-E11 | Known limit |
| The automated tests do not notice 2 of 30 earlier changes that break the code, 9 of 12 that were tried again, and one new change | BREAK-OWN, BREAK-OWN-2 | BREAK-OWN: open. BREAK-OWN-2: open. The new change is corrected in `bb02dc3` (commit `1755f32`) and tested again by the engineer, not by a tester |
| After an update from Layer 1, a second gateway can start beside the old one, and `data/` stays open to other users of the computer | START-F2, START-F3 | Known limit |
| `demo.py` ends in a traceback or an error of npm: a database of another user, a lock file damaged by hand, or `kill -9` during npm. Low: the first two do not happen by accident, and the README says to wait a minute after `kill -9` | START-F5, START-F10, START-F12 | Open |
| Smaller false sentences about who can remove access, and whether another account still has it | BREAK-E10, BREAK-E12 | BREAK-E10: open. BREAK-E12: known limit |
| Each new budget starts its own 24 hours, so two in one day allow more than one of them says | BREAK-E9 | Known limit |
| A second tab waits for a transaction that can never arrive | BREAK-10 | Known limit |

**Found by the second review on 29 December, and not in that count.** No tester repeated these two: "checked by the engineer" means that the commit has the correction and a test for it.

| Fault | Tests | State |
|---|---|---|
| On the page, an old answer stayed visible under a refusal | `tests/browser`, at every refusal | Corrected in `d1047df`, checked by the engineer |
| `demo.py` noticed a port that was already taken only after the set-up | Automated | Corrected in `a9c57d8`, checked by the engineer |

Tester G also found these in the fifth round, beside the tests. They have no row, and are not in the counts. All are low, and the worst come first:

1. When the gateway's account has no XLM, "Repeat your request" can never help, and each try waits 67 to 70 seconds. The customer cannot know that only the owner can repair it (EXTRA-19). Open.
2. When the gateway could not link a budget because Stellar was busy, the sentence on the page contains "Nothing was charged for this request. Try again in a minute. Allow it again, or remove access." The user had asked nothing (GRANT-GATEWAY-BUSY). Open.
3. [DECISIONS.md](../docs/project/DECISIONS.md) says that "Cancelled" is said only after a rule or an allowance was removed. In Layer 1, **Cancel permission** on a new wallet without any permission says "Cancelled" and sends a transaction. The sentence in DECISIONS.md is corrected in `bb02dc3`.
4. Layer 1 says "Next, set a permission." after signing in, also when one of 0.07 is open and shown. Open.
5. The form for a stopped gateway lists ", rule 1" for an account whose access was removed, if the user had signed out while the removal was on its way. **Remove access** there says truthfully that there was nothing to remove. Open.
6. "A shorter answer lowers only the rest." is hard to understand. Open.

Tester H also wrote these notes in the sixth round, beside the tests. They have no row, and are not in the counts. All are about Layer 3 at `4952b6e`, except note 4. The worst come first:

1. The 5% is not a ceiling, and EURC has one price source. The charge uses the price of that moment. For XLM, RedStone must agree within 2%. For EURC nothing limits how far the price may move between acceptance and charge, so one wrong EURC price at the charge sets the amount, up to the wallet's whole remaining cap, while the refusal promises "up to …, with 5% added in case the price moves". Medium: it needs a wrong price at Reflector at the very moment of a charge, and the cap on Stellar limits it. From the code and from H-11 and H-13, not run in EURC. Corrected in `971e26f`, tested by the engineer with twelve automated cases around 5%: a new price is used only if neither the asset's price nor the XLM price is more than 5% away from the saved one. That EURC has a single price source stays, a known limit. A new known limit: for EURC the network fee part can be up to 10.25% above the accepted one, when XLM rises and EURC falls by 5% each.
2. After a start without prices, EURC and XLM stay off until the next start, also when the feed answers again a second later (H-09). In that state `/v1/usage?asset=XLM` gets 400, so the gateway does not show a wallet its open XLM permission. `python3 demo.py --cancel` and a cancel sent to Stellar directly still close it. Not tried on the page. Low to medium. Known limit.
3. A slow feed costs every dollar request 2 seconds before the model and 2 more before its charge (H-10: 2.13 seconds in place of 0.14). Nothing fails. Low. Corrected in `a3eea5b`: dollars ask no feed. Tested by the engineer, automated.
4. `python3 demo.py --keep-grant` prints the customer's gateway token on the terminal, in step 7, also on `main`. By design, and no fault: it is the token of a throwaway testnet wallet, shown so that `examples/chat.py` can be tried.
5. The header `X-Payment-Asset` sent twice is not refused: the first value is used, and the answer was paid in XLM, `req_9fcb705e1895737dc36d1147`. `/v1/usage?asset=XLM&asset=DUSD` answers for the last one. Low. Known limit.
6. EURC without a trustline: the refusal says "Add EURC to this account" and does not name the trustline (H-17). The page does. Low. Corrected in `7890e10`: "Add EURC to this account, which first needs a trustline for EURC if it has none." Tested by the engineer, automated.
7. The page's dollar row shows no price and no time. The API returns both (`xlm_usd`, `rate_time`). Low. Known limit.
8. The unpaid sentence gives the fee no unit: "0.0002022 XLM plus a network fee of up to 0.1000000." (H-14). Low. Corrected in `7890e10`: "… plus a network fee of up to 0.1000000 XLM." Tested by the engineer, automated.
9. Section 1 of this file said that the highest network fee is "0.0118 USDC at the fixed rate", while Layer 1 at `858e592` followed the live price. Corrected in this file on 29 December.
10. Reflector published each price 20 to 50 seconds after its five-minute mark, so a price is up to about 350 seconds old in normal use. The limit of 900 seconds has room. `rate_time` is the feed's mark, not the time of publishing. No fault.

The corrections follow three decisions of the lead of 29 December, 00:15 UTC ([DECISIONS.md](../docs/project/DECISIONS.md#layer-3-three-decisions-after-the-independent-test)), and are in `a3eea5b`, `971e26f` and `7890e10`. The engineer ran on them: 382 automated tests (H-13 as the tester described it, and twelve cases around 5%), one answer each on testnet with the amounts worked out by hand, [a338a906…](https://stellar.expert/explorer/testnet/tx/a338a9069772f88a829cb5426b10db00e9ba6c170afc6567749b6ea62996ab7c) in DUSD and [0093c1ed…](https://stellar.expert/explorer/testnet/tx/0093c1ed161e67064b7fe1b9ad6dbcd59ed815c525f2b75c01547b5f13934f66) in XLM, and the browser suites `assets`, `allowance`, `stale-price` and `eurc`. The engineer did not run a wrong feed live after the repair, nor Layer 2's page suites after these commits. Tester I ran both in the seventh round, at `489404d`: H-13 passes (I-1a), and with it note 3 (I-1d), note 6 (I-3a), note 8 (I-3b) and, in XLM only, the 5% rule of note 1 (I-2a to I-2g). "Known limit" for notes 2, 5 and 7 and for the single price source of EURC: [STATUS.md](../docs/project/STATUS.md) and the README list them.

Tester I also wrote these notes in the seventh round, beside the tests. They have no row, and are not in the counts. All are about Layer 3 at `489404d`. The worst come first:

1. In EURC the 5% is not quite a ceiling. The EURC price and the XLM price may move by 5% each, so with XLM 5% up and EURC 5% down the network fee part is 10.25% above the accepted one, while the user was told a highest cost "with 5% added". The total can pass the named amount only if the fee estimate is close to the highest fee of 0.1 XLM, and the estimates were 23,807 to 24,130 stroops, a fortieth of that. From the code, not run: the tester had no EURC. Low. This is the known limit that the lead accepted and that note 1 of tester H above already states.
2. EURC and XLM depend on RedStone following Reflector. When Reflector alone moves by more than 2%, the comparison with RedStone fails first and the saved price is used, in either direction (I-2a to I-2c). The 5% rule decides only when both feeds move together (I-2d to I-2g). RedStone writes a new price after a move of 0.5%, or once a day: its price was 26 to 33 minutes old during the test, and the two feeds were 0.08% to 0.13% apart. The tester gave it no weight and saw no refusal from it with the real feeds.
3. The gateway does not log why a price was refused. `PriceUnavailable` carries the reason, but the handler answers 503 and writes no line, so an operator cannot tell a dead feed from two feeds that disagree (I-1b and I-1c left no line in the log). The 503 and 402 answers also carry no `X-Gateway-Request-Id`. Low. Open.
4. At `489404d` five places in the documents still said "being built" and "not tested yet" about the decisions of 29 December. Corrected at `258c879`: no document says "being built" there.

**Not tested by tester I:** any payment in EURC, and so the 5% rule and the comparison with RedStone at a EURC charge (only the refusal, I-1c, and the sentence, I-3a, were run in EURC; the automated tests cover the rest with fake feeds); the 5% rule after a restart, and for a debt that is collected later; a dollar request on a gateway that started while the feed was dead; the browser suites `allowance`, `eurc`, `remove-midway` and `late-budget`, and the default suite against a gateway started with `--serve --smart-account` itself; a real passkey, a real AI model, and USDC. The tester ran nothing at `258c879`, whose code is that of `489404d`.

**The lead's own run** on 29 December, 00:41 UTC, from a fresh clone of `layer3` (the code of `7890e10`): `python3 demo.py` went through its eight steps, with a payment in XLM at the feed's price of 00:40, and `python3 demo.py --test` passed 382 tests. It is the lead's report, has no row and is not in the counts.

"Corrected in `bb02dc3`, tested again by the engineer" means that the branch `small-fixes`, which ends at `bb02dc3` and is merged into `layer3`, has the correction and an automated test for it. No tester repeated it, so the row still counts as failed. "Engineer's result" for TWO-GATEWAYS means the same: the engineers ran it, no tester did, and the counts leave it out. BUSY-5 and BREAK-11 are a different case: the page was changed in `c8a18d5`, but no tester repeated these two as a whole. BREAK-E3, BREAK-E4, BREAK-E15, BREAK-E21 and PAGE-LATE-BUDGET cover parts of them, and passed at `69a8ece`. "Corrected in" for START-F4 means only that the commit has the correction and an automated test for it. No tester repeated it, so it still counts as failed. "Open" means that no commit up to `69a8ece` corrects it, and for the sixth round none up to `858e592`. "Known limit" means that it stays as it is. [DECISIONS.md](../docs/project/DECISIONS.md#layer-2-the-page) names these limits, and those of START-F2 and START-F3 [among the choices about the start](../docs/project/DECISIONS.md#choices-made-while-building).

This counts the results in the tables, by section:

```bash
awk '/^## / {s = $2}
  match($0, /\| (Pass|Fail|Blocked|Cut)[ .,:][^|]*\|$/) {
    split(substr($0, RSTART + 2), w, /[^A-Za-z]/); n[s " " w[1]]++ }
  END {for (k in n) print k, n[k]}' requirements/TEST_CASES.md | sort -n
```

**How to read the results**

- **Two results in one row.** The test failed and was run again after a fix. The newest result comes first, each with its commit. [STATUS.md](../docs/project/STATUS.md#independent-check) names the commits with the fixes.
- **Run in more than one round:** the smoke test, FR-4a, FR-4b, FR-5a, FR-5c, FR-6b, FR-6c, FR-6e, FR-7a to FR-7e, FR-8a to FR-8e, FR-11a, FR-12a, FR-12b, FR-14a to FR-14g, FR-15a, FR-15b, FR-16a, FR-16b, FR-17a to FR-17c, FR-18a to FR-18c, L2-7, NFR-2a, NFR-3a to NFR-3d, NFR-5a to NFR-5c, NFR-6a, NFR-7a, NFR-8a, NFR-10a, A-BILL-13, A-STR-1, A-STR-3, A-STR-4, and of section 12 FIRST-CONTACT-L2, FINAL-TEST, FINAL-DEMO, ATTACK-15, BUSY-3 to BUSY-6, BREAK-8, BREAK-9, BREAK-11, BREAK-13, BREAK-14, EXTRA-7, EXTRA-10, EXTRA-12, EXTRA-13, EXTRA-17, EXTRA-18, EXTRA-24, EXTRA-25, EXTRA-30, BREAK-OWN, START-6, START-8, START-11 to START-15, START-19, START-21, START-22, START-24, START-30, and in the fifth round PAGE-MJS, PAGE-ALLOWANCE, PAGE-REMOVE-MIDWAY, PAGE-LATE-BUDGET, BREAK-E1, BREAK-E3 to BREAK-E6, BREAK-E8 to BREAK-E10, BREAK-E12, BREAK-E15, BREAK-E19, BREAK-E21, BREAK-E22, BREAK-E26, BREAK-E27, EXTRA-5, EXTRA-19, EXTRA-27, START-F6, START-F10, START-F12 and BREAK-OWN-2. In the sixth round the smoke test (all seven steps in Layer 1, and step 1 in Layer 2 with a software key), FINAL-TEST, FR-18c and NFR-3a to NFR-3d were run again, and passed. All other results are from one round. The testers' lists have 558 rows together. A test that was run more than once is one row here.
- **Commits.** What was run only in the first round was run at `a315eb0` by tester B and at `64b7a73` by tester A. The exceptions: the attacks, FR-15c-short and Layer 2 of NFR-5c at `a315eb0`, and A-PRE-6, A-PAY-12, A-PAY-13, EXTRA-14 and the rows that say so at `64b7a73`. In the second round, `demo.py`, `gateway/payments/allowance.py`, `tools/testnet.py` and tests changed between `654e8da` and `5a1222c`, and after that only documents. The third round was run at `4590991`, and was about the page. It repeated BUSY-3 to BUSY-6, BREAK-8, BREAK-9, BREAK-11, BREAK-13, BREAK-14 and FINAL-TEST. After `4590991` the code changed again, to correct the open faults. The fourth round was run at `2cbbe33`, and was about `demo.py`, the start and the automated tests. It repeated FR-8b, FR-12a, NFR-2a, NFR-3a, EXTRA-17, BREAK-OWN and the START rows that had failed. The fifth round was run at `69a8ece`, after the corrections to the page, the refusals and the start. It repeated the rows of the page and of the refusals that had failed, with NFR-3a, BUSY-4 and BUSY-6, and added 23 checks. The sixth round was run at `4952b6e`, a fresh clone of `layer3`, and was about Layer 3. After `4952b6e` the branch moved on by ten commits, to `858e592`: documents, four sentences on the page and in the demonstration, `web/src/main.js` and `web/src/stellar.js`. The tester tested those commits only with `python3 demo.py --test` (365 passed), the browser suites `assets` and `allowance` (all passed) and H-23: no money check by hand, no `eurc` or `stale-price` suite and no break tests there. The repairs after the sixth round are in no result of this file.
- **No real passkey was used.** On the page, Chrome's virtual authenticator took its place: "simulated passkey". The scripted customer signed with a software key. The attacks used software keys too.
- **Not run on 28 December:** an OpenAI or Claude model, the Varial extension, Windows, macOS, a new computer, a phone, or a browser other than Chrome. Where a row says "stand-in", the tester's own small program took the place of the AI companies, of Varial or of a mainnet server.
- **Run earlier by the founders,** on their own Windows computer: Layer 1 from a fresh clone, and three questions to Claude Haiku 5.5, two of them paid in Circle's testnet USDC by a script, without Varial. [VERIFICATION.md](../docs/project/VERIFICATION.md) has the details. Nobody has run the OpenAI model, Varial or a passkey on a real device so far ([STATUS.md](../docs/project/STATUS.md)), and there is no record of a run on macOS.
- **Rule 3, the explorer.** The test computer cannot reach it. The testers read each transaction from Stellar's RPC server (`getTransaction`) instead, and every transaction below was read there again for this log. The links were not opened. Opening them in a browser is a step for the founders.
- **BUSY-4** was cut short on the page in the second round: another person on the same computer stopped that tester's gateway by mistake. In the third round it was done to the end.
- **Changed wording.** FR-15a, FR-16a and FR-17b now name the command with `--smart-account`, which it needs for Layer 2. A-AUTH-7 named only 400. A signature that can be read but has the wrong length gets 401, like any other wrong signature, and the row now says so. In the testers' lists, BREAK-1 to BREAK-4 stand for two different things. Those of tester D are called BREAK-CODE-1 to BREAK-CODE-4 here.

**Failures in the planned tests**

**For each failure, write down:** the test ID, the commit, what you did, what you expected, what happened, the `X-Gateway-Request-Id`, and the transaction link if there is one. Never paste a token or a key.

| Test | Commit | What was done | Expected | What happened | Request ID or transaction |
|---|---|---|---|---|---|
| FR-14a | Failed at `a315eb0`, passed at `654e8da` | Pressed **Create smart account** while testnet was busy | The page shows a `C...` address | "No smart account was created. The smart account could not be reached or changed. Check your connection and try again in a minute." The transaction never reached a ledger. The page offered the lowest network fee, 100 stroops. In the second round it offered 10,000 | None, the page sends this directly to Stellar |
| NFR-6a, both layers | Failed in the first two rounds, passed in the fifth | Asked again after an unpaid answer | The refusal names the amount that is collected | It named the AI cost without the network fee. Layer 2: 0.0000221 named and 0.0118221 collected, and 0.0000513 and 0.0107051. Layer 1: 0.0000227 and 0.0003075. A new allowance of exactly the named amount was refused again | `req_e38746b8de50e86aff332346` [f622ed4e…](https://stellar.expert/explorer/testnet/tx/f622ed4e440ffba58cecae3051c3c13a398151d02a43fc5975fb2698987af02b), `req_f670176ef08dfc5e5f571d2d` [01374645…](https://stellar.expert/explorer/testnet/tx/013746450b773b8840836ba24da7a5046654a9194f658c54c63ebeb39e17f910). Layer 1: [d8ebe3bd…](https://stellar.expert/explorer/testnet/tx/d8ebe3bdf25052d0563b8b9e20fb9736a4d204574b9b6bf0c4bff8ca4c93b813), and the allowance [26d05abd…](https://stellar.expert/explorer/testnet/tx/26d05abd8f228ef8d71c872e4c5e60e9ab25df706044675b69dda8bfb2162c1a) |
| NFR-6a, Layer 2 | Failed in the first two rounds, passed in the fifth | Asked with an empty smart account, in the first round while the wallet held 5 test dollars | A refusal that says which account is empty | "Your wallet holds 0.0000000 …". The wallet was not empty, the smart account was | None in the refusal. The 5 test dollars in the wallet: [438900a4…](https://stellar.expert/explorer/testnet/tx/438900a46dc830d7b351ea8df10186286795d10fb518aa565f29266877f210b5) |
| NFR-6a, both layers | Failed in the first two rounds, passed in the fifth | Asked while testnet took no transactions (BUSY-4, also in the third round), or while the gateway had no XLM (EXTRA-19) | A refusal that names the cause | "Make sure your wallet holds enough, grant permission again". Neither was the cause | None in the refusal. The answer that was owed in BUSY-4: `req_80b2c4f976820fd5d9bee0d7` |
| NFR-6a, messages of `demo.py` | Failed in the second round | START-8, START-11, START-12, START-13 and START-30 in section 12, and a start without a network | A message that names the cause and helps | They name another cause, or a step that cannot help. Without a network: "Stellar testnet did not answer as expected. Wait a minute and run the same command again." All of them passed at `2cbbe33` | |
| NFR-6a, both layers | Failed in the fifth round, at `69a8ece` | Six questions at once from a wallet that never had an answer, each answer taking 20 seconds (REFUSE-BURST) | A refusal that names the cause: an earlier question is still being answered | Five got 429 "The payment for your last answer has not settled yet. Wait a few seconds and try again." There was no last answer and no payment | None in the refusals. The one answer: `req_064b5ebe03fc691e8c6cbc87`, paid by [5e864986…](https://stellar.expert/explorer/testnet/tx/5e864986f57d6107a652af1fb7bc0ab1ef871a3e24f0d331d73056642452df18) |
| NFR-6a, `--cancel` | Failed in the fifth round, at `69a8ece` | `--cancel` without a connection, after a cancel that had worked (CANCEL-UNREACHABLE) | That it could not ask Stellar, and that a permission may still be open | "Not cancelled. The gateway's permission is still open." On Stellar the allowance was 0, and the rule was gone | The cancels before it: [941c2265…](https://stellar.expert/explorer/testnet/tx/941c2265fad0b5a6ebe8e8c4372e76f9115e5a398297bd1cfddf5e06d8b0ff19), [531bcf3a…](https://stellar.expert/explorer/testnet/tx/531bcf3a4a19a2c3196bc5bb1980056aa00089d4fb56505117c89bf281aeacfd) |
| A-BILL-13 | Failed at `64b7a73`, passed at `654e8da` | Worked out the fee and the AI cost with floats, in a copy | The test fails | All tests passed. The test looked at 24 of the 277 lines of `billing.py` | |
| A-STR-1 | Failed at `64b7a73`, passed at `654e8da` | Used a payment class in `chat.py`, in a copy, after `from gateway.payments import smart_account` | The test fails | All tests passed | |
| A-STR-4 | Failed at `64b7a73`, passed at `654e8da` | Removed the next step from a message, and gave every error the same type, in a copy | The test fails | All tests passed | |

**Transactions behind the Must tests**

Where a test was run in two rounds, these are the transactions of the second. The third round has none of these tests. The fourth repeated FR-8b, FR-12a and NFR-2a with the same result. The 53 transactions that tester F names were read from Stellar's RPC server for this log: 45 succeeded, and 8 failed as intended, with errors 9, 3221 and 3245. The 225 different transactions that tester G names were read from it on 28 December at 23:15 UTC: 209 succeeded, and 16 failed as intended, 6 with error 9, 7 with error 3221 and 3 with error 3245. Eight of the 225 are those of the README's table. The 65 different transactions that tester H names were read from it with `tx.py` on 29 December, after the round: 63 succeeded, and 2 failed as intended, with errors 3221 and 3245 (the demonstration of Layer 2, SMOKE-L2-1 in the tester's list). FR-16a is a Should, and FR-4d is blocked. Both were in this table from the start. Amounts are in DUSD, our own test dollar, except in FR-4d. All of these succeeded on Stellar, except the five that are marked as failed.

| Test | What it shows | Transactions | 28 Dec 2026, UTC |
|---|---|---|---|
| Smoke test, Layer 1, and FR-18c | Step 1, `python3 demo.py`: `approve` 0.1000000, payments of 0.0000257 and 0.0001328, `approve` 0. Steps 3 to 7 on the page: `approve` 0.1000000, payment of 0.0003069, `approve` 0 | [2db7b1b0…](https://stellar.expert/explorer/testnet/tx/2db7b1b0bd05256231eb650c40b074c00edab221685683741601fd74e0f4f221) [c3abb89c…](https://stellar.expert/explorer/testnet/tx/c3abb89c3c83f8349c9beb7a71d59b71403355460ad6c0305a732f4c110f685c) [d0f1ff9d…](https://stellar.expert/explorer/testnet/tx/d0f1ff9d4e21310cc6149823fd9ea107fb56c22844008aa23d8931991676d838) [eb06b995…](https://stellar.expert/explorer/testnet/tx/eb06b995c119f56c734d73b5b0c979253339baf4234f57a3959291b616befc11) [fd8062da…](https://stellar.expert/explorer/testnet/tx/fd8062dabee05bac65ae8a9424c1c7d1ec674b1114bcfcdc609cb5804fd55ae2) [6f6dda1e…](https://stellar.expert/explorer/testnet/tx/6f6dda1ea25ef6e5406b7cbd5ea64799c187d83c76bd5582643acf490b3585f8) [1664b31f…](https://stellar.expert/explorer/testnet/tx/1664b31f2e35b430fccffecb05e34a909c344f3794ecfdabf332c04ebfde01f2) | 18:42 to 18:45 |
| Smoke test, Layer 2 | Step 1, `python3 demo.py --smart-account`: 5.0000000 to the smart account, the rule, payments of 0.0116482 and 0.0000225, one over the budget (**failed** as intended, error 3221), one to another address (**failed** as intended, error 3245), rule removed | [2f23a142…](https://stellar.expert/explorer/testnet/tx/2f23a142964123e867b297229b6a7c1ba0811856b3fdd42f4e022bafada803e8) [3e785347…](https://stellar.expert/explorer/testnet/tx/3e785347022e6867dbcc7f96fd3a8f1a132cab0c8c18434c03a39a0dd8fdb9d6) [23c7e16b…](https://stellar.expert/explorer/testnet/tx/23c7e16b627c2360574a9aed88700e18b2a43e3346462bd8d26176a25fb792e2) [07504fd3…](https://stellar.expert/explorer/testnet/tx/07504fd3169b60188979796a6199bbe7e79822a6976a351b30aa2526eee3626f) [5d351ad1…](https://stellar.expert/explorer/testnet/tx/5d351ad1028d26b24e2a8c7615d0db90c39f53e0f8c1b42f0cb7aa0ee64564a7) [92db3acd…](https://stellar.expert/explorer/testnet/tx/92db3acdfe7882d2474fb4a00bf62457fa7f46948ffb42c99ea53ec400a4ec06) [78e285b0…](https://stellar.expert/explorer/testnet/tx/78e285b0fc280ff2c343ce1e9e8b90807e8de684739132cdf90200c7f9a36ec0) | 19:02 to 19:03 |
| Smoke test, Layer 2 | Steps 2 to 7 on the page: account created, 5.0000000 added, the rule, payment of 0.0118221, rule removed | [737f97ff…](https://stellar.expert/explorer/testnet/tx/737f97ff77526af29bfcf8f7e55b1358c39ea309f78db4fbc4760f53504f0b26) [c75e7a50…](https://stellar.expert/explorer/testnet/tx/c75e7a504fc389a7f29564790a69e7d247fd97a356703fd32701e36c05b421b2) [f823f6ab…](https://stellar.expert/explorer/testnet/tx/f823f6aba7dbd0ae194a07f980425d3adefbb294d9ad5466af6cfe75acba4894) [c43be828…](https://stellar.expert/explorer/testnet/tx/c43be82866c23f9c29ce709707068e00f526b011a17d373cc3962aba3ced0842) [583b7f9a…](https://stellar.expert/explorer/testnet/tx/583b7f9aa632477a5c244f1ccd2ee6a058e52483565c16941f95c689e6f5367b) | 18:36 |
| FR-1a | Payment of 0.0001324 for the answer of `examples/chat.py` | [84cdc8db…](https://stellar.expert/explorer/testnet/tx/84cdc8db2086a9e8b20264370c77e0cb7d0b9aa5d1f617430df5f4a5b8f187f1) | 15:58 |
| FR-1b, FR-5d | Three questions, three payments: 0.0002007, 0.0001430 and 0.0001324 | [0738d7f5…](https://stellar.expert/explorer/testnet/tx/0738d7f5ec74b8965bc929e877ba4f7b4e3855bc584ed7a1efe7baa39c54c69f) [9b6e15b6…](https://stellar.expert/explorer/testnet/tx/9b6e15b63957fcf1e5f704d23b1a8b2f2ae89cd26d4f173b60cea49b6f2715ac) [6b91e5ed…](https://stellar.expert/explorer/testnet/tx/6b91e5ed147d4184b99e65e1e688ce81f84d31b49e474507cddf06be9adcf4e8) | 15:55 |
| FR-3d | Payment of 0.0001436, asked with a token from before the restart | [1982559c…](https://stellar.expert/explorer/testnet/tx/1982559c554c550a237062382c7a6c375ee8110942ffbc1a24c2129b72e581a9) | 16:06 |
| FR-4a, FR-4b | On the page: `approve` 0.1000000 with the gateway as spender, then `approve` 0.0500000 | [f77efdc0…](https://stellar.expert/explorer/testnet/tx/f77efdc04a3b1ba753d7ed36421c8a196d042e35f0bf58e998e6d0d507195d23) [c56aa68a…](https://stellar.expert/explorer/testnet/tx/c56aa68aaa69b5980607c2ecb623c6ef1640568a2d01f4ca0ca4e8bcb34a7874) | 19:25 |
| FR-4d, blocked | In part, with a stand-in for Varial. Circle's testnet USDC: `approve` 0.1000000, payment of 0.0002036, `approve` 0 | [87cdabbc…](https://stellar.expert/explorer/testnet/tx/87cdabbc7e4f3a856d52598e8450a72fcfd8f5d0976f041916f8462625a0b901) [6485939b…](https://stellar.expert/explorer/testnet/tx/6485939b8f24520192e5d12c6777daf0d0112da1b144b6655b1cbf8870602d9c) [e5222dd1…](https://stellar.expert/explorer/testnet/tx/e5222dd15514d0984d6ad2e5d996a6f9cfbbada85fce0158852d0850c5d135e9) | 16:06 to 16:07 |
| FR-5a, FR-5c | Payments of 0.0003069 and 0.0001328 from the wallet to the receiving address, equal to the rows and to the cost worked out by hand | [a6619c05…](https://stellar.expert/explorer/testnet/tx/a6619c05bee717b18550a8d8597281cf6723c0ba6244f27399a6c4923e445243) [e4de3750…](https://stellar.expert/explorer/testnet/tx/e4de3750a06ccfb32b695201c4092c82d380daa0f7965d523054bf2c7d3957b1) | 18:37 |
| FR-6a | `approve` 0.0001000. The question was refused | [df97d0db…](https://stellar.expert/explorer/testnet/tx/df97d0dbcec3f4fd10b8cc3ad5f0d6d4bdc877fd38a74f5e73ba8d3213c3d40e) | 15:56 |
| FR-6b | `approve` 0.0120644. The question was refused | [6aad7830…](https://stellar.expert/explorer/testnet/tx/6aad783050cf0faffa7cfdae694c6e808fdce1da027263a7cd690fd6f4d27543) | 18:37 |
| FR-6c | `approve` 0.0120645, and the payment of 0.0003069 | [b10f0a8f…](https://stellar.expert/explorer/testnet/tx/b10f0a8f73b824edc191422a00b5f5b842d40bd76986e959a757026f59efa70d) [9d181ec2…](https://stellar.expert/explorer/testnet/tx/9d181ec2ce62b42d1f0dce937eca9e181d3d1274c2eb51529dd141938ef336e2) | 18:37 |
| FR-6d | `approve` 0.1000000 from two wallets that hold none of the asset | [def64e3f…](https://stellar.expert/explorer/testnet/tx/def64e3fd34e165882ce601a550a5f78f0f0b79559bd9a9e011f25e1979ff923) [23e8fa4c…](https://stellar.expert/explorer/testnet/tx/23e8fa4cfd598f53c8be3317ba721882e648262f17a15fb383a744b5d7e93bcd) | 15:56 |
| FR-7a | `approve` 0.1000000, then `approve` 0 before the answer came | [89e4ff9e…](https://stellar.expert/explorer/testnet/tx/89e4ff9eac48d6fa8995f6232133649e7b78e53857b388b75ee7aea47ff6c0b5) [fb0d4475…](https://stellar.expert/explorer/testnet/tx/fb0d44752f3d9acf03c40dee611ebffcb8065989211b8f98c38355ffa75a9147) | 18:39 |
| FR-7d | Another wallet: `approve` 0.1000000, and its payment of 0.0003075 | [e086699d…](https://stellar.expert/explorer/testnet/tx/e086699d88d3c18079f5628c0fad796ee9672d4c0f77c70bc8d3e874ae9f159a) [666cf47c…](https://stellar.expert/explorer/testnet/tx/666cf47cc7e9c47030705ca986750f3543e0b7ee25f13a5a73317e2ebe690511) | 18:40 |
| FR-7e | `approve` 0.1000000 again, then the old answer and the new one paid: 0.0003075 and 0.0001330 | [c60c3fd8…](https://stellar.expert/explorer/testnet/tx/c60c3fd8ccb92e56b8ae28b1ec4e6796986978761a6c4a365cccbca6e5cbd455) [d8ebe3bd…](https://stellar.expert/explorer/testnet/tx/d8ebe3bdf25052d0563b8b9e20fb9736a4d204574b9b6bf0c4bff8ca4c93b813) [2bedf0f6…](https://stellar.expert/explorer/testnet/tx/2bedf0f6bbbc85ac250749325a4bc45624332c3cb2a3ee266bba77ffee37b060) | 18:40 to 18:41 |
| FR-8a | Payment of 0.0003075, then `approve` 0 from the page | [addda765…](https://stellar.expert/explorer/testnet/tx/addda765b57e935f768a1e7e62ac1a3037c67ffbc03e3f779a6653e308a48767) [d788e4c3…](https://stellar.expert/explorer/testnet/tx/d788e4c3fe39bfb36b1d3ba26080aa1c8132b0ed0f5602100a68363cd549c7d6) | 19:25 |
| FR-8b | `approve` 0.1000000 and two payments, then `approve` 0 while the gateway was off | [bba4c889…](https://stellar.expert/explorer/testnet/tx/bba4c8891a3bd618cfd3a0730c1544aadf190689d737822ae36bdc8be0f51525) [0232530c…](https://stellar.expert/explorer/testnet/tx/0232530c80ee14da468aa08bcafc7c2187b8ef139a5c9dd79ebb3235093b4582) [575df04a…](https://stellar.expert/explorer/testnet/tx/575df04a31543f8ca53df90cfca1a75b1bbb516c78fb33098d6fd2ab387debaa) [434ea6aa…](https://stellar.expert/explorer/testnet/tx/434ea6aafeb493d73b3de206eb4c1399fa0dd5e198cf3867bc22777f69b69da1) | 18:39 to 18:42 |
| FR-8d | `approve` 0.1000000, then `approve` 0 by the README's Stellar CLI command | [1df92fdd…](https://stellar.expert/explorer/testnet/tx/1df92fdd42cb6f43d1a688c576b998316d8639a5c0c95d0752eee3b45186705e) [0db63ef6…](https://stellar.expert/explorer/testnet/tx/0db63ef60375dbb65f28cc0300cfc46e79fbd0bec72046df1dcd42c2793d306b) | 19:02 |
| FR-9a | Payment of 0.0002011, linked in the row on the page | [e14cb82a…](https://stellar.expert/explorer/testnet/tx/e14cb82a86cdf941576212541a0c0187ec3a497462e3dbec4a1a304b4479e231) | 16:01 |
| FR-9b | The two payments whose rows were still there after the restart: 0.0002008 and 0.0001325 | [22cf614e…](https://stellar.expert/explorer/testnet/tx/22cf614ebc2ed8bb474cfdf2611e21123367a81167dc05e30f6e18bd36e38e31) [6f6b0064…](https://stellar.expert/explorer/testnet/tx/6f6b0064deb23d85404321d32b5b993db958d28805a4dc67e51fdef31d853806) | 16:06 |
| FR-9c | `approve` 0 from the open page while the gateway was off | [95a51426…](https://stellar.expert/explorer/testnet/tx/95a514265b73384eac10ed6833722e078df4b1374f684794c95c9c7e21dde7ba) | 16:02 |
| FR-12a, NFR-7a | `python3 demo.py`: `approve` 0.1000000, payments of 0.0003075 and 0.0001328, `approve` 0 | [99404d15…](https://stellar.expert/explorer/testnet/tx/99404d155ff69301c6d2ce05386d22cb569acd25b03938831a2b51f15ca89272) [1325ba3a…](https://stellar.expert/explorer/testnet/tx/1325ba3a5118036b18492e9aa2b47fbc79213a9b928eadf08ae38076f3b21731) [1f682d03…](https://stellar.expert/explorer/testnet/tx/1f682d03396e7dd542880e1daff71d0af2a46110b329c5484290457a8fca669d) [e9a24d7a…](https://stellar.expert/explorer/testnet/tx/e9a24d7ad4233a6544fc9ed76d8917527df2b13ee25e8431ffeb56f5c6226ff4) | 18:34 |
| FR-12b | The second run: `approve` 0.1000000, payments of 0.0001330 and 0.0001328, `approve` 0 | [5c2cf219…](https://stellar.expert/explorer/testnet/tx/5c2cf21975033d04147e39112dea37c1dbc0010aefac7e1831be7aeb0714adca) [65dfd012…](https://stellar.expert/explorer/testnet/tx/65dfd0125062d5b3c84fb2d6bfa511217254258a65adb5acd578e3d6bbab48a5) [01167302…](https://stellar.expert/explorer/testnet/tx/01167302e51bb1b0558145fc9d75b500a83bd4cb317cd17707a3c68f5bddf08d) [02a1fc7f…](https://stellar.expert/explorer/testnet/tx/02a1fc7fc6269aa81f564147fef4f4223382f4c30976fcf2da43905fdee2ffac) | 18:37 to 18:38 |
| FR-14a | Five smart accounts created on the page, each at the first try | [80bf5857…](https://stellar.expert/explorer/testnet/tx/80bf585758f37066019db6ff421d5e9223ae6657e0228eaf124571250c4c8df8) [29737836…](https://stellar.expert/explorer/testnet/tx/29737836e17a1e8561f4acd71b59728e7e11d6a7c76f20056672bd6acf0610eb) [22fd7b43…](https://stellar.expert/explorer/testnet/tx/22fd7b434ba3e847d99c58cf330222fea029c37a69f3c2176041acb9d8f00012) [317c8c26…](https://stellar.expert/explorer/testnet/tx/317c8c266a54748c865e6b21658ce2ffc73e08d956701ca5c5c995ba0f8e497f) [e7035d82…](https://stellar.expert/explorer/testnet/tx/e7035d820e04a42117351a901726e598450930105ac68da4299c45cfc3d14385) | 18:36 to 18:37 |
| FR-14b | 5.0000000 added, and the rule with 0.1000000 a day for this one token | [c75e7a50…](https://stellar.expert/explorer/testnet/tx/c75e7a504fc389a7f29564790a69e7d247fd97a356703fd32701e36c05b421b2) [f823f6ab…](https://stellar.expert/explorer/testnet/tx/f823f6aba7dbd0ae194a07f980425d3adefbb294d9ad5466af6cfe75acba4894) | 18:36 |
| FR-14c | `transfer` of 0.0118221 and of 0.0000532 from the smart account to the receiving address | [c43be828…](https://stellar.expert/explorer/testnet/tx/c43be82866c23f9c29ce709707068e00f526b011a17d373cc3962aba3ced0842) [6e64dcb5…](https://stellar.expert/explorer/testnet/tx/6e64dcb5c11e0697d973aa50826428787516e40c82b87af62528c52b51eebf7d) | 18:36 |
| FR-15a, NFR-2b | **Failed** as intended, error 3221: `transfer` of 0.0884371, one unit more than was left | [8b139fc2…](https://stellar.expert/explorer/testnet/tx/8b139fc24fbac4c424db7ee7e4f39d43e408e5e03677266e787dccdcdf75cb8b) | 18:43 |
| FR-15b | The rule with 0.0121000 a day, and the one payment that fitted: 0.0115399 | [6b1d3fbb…](https://stellar.expert/explorer/testnet/tx/6b1d3fbb6985d72944b2f39ef5147bd56a6754da2882f02d47e34c745d8b72e7) [878592ad…](https://stellar.expert/explorer/testnet/tx/878592adc5136b891f9d89b74de940282772930dc1b9a09aac86ad0dec16f98c) | 18:36 to 18:37 |
| FR-16a | **Failed** as intended, error 3245: `transfer` of 0.0005000 to the gateway's own address. Then an ordinary payment of 0.0008800 | [68dbd997…](https://stellar.expert/explorer/testnet/tx/68dbd9972a3adff0274c20b34b6f78dd875b885bc67f4764437e68814db21fcd) [33ddb77f…](https://stellar.expert/explorer/testnet/tx/33ddb77fc4e1fa13ccfd5b4ff15a2816950edb096e83e5903565ccf7137af476) | 18:43 |
| FR-17a | The rule removed on the page | [583b7f9a…](https://stellar.expert/explorer/testnet/tx/583b7f9aa632477a5c244f1ccd2ee6a058e52483565c16941f95c689e6f5367b) | 18:36 |
| FR-17b | The rule removed by `--cancel`. The refusal afterwards is a simulation | [027091df…](https://stellar.expert/explorer/testnet/tx/027091df7cfeb703b1342f0c519ec2352d5e7e6e46cb930dff96efc670c8a74e) | 18:43 |
| FR-17c | The rule added, then removed on the page while the gateway was off | [b893add1…](https://stellar.expert/explorer/testnet/tx/b893add1f6a1278f8f4444273f3efce1bfda261172144acb37e671eaa1835ffa) [16100a5e…](https://stellar.expert/explorer/testnet/tx/16100a5e968778ac67a17457032cfda69092648b2cfcf689d268f5ea7d67f574) | 18:39 |
| FR-18a | `examples/chat.py` paid from a smart account, 0.0008800, and from an allowance, 0.0001324 | [33ddb77f…](https://stellar.expert/explorer/testnet/tx/33ddb77fc4e1fa13ccfd5b4ff15a2816950edb096e83e5903565ccf7137af476) [74435bac…](https://stellar.expert/explorer/testnet/tx/74435bac0a12b49413e3a86a83f2973df5299dc1fe7b156cb910fe2af8fdc5a4) | 18:43 to 18:45 |
| L2-7 | The rule removed before the answer came. Another wallet's payment of 0.0118221. The rule added again, then the old answer and the new one paid: 0.0118221 and 0.0000221 | [4ece241f…](https://stellar.expert/explorer/testnet/tx/4ece241fe4e1de4901d7edae90756b34e9fd7770e73d3a430cd18c7c9cadbbf3) [24746400…](https://stellar.expert/explorer/testnet/tx/247464004f53bcacaf1fcac6c0a0b71ebf0cec5727eaa7506a6b08d4d9ff94b4) [9fccc202…](https://stellar.expert/explorer/testnet/tx/9fccc202503344e64baead3b85114182d05d848202904344482260cbf85ea44f) [f622ed4e…](https://stellar.expert/explorer/testnet/tx/f622ed4e440ffba58cecae3051c3c13a398151d02a43fc5975fb2698987af02b) [8acc10ec…](https://stellar.expert/explorer/testnet/tx/8acc10ecf77c8c5c696f1deb704088d5b3dc561784cdf94b3ca657d70b9aaef4) | 18:39 to 18:41 |
| NFR-2a | **Failed** as intended, error 9: `transfer_from` of 0.0997343, one unit more than the cap that was left | [27e4bd24…](https://stellar.expert/explorer/testnet/tx/27e4bd245c2a57001b057a9f2e7cd646adb253c25938e39370c45eb836e70523) | 19:24 |
| NFR-3b | Payment of 0.0003072 for the question that contained `zebra-4417` | [c813776c…](https://stellar.expert/explorer/testnet/tx/c813776cb77c7ef810d52a2180bfb4feb6a386f4c01839579c75cbec097a8b6c) | 19:01 |
| NFR-5a, Layer 1 | `kill -9` eight times: twenty answers, twenty payments, together 0.0029970 | [cf7a08f2…](https://stellar.expert/explorer/testnet/tx/cf7a08f2addc85fe10497329181eac9a528a49d2bdbf43266bd588cb2d1d1e13) [7dedb10e…](https://stellar.expert/explorer/testnet/tx/7dedb10e83b1ac623fea3219e649f1f5ebc86d6083d3e93c116843a96316296b) [3bcaa001…](https://stellar.expert/explorer/testnet/tx/3bcaa0012a503f29de4c419a9724a4f3a97203ce38d44e00bd43f0d57b19c522) [53dfc0b4…](https://stellar.expert/explorer/testnet/tx/53dfc0b445446e48d30deb7f4ef9c3836211cad314ca43e01239d1b7c219cef6) [310c6312…](https://stellar.expert/explorer/testnet/tx/310c6312d4574842a3a5a9564e873facc49f94429ed21038dfc587ca2189cc77) [5d70ec04…](https://stellar.expert/explorer/testnet/tx/5d70ec043bc7a5f0a69eee77077e39229729351f3ab0858fa2cfdc9e19a9fee0) [2fdf5acc…](https://stellar.expert/explorer/testnet/tx/2fdf5accd8a5a93dedc9f507b3d8d49fab3d6a4637a0514a0d80c31ff4f260bf) [6e58f0ff…](https://stellar.expert/explorer/testnet/tx/6e58f0ff0a43f29ea07188bb037fa8ee3fc7ffb5f4f1e12f94253c49a58bd08c) [0b98e1b4…](https://stellar.expert/explorer/testnet/tx/0b98e1b48cb9775af370e8de4149339dd5be72adfdb3ff9a4ae4f03fddf84117) [032a4420…](https://stellar.expert/explorer/testnet/tx/032a4420e6524107cd909c5b02d126881dc501879f96f9e00414ee212c32e8db) [63071710…](https://stellar.expert/explorer/testnet/tx/63071710527f63bb7a66c2c52f82727efd51a283306dc8f642e7c7003c9e4f0a) [a4e32956…](https://stellar.expert/explorer/testnet/tx/a4e3295693ae958623e94a129b020e0530b4ae2812a0779ac44cc415c0bf9ad3) [c5d8ab82…](https://stellar.expert/explorer/testnet/tx/c5d8ab827d7f19f5c8a74e92c1146aa2dd75aa7f7cc0578f0300fd318a7e98a8) [4f95974c…](https://stellar.expert/explorer/testnet/tx/4f95974cad1b3f0e94d0e6ce95feb13dd65e7decc6d4b60fecf282c2722eba66) [2a5132ed…](https://stellar.expert/explorer/testnet/tx/2a5132ed81db5119efd4a9c1132a13ed31a4fe5fcbef4bf76e43f2ec958719f8) [da870127…](https://stellar.expert/explorer/testnet/tx/da87012777bed9b38b9916b59750f62fca750e2cb86a458d9eb3a5d9f3f8c719) [59b21344…](https://stellar.expert/explorer/testnet/tx/59b21344082c4ef1a989f9eafbb3c44dff218202cda59e40b8f0ad5c78b2a652) [189b7016…](https://stellar.expert/explorer/testnet/tx/189b7016194f925d1eab0b69f10c0d60fd838ef6aaec369ad48ed35e86722e06) [85589125…](https://stellar.expert/explorer/testnet/tx/855891251336f69afe1f8fc75bec196a224edebf83fd0221f521d642f0b1464b) [cbe495c8…](https://stellar.expert/explorer/testnet/tx/cbe495c836c0e5357c74972295436d5e8455941b2b4c5943f36884ccdbe8307d) | 18:43 to 19:03 |
| NFR-5a, Layer 2 | `kill -9` five times: ten answers, ten payments, together 0.0089328 | [061b769e…](https://stellar.expert/explorer/testnet/tx/061b769ecbaf240585fdf2a734f5ff2078a0905a9076dfcf901b620ba0ae90a9) [ce07ed8c…](https://stellar.expert/explorer/testnet/tx/ce07ed8c5fb7258972876da7bfaed9e3ca00d8697c11ada4d01b98b9e93ec5a1) [0ffcddd7…](https://stellar.expert/explorer/testnet/tx/0ffcddd793186aa5a43c33f6103a8b4c6bd1acb0c8029d0549ba7f3910a132b8) [39f24e00…](https://stellar.expert/explorer/testnet/tx/39f24e0020de45c973549506d1bf1c6533ec3ecc08c84589a00291dfa57fcb59) [5377fec9…](https://stellar.expert/explorer/testnet/tx/5377fec9f783967c4aeaf0e14f54fa7506b3ab4de1d658ec492872399b4dfc98) [2ab7fbdb…](https://stellar.expert/explorer/testnet/tx/2ab7fbdbd349d3a9238738fadf94125d99e62cea182303b4f2a1a47e6f5cda44) [e7f9ab00…](https://stellar.expert/explorer/testnet/tx/e7f9ab00c025174c6ec50643e42f17a995863019065916822753118e42283fa1) [494ca2fe…](https://stellar.expert/explorer/testnet/tx/494ca2fe2db92d70ebe170c4e6937035d5a598fc882ef473c5f3846bcc702a6a) [d200ba7f…](https://stellar.expert/explorer/testnet/tx/d200ba7fb77e87f4ae18e1b4b0c6e6b7ec241be12d4a7c1cf23178bffe303aa8) [64ade800…](https://stellar.expert/explorer/testnet/tx/64ade80000364acbcdee9c442f3516a7b50d86185a30de13d45718d7e59f5487) | 18:44 to 18:47 |
| NFR-5b, Layer 1 | Two questions at once: both paid, 0.0003069 and 0.0001324 | [cb7a7d7d…](https://stellar.expert/explorer/testnet/tx/cb7a7d7de6c6f8960bb311fee7e737a74fa970a2d388b65c5a88d3e8be730d48) [5ee0c925…](https://stellar.expert/explorer/testnet/tx/5ee0c925ace6fdc5d3b06bafca413923b2810ba4ce85070de63b7574c7f8c290) | 18:37 |
| NFR-5b, Layer 2 | Two questions at once, three times: six payments, together 0.0053806 | [e93e0988…](https://stellar.expert/explorer/testnet/tx/e93e0988cc2e951ec46a2c2f883d516e6522799feea615b37cc8f2b92bd811ab) [8d544f5b…](https://stellar.expert/explorer/testnet/tx/8d544f5b313e32fe2ebfe9ec1a6185819c895714eff717242d2842e9063d7ddb) [995d56eb…](https://stellar.expert/explorer/testnet/tx/995d56ebf6963619a53807c8e7ecf2ba475954706ff0ab0ad28d5843a5dc688e) [d5f04c15…](https://stellar.expert/explorer/testnet/tx/d5f04c152e2ba5f4c60173690e400087f5ddf1ce7388ac8d63be50e55b9e389d) [1d37ad1e…](https://stellar.expert/explorer/testnet/tx/1d37ad1e808350515c3e48df5b1a70edae6c666a951756a8b286189f09780f43) [4261d2ff…](https://stellar.expert/explorer/testnet/tx/4261d2ff021f2740395724016aab1127e184a3cccb60c7db2b3c7f3e175f4c36) | 18:47 |
| NFR-5c, Layer 1 | Two wallets at once: 0.0003069 and 0.0003073 | [fee68d9f…](https://stellar.expert/explorer/testnet/tx/fee68d9f90b3d68588471a23f2ccf25cbcf74b0d3f37316d126c7bd491bc6f35) [5b850cf3…](https://stellar.expert/explorer/testnet/tx/5b850cf3021f27d40e3a9c17cd86bc68bbfca0719b5111503ddefe5326e47f02) | 18:37 |
| NFR-5c, Layer 2 | Two smart accounts at once: 0.0118225 and 0.0008972 | [cf05ee80…](https://stellar.expert/explorer/testnet/tx/cf05ee80678c7dde57abac88ec00d52ca9b332bf276476ecfd324c5bafd22fa9) [f52e67c4…](https://stellar.expert/explorer/testnet/tx/f52e67c4b4b3392b64467c2e3fd98fa9e19a1ebe026ab21753cc38fa644bddaf) | 16:08 |

---

## 12. Checks that are not in the plan

The testers also tried 215 things that no row above asks for. ATTACK, CONTRACT and EXTRA are from the first round, and what failed there was run again in the second, except EXTRA-5, EXTRA-19 and EXTRA-27, which a tester ran again only in the fifth round. BUSY, BREAK and START are from the second round, and BREAK-E, PAGE and L1-BY-HAND from the third. START-F, START-22-HOME, BREAK-OWN-2, DB-RIGHTS, PY-VERSIONS, NO-NETWORK, FR-15-DEMO-L2, L2-PROOFS, L2-PROVE-CAP and PROVE-CAP-MAINNET are from the fourth. G1, G2, MONEY, README-TX, GRANT-GATEWAY-BUSY, PAGE-RELOAD-L1, EXTRA-27b, REFUSE, CANCEL, LOG-QUESTION and PAGE-SAMPLE are from the fifth. H-01 to H-24 are from the sixth, which tested Layer 3.

### The first and the last runs

| ID | What was tried | Result |
|---|---|---|
| FIRST-CONTACT-L2 | A new clone with only the README to go by: `python3 demo.py --smart-account` | Pass, 137 seconds. Each of the seven transactions does what the printed line says |
| FINAL-TEST | `python3 demo.py --test` at the end of each round | Pass on the branch `pitch`, the code of `main` at `78c9589`, run by the release manager on 29 December at 01:38 UTC: 398 tests in 21 seconds. On GitHub's runners at `78c9589`: 398 on Ubuntu and macOS, and 390 with 8 skipped on Windows, each with Python 3.11 and 3.13. Before that, 382 at `489404d`, 364 at `4952b6e`, 365 at `858e592`, 198 at `4590991`, 197 at `56c4412` and 138 at `64b7a73` |
| FINAL-DEMO | `python3 demo.py --smart-account` at the end of each round, and `python3 demo.py` at the end of the second | Pass: 62 seconds at `750c075`, and 28.5 at `56c4412`. In the first round, an answer left open by an interrupted demonstration was paid once |
| FR-15-DEMO-L2 | `python3 demo.py --smart-account` in a new clone, after the demonstration of Layer 1 | Pass: two answers paid, and the payments above the budget and to another address failed on Stellar with errors 3221 and 3245 |
| L2-PROOFS | Layer 2: `--keep-grant`, `--prove-recipient`, `--cancel`, and `--prove-cancelled` before and after it | Pass: error 3245 on Stellar. Before the cancel `--prove-cancelled` reports a problem, after it the rule is gone |
| L2-PROVE-CAP | Layer 2: `--keep-grant`, then `--prove-cap` | Pass: error 3221 on Stellar. A first try stopped, because the tester used the same keys in several runs at once |
| PROVE-CAP-MAINNET | The passphrase of the main network, with every command that starts or proves something | Pass: each refuses to start, without a traceback |
| PAGE-MJS | `node page.mjs` in `tests/browser`, Layer 2 | Pass: all 17 lines |
| PAGE-ALLOWANCE | `node page.mjs allowance`, Layer 1 | Pass |
| PAGE-REMOVE-MIDWAY | `node page.mjs remove-midway`: access removed while an answer is on its way | Pass |
| PAGE-LATE-BUDGET | `node page.mjs late-budget`: a budget that arrives during **Remove access** | Pass: but this test does not look at the budget that the page shows, see BREAK-E4 |
| L1-BY-HAND | The page of Layer 1, step by step: sign in, allow, ask, cancel, ask | Pass: every number is the one on Stellar |
| G1-DEMO | A fresh clone without keys, only `PORT` changed: `python3 demo.py` | Pass at `69a8ece`: ready after about 90 seconds. It signed in, allowed 0.10, paid 3075 and 1328 units to the receiving address, set the allowance to 0 and was refused with a cap of 0. Each printed transaction did on Stellar what the text says |
| G1-DEMO-L2 | `python3 demo.py --smart-account` in the same folder | Pass at `69a8ece`: two answers paid, 115050 and 225 units. A payment of 884726 units with 884725 left failed on Stellar with error 3221, and one to the gateway's own address with error 3245. The rule was removed, and the next question refused with a cap of 0 |
| G1-TEST | `python3 demo.py --test` in that clone | Pass at `69a8ece`: 284 passed in 18.5 seconds. Not run offline |
| G1-SMOKE-L1 | Section 3, steps 2 to 7, on the page in Chrome, Layer 1 | Pass at `69a8ece`: the paid row of 0.0003069 equals the 3069 units on Stellar, balance and cap are lower by exactly that, and after the cancel the gateway answers 402 |
| G1-SMOKE-L2 | The same with a smart account and Chrome's simulated passkey | Pass at `69a8ece`: the row of 0.0116927 equals the 116927 units on Stellar, balance and budget are lower by exactly that, and after access was removed the gateway answers 402 |
| G2-PROVE-L1 | Layer 1, five times: `--keep-grant`, a question with `examples/chat.py` stopped at once with Ctrl+C, then `--prove-cap` | Pass at `69a8ece`: five of five ended with exit code 0 after 9 to 15 seconds, and each proof failed on Stellar with error 9. Three times it first said that it waits for the payment of an earlier answer. Each interrupted answer was paid once |
| G2-PROVE-L2 | The same five times with `--smart-account` | Pass at `69a8ece`: five of five, after 8 to 14 seconds, and each proof failed on Stellar with error 3221. Each interrupted answer was paid once |
| G2-RECIPIENT | After that, `--smart-account --prove-recipient` | Pass at `69a8ece`: the payment to another address failed on Stellar with error 3245 |
| G2-CANCELLED | `--prove-cancelled` before and after `--cancel`, in both layers | Pass at `69a8ece`: before the cancel in Layer 1 it reports a problem and ends with exit code 1. After the cancel, with the gateway off, error 9 in Layer 1 and error 3000 in Layer 2. The proofs sent nothing |
| MONEY | The tester's own count over seven folders: paid rows against transfers on Stellar | Pass at `69a8ece`: 85 paid rows and 85 transfers to the receiving addresses, with the same hash, payer and amount. Nothing was paid twice or without a row. One more row is unpaid and still owed, because access was removed right after that answer |
| README-TX | All eight transactions of the README's table, looked up on Stellar's RPC server | Pass at `69a8ece`: status, function, amount, addresses and error numbers are as written |

### Attacks on the link between a wallet and a smart account, and the contracts

| ID | What was tried | Result |
|---|---|---|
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
| ATTACK-15 | A rule whose budget renews every two minutes, not every 24 hours | Pass at `654e8da`: refused, like every other period that is not a day. Fail at `a315eb0`: accepted, and shown as a daily budget |
| FR-15c-short | A budget that renews every 24 ledgers, about two minutes: used up, then asked again | Pass: refused, and two minutes later paid without a new grant |
| CONTRACT-1 | The smart account's program is on testnet, with the hash in DEV 6.3 | Pass |
| CONTRACT-2 | The passkey verifier runs the program named in the kit's deployment record | Pass |
| CONTRACT-3 | The verifier for the gateway's key does too | Pass |
| CONTRACT-4 | The daily budget policy does too, and has no admin or upgrade function | Pass |
| CONTRACT-5 | The recipient policy runs the program named in docs/project/DECISIONS.md, and has no admin or upgrade function | Pass. It was not built again from its source |
| CONTRACT-6 | The issuer of Circle's testnet USDC is an ordinary account, used only when `DEMO_MODE` is `false` | Pass |

### A busy or broken testnet

A program of the tester stood between the product and Stellar's server. In the second round, each case ran with both demonstrations and on the page of Layer 2. In the third, BUSY-4 to BUSY-6 ran on the page only.

| ID | What was tried | Result |
|---|---|---|
| BUSY-1 | The first two sends of every transaction are refused with "try again later" | Pass: everything worked at the first try |
| BUSY-2 | The first two sends are accepted, but the transaction gets lost | Pass: everything worked at the first try |
| BUSY-3 | Every transaction arrives, but the reply to its sender is lost | Pass at `4590991`: both demonstrations and both pages worked at the first press. Fail at `5a1222c`: both demonstrations stop and call a transaction missing that is on the ledger. On the page, three presses made three smart accounts and showed none. The gateway's own payments were right |
| BUSY-4 | No transaction arrives for some minutes | Pass at `69a8ece`, tested again independently, on the page in both layers, with every transaction of the gateway thrown away for four and a half minutes: the refusal says that the payment for an earlier answer did not get through on Stellar, names the AI cost and the highest network fee, and says to repeat the request. With the network back, that answer and the next were paid once each. Fail at `4590991`: after five minutes without a payment, the refusal still blames the wallet and the permission, and both were fine. The open answer was paid once when the network was back. Corrected in `7fed9c0` |
| BUSY-5 | Every transaction arrives 70 seconds late | Fail at `4590991`: three minutes later, the time that the page asks to wait, it still showed a budget of 0.00 with 0.10 open, and a second **Allow** left two budgets open. The page never said "Cancelled" too early, and the question was paid once. Being fixed |
| BUSY-6 | Stellar's server has no room for a third of all simulations | Pass at `4590991`: with a third refused, **Allow** and **Remove access** worked in 12 of 12 presses each. With two thirds refused: 3 of 4 and 2 of 4, and the page said which had failed. Fail at `5a1222c`: on the page, **Remove access** worked in 4 of 90 presses and **Allow** in 4 of 33. The page said so each time. Both demonstrations finished |
| GRANT-GATEWAY-BUSY | The gateway loses Stellar at the moment in which it has to link a new budget | Pass at `69a8ece`: "The budget is on Stellar, but the gateway did not accept it. …", and the page names the open budget beside 0.00. With Stellar back, **Allow** again closed the lost one. The sentence is long and says "Nothing was charged for this request", although no question was asked |

### Attempts to break the payments and the page

BREAK-1 to BREAK-6 happen while a payment is being sent again, because its first sends got lost. BREAK-E1 to BREAK-E27 are from the third round.

| ID | What was tried | Result |
|---|---|---|
| BREAK-1 | The owner of the smart account removes the gateway's access | Pass: the payment failed on Stellar and took nothing. After a new budget it was paid once |
| BREAK-2 | The owner replaces the budget by 0.05 | Pass: the payment failed on Stellar, and was paid once under the new budget |
| BREAK-3 | The gateway is stopped, or killed with `kill -9` | Pass: six questions, six payments |
| BREAK-4 | Two questions arrive at once | Pass: one was answered and paid, the other got 429 after 15 seconds and was not charged |
| BREAK-5 | The wallet links another smart account | Pass: each account lost exactly its own payments |
| BREAK-6 | Layer 1: the user cancels, or lowers the cap to 0.00001 | Pass: both payments failed on Stellar and took nothing. After a new approval each was paid once |
| BREAK-7 | Layer 1: payments with every reply lost, with every send lost, and 70 seconds late | Pass: seven questions, seven payments |
| BREAK-8 | The page in two tabs: a smart account with a budget in the first, then **Create smart account** and **Remove access** in the second | Pass at `4590991`: the second tab uses the account of the first, and makes no other. Fail at `654e8da`: "Cancelled. The gateway can take nothing more." But the budget of the first account was still open, and the next question was paid from it |
| BREAK-9 | The same with one wallet in two browsers | Pass at `4590991`: each browser removed its own budget, and named the account of the other one. Fail at `56c4412`: as in BREAK-8 |
| BREAK-10 | The same button pressed in two tabs while testnet is busy | Fail at `654e8da`: the second tab says that its transaction may still go through, although it never can. Nothing was done twice. Known limit |
| BREAK-11 | The page reloaded while a step was waiting for Stellar | Fail at `4590991`: nothing was done twice, but afterwards the page shows a budget of 0.00 with 0.10 open. Pass at `654e8da`: each step could be done again, and only one budget stayed open. But the page does not show what arrived in the meantime. Being fixed |
| BREAK-12 | All data of the site cleared after the account was made | Pass: the page says that this browser has no smart account for the wallet. The account and its test money are out of reach |
| BREAK-13 | Only the site's database in the browser (IndexedDB) cleared | Pass at `4590991`: the page says that it can no longer change the account, and why. The budget stays open. Fail at `654e8da`: **Allow** and **Remove access** fail for good, with a message from inside a library |
| BREAK-14 | **Remove access** pressed while the budget's own transaction is still on its way, on a slow testnet | Pass at `4590991`: the page waits for the late budget and removes it. Fail at `5a1222c`: "Cancelled. The gateway can take nothing more." Nine seconds later the budget opened on Stellar |
| BREAK-15 | A payment still open when Stellar's server no longer keeps that time, as after seven days (imitated) | Pass: it was not charged again. When the old ledgers could be read, it was collected once |
| BREAK-16 | Two gateways started in one folder, four times at the same instant | Pass: exactly one ran, and the other stopped with a plain message |
| BREAK-17 | The page of Layer 1 in the cases BUSY-2, BUSY-3 and BUSY-5 | Pass: it never claimed to have cancelled when it had not. With every reply lost it calls an allowance unconfirmed that is on the ledger, as in BUSY-3 |
| BREAK-E1 | The amount changed from 4.00 to 0.10 after **Allow** was pressed, in both layers | Pass at `69a8ece`, tested again independently: "Allowed up to 4.00 (in any 24 hours)", the number is 4.00, and Stellar has 40000000 units. Fail at `4590991`: "Allowed up to 0.10", but the gateway may take 4.00. The number beside it was right. Corrected in `937304a` |
| BREAK-E2 | Access removed in one tab, then a new budget allowed in another | Fail at `4590991`: the first tab shows the new budget and keeps the sentence "Cancelled. The gateway can take nothing more". Known limit |
| BREAK-E3 | One wallet in two browsers, and the second one gets the newest budget | Pass at `69a8ece`, tested again independently, only by the browser test and not by hand: the first shows 0.00 and says that the gateway's key has a budget which the number does not include, after a reload or a step. Fail at `4590991`: the first shows a budget of 0.00, although its own of 0.10 is still open. Corrected in `c8a18d5` |
| BREAK-E4 | The page reloaded before it says that a budget is allowed | Pass at `69a8ece`, tested again independently: within 10 seconds the page says, beside 0.00, that the gateway's key has a budget that the number leaves out. Allowing 0.05 closed the lost budget. In the first seconds nothing is said yet. Fail at `4590991`: the budget is open, but the page shows 0.00 and no notice. **Remove access** finds it. Corrected in `c8a18d5` |
| BREAK-E5 | **Remove access** pressed, signed out at once, and another wallet signed in, in both layers | Pass at `69a8ece`, tested again independently: the page of the second wallet said nothing about the first for 20 to 30 seconds, showed its own 0.07, and its question was paid from it. Fail at `4590991`: the page of the second wallet says "Cancelled", but its own budget is open, and its next question was paid. Corrected in `c8a18d5` |
| BREAK-E6 | A budget on a smart account, then the same folder started as Layer 1, and the allowance cancelled | Pass at `69a8ece`, tested again independently: "Cancelled. The gateway can take nothing more from this wallet." That is true of the wallet. The rule of the smart account was still open, and the page does not mention it. Fail at `4590991`: "Cancelled. The gateway can take nothing more." But the budget of the smart account is still open. Corrected in `c8a18d5` |
| BREAK-E7 | A server that answers from the time before the budget (imitated) | Fail at `4590991`: "There was nothing to remove", with 0.10 open. The public server gave no such answer in 264 questions. Known limit |
| BREAK-E8 | Two accounts in the form for a stopped gateway: access removed from one, then the other chosen | Pass at `69a8ece`, tested again independently: after the second account is chosen, the sentence about the first is gone. The second still had its rule on Stellar, and **Remove access** removed it. Fail at `4590991`: "Cancelled" stays, although the chosen account has an open budget. Corrected in `c8a18d5` |
| BREAK-E9 | The same budget of 0.0125 allowed twice, with a question after each | Fail at `69a8ece`, as at `4590991`: 0.0173031 was paid within half a minute, and 0.0168633 within 35 seconds in the third round. Each new budget starts its own 24 hours, and the page does not say so. Known limit |
| BREAK-E10 | All data of the site cleared while the wallet is kept, with 0.10 open | Fail at `69a8ece`: half corrected. The page now adds that the access ends by itself, but still says "Only the browser that made it can remove that access", in that very browser. After a second account was allowed and removed, it says only "Cancelled", while the first still had an open rule. At `4590991` it said only the first sentence. Open |
| BREAK-E11 | The gateway gets a new key while a budget for the old key is open | Fail at `4590991`: "There was nothing to remove." But the old key can still take the budget, only to our receiving address. Known limit |
| BREAK-E12 | Two browsers, and the first removes its access | Fail at `69a8ece`, smaller than at `4590991`: the second still says that the gateway uses another smart account, and that only the browser that made it can remove access. **Remove access** there no longer claims that access is open. Known limit |
| BREAK-E13 | The passkey declined at every place where the page asks for it | Pass: every sentence was true. With three budgets open, the page shows only the one in use |
| BREAK-E14 | Buttons pressed in odd orders, and several times at once | Pass: the last sentence was true every time |
| BREAK-E15 | The page left while a budget is on its way, then the Back button | Pass at `69a8ece`, tested again independently: the other budget is named, and **Remove access** removed both. Fail at `4590991`: as in BREAK-E4. Corrected in `c8a18d5` |
| BREAK-E16 | The gateway stopped during **Allow**, during **Remove access** and right after an answer | Pass: the open answer was paid once. But "The gateway cannot be reached" covered "Cancelled" at once |
| BREAK-E17 | The computer's clock ten minutes fast, four minutes fast, 2.6 minutes slow and ten minutes slow | Pass: nothing false was said. With the last one no step works, and the page does not name the clock |
| BREAK-E18 | **Remove access** in a second browser before the gateway has answered | Pass: true, but the page does not name the account of the first browser |
| BREAK-E19 | The gateway accepts a budget, but its reply is lost | Pass at `69a8ece`, tested again independently: "The budget is on Stellar, but the gateway did not confirm it." The number was right, and the next question was paid from it. Fail at `4590991`: "The gateway did not accept it", and the next question was paid from it. Corrected in `c8a18d5` |
| BREAK-E20 | The browser offline during each step | Pass: every sentence was true. The budget shown afterwards was that of BREAK-E4 |
| BREAK-E21 | **Allow** pressed again while the first one is still on its way, 70 seconds late, in both layers | Pass at `69a8ece`, tested again independently, with the first one 65 seconds late: "This step was not done. … But an earlier step is not confirmed. It may have gone through, or still do so." The open budget was shown after it arrived. Fail at `4590991`: "Nothing was granted." Seconds later the first budget was open. Corrected in `c8a18d5` |
| BREAK-E22 | The same with **Remove access** | Pass at `69a8ece`, tested again independently: "There was nothing to remove: the gateway has no access to this smart account." True on Stellar. Fail at `4590991`: "Not cancelled", although the access was already removed. Corrected in `c8a18d5` |
| BREAK-E23 | The gateway's test money arrives 70 seconds late | Pass: the page says to try again, and the second try gave exactly 5 |
| BREAK-E24 | The passkey deleted from the device | Pass: "Not cancelled. Try again." The first is true, the second cannot help |
| BREAK-E25 | Layer 1: **Cancel permission** while an **Allow** is still on its way | Pass: every sentence was true, and the late one could not enter any more |
| BREAK-E26 | Signed out right after a question, then another wallet signed in | Pass at `69a8ece`, tested again independently, in Layer 1: no question, no answer and no row of the other wallet. Fail at `4590991`: the second wallet sees the first one's question and answer. Corrected in `c8a18d5` |
| BREAK-E27 | The passkey declined for **Remove access** while a question is being answered | Pass. At `69a8ece` the words "Not cancelled" stay when the answer arrives. At `4590991` nothing false was said, but the answer took them away |
| PAGE-RELOAD-L1 | Layer 1: the page reloaded during **Allow**, and the tab closed during **Cancel permission** | Pass at `69a8ece`: after signing in again, the cap followed Stellar within 10 seconds, 0.10 and then 0.00 |

### The code broken on purpose

One change at a time in a copy of the code, then `python3 demo.py --test`. Pass means that a test noticed it.

| ID | What was tried | Result |
|---|---|---|
| BREAK-CODE-1 | A payment that failed on Stellar counts as paid | Pass: noticed |
| BREAK-CODE-2 | Open payments are not finished after a restart | Pass: noticed |
| BREAK-CODE-3 | The fee credit is given twice | Pass: noticed |
| BREAK-CODE-4 | An unpaid answer no longer blocks its wallet when Stellar was away | Pass: noticed |
| BREAK-OWN | 76 other changes | Fail at `2cbbe33`: two are still not noticed: `demo.py` does not end a gateway that ignores the stop signal, and a payment is looked for only once after each sending. In the second round it was 30. Open |
| BREAK-OWN-2 | 33 more changes | Fail at `69a8ece`: of twelve changes that earlier rounds found unnoticed, three are noticed now, among them the one by which an answer could be paid twice (`7d6621e`). Nine are still not noticed. Also not noticed, new: `prove_cap()` no longer waits for the payments that were sent. That one is corrected in `bb02dc3` (commit `1755f32`), tested again by the engineer. Not a pass until a tester repeats it. At `2cbbe33`, nine of 33 were not noticed. Open |

### Start and stop

| ID | What was tried | Result |
|---|---|---|
| START-1 | The first run as a background job that writes to a file, then one `kill` | Pass: the lines appear as they happen, and `kill` also ends the gateway |
| START-2 | Ctrl+C at nine moments of the first run | Pass: every next run went on |
| START-3 | `kill` at nine moments of the first run | Pass: every next run went on |
| START-4 | `kill -9` at nine moments of the first run | Pass: the last run served the page. pip or npm can go on working in the folder for a while |
| START-5 | Ctrl+C at 13 moments of the demonstration with new keys | Pass: every next run went on |
| START-6 | `kill -9` at 13 moments of the demonstration with new keys | Pass at `2cbbe33`: eight tries, no traceback. While the set-up of the killed run was still working, the next run said so and stopped. Fail at `654e8da`: one next run ended in a traceback, because the set-up of the killed run was still working. The run after it worked |
| START-7 | Ctrl+C, `kill`, or the window closed during an answer that takes 30 seconds | Pass: the answer was lost and not charged, or it was paid once |
| START-8 | `kill -9` of `demo.py` while it serves the page | Pass at `2cbbe33`: the gateway still stays, but the next run says that one is running, and what to do if its window is gone. It does not name the process. Fail at `56c4412`: its gateway stays, and the next run says to press Ctrl+C in a window that no longer exists |
| START-9 | `kill -9` of the gateway alone | Pass: `demo.py` ends, but without a word. The next run works |
| START-10 | The window closed while the page is served | Pass: nothing stays behind, and the next run works |
| START-11 | Two starts at the same instant in a new folder, ten tries | Pass at `2cbbe33`: four tries. One start serves, the other ends with one sentence. Fail at `56c4412`: a traceback in one try, a message that does not name the cause in seven, and in two both said that they serve the page. The next run always worked |
| START-12 | Two starts at the same instant in a finished folder | Pass at `2cbbe33`: five tries. One start serves, the other ends with one sentence. Fail at `5a1222c`: one gateway runs, but both windows say that they serve the page |
| START-13 | Another program takes the port just before the gateway does | Pass at `2cbbe33`: three tries. The start ends with "address already in use", and does not announce the page. Fail at `56c4412`: the other program's page is announced as ours, or the message says to wait a minute |
| START-14 | `data/` belongs to another user, as after a first run with `sudo`, or cannot be written | Pass at `2cbbe33`: one sentence that names the file and the command `sudo chown`. For Python 3.14 see START-F4. Fail at `56c4412`: a traceback, and no word on what to do |
| START-15 | The same for `.venv`, `.env` or the whole folder | Pass at `2cbbe33`: one sentence that names the file and the command `sudo chown`. Fail at `56c4412`: a traceback. After the repair the next run works |
| START-16 | The database cannot be written, or the disk is full, while the gateway runs | Pass: the question gets 500 and is not charged, and the gateway goes on when it can write again. The message does not name the cause |
| START-17 | A folder with spaces, Arabic letters, brackets and an apostrophe in its name | Pass |
| START-18 | `.env` with Windows line ends, quotes, spaces, empty lines, or `PORT` twice | Pass: all read correctly |
| START-19 | `export PORT=...` in `.env` | Pass at `2cbbe33`: read correctly. Fail at `56c4412`: ignored without a word |
| START-20 | A `.venv` made by hand with Python 3.13: with pip, without pip, and by uv | Pass |
| START-21 | A `.venv` made by hand with Python 3.10 or 3.9, or a file with that name | Pass at `69a8ece`, tested again independently, only the file named `.venv`: one sentence, no traceback. Fail at `2cbbe33`: an environment of Python 3.10 or 3.9 is made again and works, but a file named `.venv` still gives a traceback on every run. Corrected in `1d43721` |
| START-22 | The Python that made `.venv` is gone, as after an upgrade (simulated) | Pass at `2cbbe33`: `.venv` is made again, and the page is served. Fail at `56c4412`: every run ends in a fatal error of Python. Nothing says to delete `.venv` |
| START-23 | Another user of the computer opens the finished files | Pass: the files with keys are closed. The database can be read: wallets, amounts and times, but no questions and no tokens |
| START-24 | Another user of the computer reads the keys while they are being made | Pass at `2cbbe33`: in three first runs that user could open none of the files. Fail at `5a1222c`: in three first runs that user got a testnet key from 8 of 9 files |
| START-25 | The finished folder renamed, and `demo.py` started from another folder | Pass |
| START-26 | No network in the first two runs | Pass: each stops with the reason. With the network back, the same command works |
| START-27 | The disk full during the first run | Pass: it stops with the reason, once at the end of a traceback. With enough room the same command works |
| START-28 | `HOST` empty, `localhost`, `0.0.0.0`, or an address that does not exist | Pass: it serves the page, or stops with a message |
| START-29 | `data/`, `.env`, `web/dist` or `node_modules` deleted | Pass: made again, or a plain message says what to do |
| START-30 | `PORT` changed in `.env.example` before the first run | Pass at `2cbbe33`: `demo.py` and the gateway both use the new port. Fail at `56c4412`: the gateway uses the new port, but `demo.py` waits at port 8000. The next run works |
| START-22-HOME | The same with only the folder of Python changed in `.venv/pyvenv.cfg` | Pass: `.venv` was made again |
| DB-RIGHTS | The rights of `data/`, its files and `.env` in a new clone (Linux) | Pass: closed to other users, the database too |
| PY-VERSIONS | Python 3.14, 3.10 and 3.9 | Pass: with 3.14 the first run and all 251 tests work. The older ones are refused with the version that is needed |
| NO-NETWORK | No network at all: a first run, all later steps, `--cancel` and `--prove-cap` | Pass: each stops with the reason, and says to check the internet connection. `--cancel` worked when the network was back |
| START-F1 | The Layer 1 version `0d09459` run, then the same folder updated to `2cbbe33` | Pass: the same keys and database served both demonstrations |
| START-F2 | The same update while the old gateway still runs, and another `PORT` | Fail at `2cbbe33`: a second gateway starts on the same database without a word. Known limit |
| START-F3 | The rights of `data/` after that update | Fail at `2cbbe33`: still open to other users of the computer: wallets, amounts and times, but no keys. Known limit |
| START-F4 | `--cancel` with Python 3.14 when `data/` belongs to another user, in both layers | Fail at `2cbbe33`: "There is nothing to cancel", but the permission is open. Corrected in `bd1710e` |
| START-F5 | Only `data/gateway.db` belongs to another user | Fail at `2cbbe33`: a traceback, without the name of the file. Open |
| START-F6 | `.venv` is a link to an environment elsewhere that has no pip or an old Python | Pass at `69a8ece`, tested again independently, with a link to a folder with a file in it, and with a link that leads nowhere: one sentence that says to remove the link, no traceback, and the file is still there. Fail at `2cbbe33`: `demo.py` deletes everything in the linked folder, then ends in a traceback. Corrected in `1d43721` |
| START-F7 | `0d09459` ended with `kill -9` right after an answer, then the update | Pass: both open answers were paid once |
| START-F8 | `kill -9` at eight moments while `.venv` is made or made again | Pass: the same command at once served each time |
| START-F9 | Two `--test` and a `--cancel` at once in a new folder, and a start after Ctrl+Z | Pass: one works, the others stop with one sentence |
| START-F10 | The lock files deleted or damaged by hand | Fail at `69a8ece`, as at `2cbbe33`: a damaged `data/demo.lock` gives a traceback on every run. The part with deleted locks was not repeated: at `2cbbe33`, with another `PORT`, a second gateway started. Open |
| START-F11 | `.env` is a link to a file elsewhere | Pass: it works, but `demo.py` replaces the link by a file of its own without a word |
| START-F12 | `kill -9` while npm installs, then the same command at once | Fail at `69a8ece`: four of four tries ended with npm's ENOTEMPTY and "Building the page failed". The README now says to wait a minute after `kill -9`. At `2cbbe33` it was two of three tries, and the run after it served. Open |
| START-F13 | `kill -9` while the accounts are made, then the same command at once | Pass: the next run says that another start is still setting up the folder |

### What else a stranger might meet

| ID | What was tried | Result |
|---|---|---|
| EXTRA-1 | 31 requests with wrong, missing or odd JSON | Pass: 400 each time |
| EXTRA-2 | Very long tokens, and tokens with odd characters | Pass: 401 |
| EXTRA-3 | 22 unknown paths, wrong methods and path tricks | Pass: 404 or 405, and no file of the project |
| EXTRA-4 | The same question ten times at once from one wallet | Pass: three answered and paid once each, seven got 429 |
| EXTRA-5 | 45 or 90 questions at once from one wallet | Pass at `69a8ece`, tested again independently, with 45: four were answered and paid once in Layer 1 and three in Layer 2, the others got 429 at once, and `/healthz` answered within 0.028 seconds all the time. The 429 names a wrong cause: REFUSE-BURST. Fail at `64b7a73`: with 45 the gateway stood still for everybody for 14 seconds, and at `a315eb0` with 90 for 30 seconds. The payments were right. Corrected in `0b9d48a` |
| EXTRA-6 | The gateway or the demonstration started twice on one port | Pass: a plain message, and nothing disturbed |
| EXTRA-7 | Two gateways started from one folder, on two ports | Pass at `654e8da`: the second one stops with a plain message. Fail at `64b7a73`: one answer was paid twice, in three tries out of three |
| EXTRA-8 | `.env` with Windows line endings, in a folder with a space in its name | Pass |
| EXTRA-9 | A folder with an Arabic name | Pass |
| EXTRA-10 | `.env` with a byte-order mark, or in UTF-16 | Pass at `654e8da`: the mark does no harm, and UTF-16 gets a plain message. Fail at `a315eb0`: a setting on the first line was ignored without a word, or a traceback |
| EXTRA-11 | A system without the `python3-venv` package | Pass at `64b7a73`: a plain message. At `a315eb0` a traceback |
| EXTRA-12 | Ctrl+C in the first two seconds of the very first run | Pass at `654e8da`: the same command goes on. Fail at `64b7a73`: every later run stopped until `.venv` was deleted by hand |
| EXTRA-13 | Python 3.9 | Pass at `654e8da`: it says "Python 3.11 or later is needed". Fail at `64b7a73`: a traceback |
| EXTRA-14 | Python 3.11.15, 3.12.3 and 3.14.6, and Node 22.12.0 | Pass: the full demonstration with 3.11.15, only the automated tests with the other two, and only the build of the page with this Node |
| EXTRA-15 | `--prove-cap`, `--prove-cancelled` and `--cancel` before the first demonstration | Pass at `64b7a73`: a plain message. At `a315eb0` a traceback |
| EXTRA-16 | A mistyped `GATEWAY_SECRET` | Pass at `64b7a73`: the value is not shown. At `a315eb0` it was printed in full |
| EXTRA-17 | Wrong values in `.env`, such as `PORT=abc` | Pass at `2cbbe33`: a plain message each time, for a wrong `PAYMENT_METHOD` too, before anything is installed. Fail at `64b7a73`: tracebacks, and one did not name the setting |
| EXTRA-18 | Three people ask for a throwaway test wallet at the same moment | Pass at `654e8da`: in three tries, each of the nine wallets got its test money. Fail at `a315eb0`: two were told that Stellar cannot be reached. A second try signed them in without money and did not say so |
| EXTRA-19 | The gateway's account has no XLM left for fees | Pass at `69a8ece`, tested again independently, in Layer 1: the refusal says that the payment for an earlier answer did not get through on Stellar, and the log names `txINSUFFICIENT_BALANCE`. With XLM back it was paid once. Customers still wait 67 to 70 seconds for each refusal, and "Repeat your request" cannot help until the owner adds XLM. Fail at `a315eb0`: nothing was lost or paid twice, but customers waited 69 seconds and were told to check their own wallet. Corrected in `7fed9c0` and `e01944b` |
| EXTRA-20 | A faulty server between us and Stellar: lost replies, silence, outages | Pass: seven answers, seven payments |
| EXTRA-21 | Stellar away before and during the demonstration | Pass: a plain message. The next run paid the open answer once |
| EXTRA-22 | An app that hangs up right after asking | Pass: one row, one payment |
| EXTRA-23 | A real grant that ran out | Pass: the cap reads 0, and the question gets 402 |
| EXTRA-24 | Another program on the port that does not speak HTTP | Pass at `56c4412`: a plain message. Fail at `a315eb0`: a traceback |
| EXTRA-25 | `http_proxy` is set, without an exception for localhost | Pass at `654e8da`: the full demonstration works. Fail at `a315eb0`: "Something is already running", although nothing was |
| EXTRA-26 | Odd input on the page, and the width of a phone | Pass |
| EXTRA-27 | An AI company answers 200 with something that is not JSON | Pass at `69a8ece`, tested again independently, with a web page, a web page named JSON, nothing, a list and null in place of OpenAI's and Anthropic's answer: 502, a failed row and no charge each time. Valid JSON with holes is EXTRA-27b. Fail at `a315eb0`: 500 instead of 502, and no failed row. Nothing was charged. Corrected in `1e500a0` |
| EXTRA-28 | 103 paid rows of five gateways compared with Stellar, and their costs worked out again | Pass: no difference, except the double payments of EXTRA-7 |
| EXTRA-29 | The automated tests and the demonstration at the end of the first round, at `64b7a73` | Pass: 138 tests |
| EXTRA-30 | A computer clock that is two minutes slow | Pass at `654e8da`: it stops before anything is sent, and names the clock. Fail at `64b7a73`: no payment succeeded, and the messages named other causes. With the right clock, the open answer was paid once |
| EXTRA-31 | The branch `main`, which a plain `git clone` gives | Pass: the demonstration finished. At that time, `main` had only Layer 1 |
| EXTRA-27b | An AI company answers with valid JSON that has holes: an empty `usage`, a choice without a message, or `content` null | Fail at `69a8ece`: 500 `internal_error`, a traceback in the log and no failed row. ARCHITECTURE.md asks for 502 when no token counts come back. Nothing was charged, and the question is not in the traceback. Corrected in `bb02dc3` (commit `9f04bac`), tested again by the engineer. Not a pass until a tester repeats it |
| REFUSE-CAP0 | A question with a cap of 0, in both layers | Pass at `69a8ece`: the refusal names the cap of 0.0000000, the 0.0120645 that the request could cost and the network fee in it, and says to allow a budget |
| REFUSE-CAP-SMALL | A question with 0.01 allowed, in both layers | Pass at `69a8ece`: the refusal names the cap and the 0.0120645 needed. Allowing exactly that amount worked |
| REFUSE-EMPTY | A question with 0.10 allowed and no money, in both layers | Pass at `69a8ece`: the refusal names the account that is empty, in Layer 2 the smart account, and says to add DUSD to it |
| REFUSE-UNPAID | Layer 1: the allowance cancelled during an answer, then a new question | Pass at `69a8ece`: the refusal names the AI cost of the unpaid answer and the highest network fee. Allowing exactly that sum paid the old answer once |
| REFUSE-BURST | Six questions at once from a wallet that never had an answer, each answer taking 20 seconds | Fail at `69a8ece`: five got 429 "The payment for your last answer has not settled yet." There was no last answer and no payment: the first question was still being answered. The advice to wait and try again is right. Corrected in `bb02dc3` (commit `82e7ece`), tested again by the engineer. Not a pass until a tester repeats it |
| CANCEL-UNREACHABLE | `--cancel` without a connection to Stellar, in both layers | Fail at `69a8ece`: "Not cancelled. The gateway's permission is still open." With an open permission that is true. After a cancel that had worked it says the same, and that is false: the program could not ask Stellar. Nobody loses money by it. Corrected in `bb02dc3` (commit `0e2d863`), tested again by the engineer. Not a pass until a tester repeats it |
| TWO-GATEWAYS | `python3 demo.py` in two folders at once, with the same port. Expected: the second does not let its customer ask the first folder's gateway. It says that another program has the port, perhaps this gateway in another folder | Engineer's result, repaired in `170b374`: before it, the second `demo.py` saw the first gateway answer and sent its customer there. Automated: `test_a_port_that_is_in_use_is_left_alone` and `test_a_port_that_was_taken_after_we_looked`; independent test pending |
| CANCEL-LOST | `--cancel` in Layer 1 while every transaction is thrown away | Pass at `69a8ece`: after 60 seconds "The cancel is not confirmed. The gateway's permission may still be open.", and exit code 1 |
| LOG-QUESTION | `OPENAI_LOG` and `ANTHROPIC_LOG` set to `debug`, with dummy keys and a stand-in for the AI companies | Pass at `69a8ece`: the word of the question is nowhere in the gateway's log or data, also when the answer failed. Without the gateway's setting, Anthropic's library prints the question once |
| PAGE-SAMPLE | The sample code copied from the page and run, in both layers | Pass at `69a8ece`: with the token in place it prints the answer, and the answer is paid. Without it: 401, with a sentence that says to sign in. The page does not say that the sample needs the `openai` library |

EXTRA-7 is the only failure in which somebody paid too much. These are the three answers that were paid twice in the first round:

| Request ID | First payment | Second payment |
|---|---|---|
| `req_cf6fed7e5a5ef049d84d20e6` | [9b109496…](https://stellar.expert/explorer/testnet/tx/9b1094966508cc51f5c87dd55e99f7fc3357c3568731e01eb27eb4766cf641fc) | [7f115897…](https://stellar.expert/explorer/testnet/tx/7f115897cf56144be212213919b17bfdcb292561bdca767fb73ce493e3f2572c) |
| `req_f4bae69e0f7adaa3f5d9fb1d` | [823dba04…](https://stellar.expert/explorer/testnet/tx/823dba0411c9f5d14eaddc2df253a95acebd9ec3e4d1510ce2942bd1fcb79f9b) | [066d59bc…](https://stellar.expert/explorer/testnet/tx/066d59bc343852811b5f227e5b0eef9cdce0858762ae499f8e86e8f4631cf01d) |
| `req_1f0302f2bb620b4dac7b8566` | [da068d4a…](https://stellar.expert/explorer/testnet/tx/da068d4aaa26cd9895719defdf55fc2644cf105bb335821d6a087267c4da65cc) | [c7108609…](https://stellar.expert/explorer/testnet/tx/c71086091d05625e86e7b68ab9c014aa361d554e6119afae4af6b7501deb7966) |

### Layer 3: money, prices and feeds that fail

Tester H, sixth round, at `4952b6e`, on testnet with DUSD in place of USDC. Gateway 2 of the tester reached Stellar through the tester's own relay, which could fail, delay or rewrite only the reads of the two price feeds: "relay" below means that.

| ID | What was tried | Result |
|---|---|---|
| H-01 | Money in XLM, worked out by hand, against the row and the ledger | Pass: Money in XLM, by hand. 4 tokens in and 44 out at 0.10 and 0.50 dollars per million are 0.0000224 dollars. Divided by the saved price 0.11182478206155 that is 2003.1 units, rounded up 2004. Fee: the estimate of 23807 stroops, one to one. Total 25811. The row says 0.0002004, 0.0023807 and 0.0025811, and the ledger moved 25811. Same for the demo's row (8 in, 44 out, price 0.111613369063: 2043 + 23807 = 25850) and for a row with a credit (1977 + 23807 - 14775 = 11009). [006119df…](https://stellar.expert/explorer/testnet/tx/006119dfcba9fd3839413d11a7869672a29662977f5728054a537b5dde6f0f29) [aa4f0a7f…](https://stellar.expert/explorer/testnet/tx/aa4f0a7fce74cf1558770e10588da2ae5e4642947b24ca52b6e81aa0d1cb9ec5) [b8b22beb…](https://stellar.expert/explorer/testnet/tx/b8b22beb0e0ae67f7b25cef6f4bd3d7a5afbd929f8cdf713eb47c44f4762a148) |
| H-02 | Money in DUSD, worked out by hand, against the row and the ledger | Pass: Money in DUSD, by hand. 7 in and 44 out: 227 units. Fee 24129 stroops times 0.111613369063 is 2693.1, rounded up 2694. Total 2921, and the ledger moved 2921. Next row: 225 + 2694 less a credit of 1651 (14796 unused stroops times the price, rounded down) is 1268, and the ledger moved 1268. [213f0ca0…](https://stellar.expert/explorer/testnet/tx/213f0ca076d7fc9619b6e04105f997b29e7887dee1d8c03a6338ea28c41246b3) [5610d95b…](https://stellar.expert/explorer/testnet/tx/5610d95b2a16787fbb2e8a8304a5d3b6bf94040db42c110ed1ff56219f1d333e) |
| H-03 | Money in EURC, worked out by hand, two answers only | Pass: Money in EURC, by hand, two answers only. First: 4 in and 44 out are 0.0000224 dollars, divided by 1.0671551079173 is 209.9, rounded up 210. Fee 24130 stroops times 0.11182478206155 divided by 1.0671551079173 is 2528.5, rounded up 2529. Total 2739, the ledger moved 2739 EURC, and the EURC balance fell from 0.0993379 to 0.0990640. Second (from the page): 213 + 2529 less a credit of 1550 is 1192, the ledger moved 1192, and the balance fell to 0.0989448. [89b2b9a4…](https://stellar.expert/explorer/testnet/tx/89b2b9a40417d3cba17518e86d381b517f7eb60afc3f03e64df487a733b8848d) [84853aff…](https://stellar.expert/explorer/testnet/tx/84853aff6dae18193e552642c4902e1a3492925b18f085a5b5a8382504304cdc) |
| H-04 | The saved price and its time against Reflector's feed, read by the tester's own script | Pass: Saved price and `rate_time` against the feed, read by the tester's own script with `lastprice`: 0.111613369063 at 23:45:00, 0.11182478206155 and EURC 1.0671551079173 at 23:50:00, 0.11180256363569 at 23:55:00, 0.1116451945398 at 00:00:00. Every row carried exactly the price and time that was the newest at its charge. RedStone's XLM price 0.11157047 was within 0.23% |
| H-05 | A price that is too old, or dated ahead, before the question | Pass: A stale price before the question, with the relay moving the time of Reflector's price: about 895 seconds old was accepted and paid, 910 seconds old got 503 price_unavailable, 75 seconds ahead got 503, about 15 seconds ahead was accepted. With PRICE_MAX_AGE_SECONDS=1 the real feed was refused (FR-20a). No row and no charge for the refused ones. [4e08ce7b…](https://stellar.expert/explorer/testnet/tx/4e08ce7b276d7f75889bda21b6434fa9d25f5810e4c67fe823a5e2d65b9af2fc) [fcd01664…](https://stellar.expert/explorer/testnet/tx/fcd01664991524cb52ceb84179b7cc5ea230f0161d5ac73910afe66eb0060b21) |
| H-06 | A price that is fresh when the request is accepted and too old at the charge | Pass: A price that is fresh when the request is accepted and 2000 seconds old at the charge (relay): the answer was charged at the earlier price 0.11180256363569 with that price's time 23:55:00, 11018 units, and the ledger moved 11018. [3dcf7aa6…](https://stellar.expert/explorer/testnet/tx/3dcf7aa6074461bfa3c21b4059deaf883a01b5384c4c64e21f255eeec83db575) |
| H-07 | The feed unreachable during a request | Pass: The feed unreachable during a request (relay answers 503, or a failed simulation): XLM got 503 price_unavailable at once, with no row. The dollar was answered in 0.14 seconds and paid 3070 units with the fixed price 0.118 and no `rate_time`. [4fa67128…](https://stellar.expert/explorer/testnet/tx/4fa67128c47bc4ee26943cacad2faa4f055bbde7269dd26c9d4dbe574eeb886b) |
| H-08 | The feed reachable when the request is accepted and unreachable at the charge | Pass: The feed reachable when the request is accepted and unreachable at the charge: charged at the earlier price with its time, 11018 units on the ledger. [a2c84ddc…](https://stellar.expert/explorer/testnet/tx/a2c84ddc2d7d509cd2e05aa3c4985a633ea175de72805ef024886358f73e7e91) |
| H-09 | The feed unreachable when the gateway starts | Pass: The feed unreachable when the gateway starts: the log says "Only dollars can be paid until the next start", /config lists only DUSD, XLM and EURC get 400 "The asset must be one of: DUSD. There were no prices for other assets when it started.", and the dollar is paid. [c150c4db…](https://stellar.expert/explorer/testnet/tx/c150c4db46b3f2f1e582d547482e688fd0799b3780c526337293b154ee82034c) |
| H-10 | The feed slow: 6 seconds for each price read | Pass: The feed slow (6 seconds for each price read): a dollar request was answered after 2.13 seconds instead of 0.14 and was paid at the fixed price, and XLM got 503 after 2.0 seconds. Slower by the 2 seconds of the time limit, never failed. [726440ef…](https://stellar.expert/explorer/testnet/tx/726440ef3637550c5de47cc275f771b12b58b9a8b032f8a9598d992c7145491d) |
| H-11 | The price 1.5% lower at the charge than when the request was accepted | Pass: The price 1.5% lower at the charge than when the request was accepted: charged at the new price 0.11012552518115, AI cost 2016 units instead of 1986, by hand 2015.9 rounded up, and the ledger moved 11048. [e6ed8544…](https://stellar.expert/explorer/testnet/tx/e6ed854413873c8be8647c4667696688bc7b13f891d7ce1a99b2ae648652f0ac) |
| H-12 | Reflector's XLM price 3% above RedStone's before the question, and halved only at the charge | Pass: Reflector's XLM price 3% above RedStone's before the question: 503 price_unavailable, and the relay's log shows that RedStone was read before the refusal. Reflector's price halved only at the charge: the two sources disagree, and the answer was charged at the earlier price, 11018 units. [4ebc18d9…](https://stellar.expert/explorer/testnet/tx/4ebc18d94018b4a4cbcbcbcf72454aa4cc42e2ba84458233adc0eb113c8d1f54) |
| H-13 | A dollar request while Reflector's XLM price is five times too high | Pass at `489404d`, tested again independently: repeated by tester I as I-1a, with the same wrong price from the relay. 200, and the row has `xlm_usd` 0.118 and no `rate_time`: the fee of 24129 stroops was converted at the fixed price, 2848 units, total 3070 by hand, in the row and on the ledger, and the gateway read no feed for the request. With that price XLM and EURC were refused with 503 (I-1b, I-1c). [89346b0d…](https://stellar.expert/explorer/testnet/tx/89346b0d3d80030bd9437ba04d0a68d21e8d69813b5e44c09453bae4c576b45c). Fail at `4952b6e`: A dollar request while Reflector's XLM price was five times too high (relay): accepted, and the fee was converted at 0.55901281817845, with no comparison with RedStone. The gross fee was 0.0013489 DUSD instead of 0.0002698, the ledger moved 11966 units instead of about 1175. [c8e010f8…](https://stellar.expert/explorer/testnet/tx/c8e010f8885ce9acf232bcefa8926a7e2bbf8d89ed3d5601ef7ef21d7dc0da33) [d1ef5a69…](https://stellar.expert/explorer/testnet/tx/d1ef5a69f9b5011911d1a4ae8b14ce4592ba69275ffabbf9ee7d589d39092d36). Corrected in `a3eea5b` |
| H-14 | A debt in XLM, then a request in dollars | Pass: A debt in XLM, then a request in dollars. The tester stopped the gateway right after an XLM answer, cancelled the XLM permission on Stellar and restarted: the row became unpaid with contract_error_9. Questions in DUSD and in XLM both got 402 unpaid_balance, "An earlier answer is still unpaid: 0.0002022 XLM plus a network fee of up to 0.1000000 … It will be collected first." After a new permission in XLM, a question in DUSD was answered: first the debt was collected in XLM (11054 units, at the saved price because the feed counted as stale), then the answer was paid in DUSD (1418 units). One payment each. [3cda8700…](https://stellar.expert/explorer/testnet/tx/3cda87009d2e93e4fc25a3c67a2a61f6134da903a5ff636dd89b16c5a045f38a) [4beb7a15…](https://stellar.expert/explorer/testnet/tx/4beb7a1517812b264170ea03789b433405b66c8222eda976230031fead97124e) [c2d4ee42…](https://stellar.expert/explorer/testnet/tx/c2d4ee42ed10cfbb59b11c651e28d817a041a41fe25f2f26f9386b24be8ad99d) [d2ef9520…](https://stellar.expert/explorer/testnet/tx/d2ef9520879c7b278c4fcf7bb9e15037e92641582b5c6f01a2c7bfc7383f4a98) |
| H-15 | The XLM cap exactly at the highest cost, and one unit below it | Pass: The XLM cap at the highest cost. The gateway named 0.1050818 XLM for a two-letter question with one output token. By hand: 82 tokens in at most and 1 out are 779 units, plus 1000000 for the fee, times 1.05, rounded up: 1050818. With a cap of 1050817: 402 insufficient_permission, "Your remaining cap is 0.1050817 and this request could cost up to 0.1050818 XLM". With 1050818: answered and paid 9086 units. [7a592d71…](https://stellar.expert/explorer/testnet/tx/7a592d71457eac003798856508b2057ddee08a91a62035d5a0666aebcef5a0f0) [f10da12e…](https://stellar.expert/explorer/testnet/tx/f10da12ef5bbac1e850c504099e2e343d4408606687b1a82676402fe89eae78b) [d949a03a…](https://stellar.expert/explorer/testnet/tx/d949a03af7bebb681f3002f79f442ecefb19b30523fbb9c4432438833028e220) |
| H-16 | The header `X-Payment-Asset` with wrong, empty and doubled values | Pass: The header with `xlm`, `BTC`, an empty value, `XLM, DUSD` in one line, and `dusd`: each 400 invalid_request naming the three assets, no row. /v1/usage?asset=BTC: the same 400. The header sent twice is note 5 in section 11 |
| H-17 | EURC from a wallet without a trustline | Pass: EURC without a trustline: the approve of 0.10 EURC is accepted by Stellar, usage shows balance 0 and cap 0.10, and the question gets 402 insufficient_balance: "holds 0.0000000 and this request could cost up to 0.0110114 EURC, of which 0.0104788 is the network fee, with 5% added … Add EURC to this account." The amount is right by hand (82 + 104788, times 1.05). The sentence does not say that a trustline is needed first, see note 6 in section 11. [ea3d89cc…](https://stellar.expert/explorer/testnet/tx/ea3d89cc831d0d8483c6e2d6ad726d142d1f06847a5b02ca97122a301aa81ee5) |
| H-18 | Layer 2 with the header `X-Payment-Asset` | Pass: Layer 2 with the header: /config lists only DUSD, and `X-Payment-Asset: XLM` or `EURC` gets 400 "The asset must be one of: DUSD. With a smart account, only the dollar can be used." With `DUSD` the request goes on to the usual check |
| H-19 | Questions at the same moment in three assets from one wallet, and five at once in XLM | Pass: Three questions at the same moment in EURC, XLM and DUSD from one wallet: all three answered, after 0.3, 5.3 and 10.1 seconds, one after the other. Three paid rows, one transaction each, and each balance fell by exactly its row's total. Five questions at once in XLM: three answered and paid 11039 units each, two got 429 previous_charge_pending, and the balance fell by exactly 33117. [89b2b9a4…](https://stellar.expert/explorer/testnet/tx/89b2b9a40417d3cba17518e86d381b517f7eb60afc3f03e64df487a733b8848d) [0e9d2e8b…](https://stellar.expert/explorer/testnet/tx/0e9d2e8bce6e7e781103d7ce050b31ace6e7b2c1c333cf14cc18887bf848dc0d) [99d207da…](https://stellar.expert/explorer/testnet/tx/99d207da3807380fbb46a27325b56742df61c575175ce649363e481328bbb8c7) [22e21869…](https://stellar.expert/explorer/testnet/tx/22e21869f823084e4bc550360b6e5a621529a2c9da02192a73bd3f5a31393919) [5cc4bf17…](https://stellar.expert/explorer/testnet/tx/5cc4bf1784c3abaf97416d3c7590472612228c22e89a684f53009f3605c268fa) [ca71a9b8…](https://stellar.expert/explorer/testnet/tx/ca71a9b868a5a02ba8be6273593250e5ed2d38bebac9c8460e6de4e1174f8336) |
| H-20 | The gateway killed a moment after an XLM answer, before its payment | Pass: The gateway killed (SIGKILL) a moment after an XLM answer, before its payment, and started again: the log shows the row paid 19 seconds later, once, 11036 units at the price of that moment (0.11180256363569, 23:55:00, AI cost 2004 by hand). The wallet's balance fell by exactly 11036. [4b07d8b8…](https://stellar.expert/explorer/testnet/tx/4b07d8b8a2ded68cd0d276c3c75b37eacffbf8cc457e6d5f32341aeaf4591436) |
| H-21 | `python3 demo.py --keep-grant`, then `python3 demo.py --cancel` | Pass: `python3 demo.py --keep-grant`, then `python3 demo.py --cancel` while the gateway ran: "Cancelled directly on Stellar, without the gateway, in dollars and in XLM" with two links. Looked up by RPC: approve of 0 on the DUSD contract and on the XLM contract. Read from the ledger afterwards: the customer's allowance is 0 in DUSD, EURC and XLM. [5a8aa452…](https://stellar.expert/explorer/testnet/tx/5a8aa4524cbee8f1def5c39a51995373c7fc4f8ab9863299aba574109791e8a6) [a9d99f02…](https://stellar.expert/explorer/testnet/tx/a9d99f02f5dc009a676e54cade5331571191c7e897fd14c1c60263e6b0253171) |
| H-22 | Whether the gateway's own XLM and the XLM it is paid are kept apart | Pass: The gateway's own XLM and the XLM it is paid. The tester's reader of the XLM payment: the transaction's source, which pays the network fee of 9032 stroops, is the gateway's account GAYW2D…HNNT, and the 25811 units go from the user to the receiving account GDTMMX…673Q, a different account whose key the gateway does not read (NFR-3d). [0e9d2e8b…](https://stellar.expert/explorer/testnet/tx/0e9d2e8bce6e7e781103d7ce050b31ace6e7b2c1c333cf14cc18887bf848dc0d) |
| H-23 | A data folder of `main`, used by `layer3` | Pass: An old data folder. A second clone ran `main` (`3f689c5`) with `demo.py --keep-grant`, then the same folder was switched to `layer3` (there `858e592`, not `4952b6e`) and started: the receiving account got its EURC trustline, the two old rows show with the fixed price and no time, the old fee credit of 1745 units was used, and new answers were paid in DUSD (1171 units) and in XLM (25796 units). The database has the same columns in both branches (gateway/store.py is unchanged). [1b722f25…](https://stellar.expert/explorer/testnet/tx/1b722f25572764f65b60eb0153513313f9a4907a823bfbbfbb603abec232b987) [e85379b5…](https://stellar.expert/explorer/testnet/tx/e85379b57f03cdfe353186d2dd54068976cba6da793aa82d0f3f5f6439b0dbc1) |
| H-24 | Whether the sentences about XLM and EURC are true | Pass: The sentences in XLM and EURC, apart from the four being changed. True as far as the tester could check: "0.50 XLM for seven days" (approve of 5000000 until ledger +120960), the demo's price sentence, the page's line "1 XLM = $0.111824, published at …" (cut, not rounded, to six decimals), "This balance is what you can spend … that part is left out" (FR-19e), "of which 0.1000000 is the network fee, with 5% added" and the unpaid sentence. Not quite exact: notes 1, 6, 7 and 8 in section 11 |

### Layer 3: the retest of the repairs

Tester I, seventh round, at `489404d`, on testnet with DUSD in place of USDC, from fresh clones. The code is that of `7890e10`, the last commit of the repairs, and of `258c879`. "Relay" means the tester's own, as in the sixth round, which can also multiply RedStone's price. "Looked up by RPC" means Stellar's RPC server. The tester had no EURC, so no payment in EURC was made.

| ID | What was tried | Result |
|---|---|---|
| I-1a | H-13 again: a dollar request while Reflector's XLM price is five times too high | Pass: H-13 repeated: the relay multiplied Reflector's XLM price by 5 (0.554 against RedStone's 0.11097652) and the tester's wallet asked once in DUSD. 200 in 0.15 s, and the row has `xlm_usd` 0.118 and no `rate_time`: AI cost 222 units (2 tokens in, 44 out), fee 24129 stroops times 0.118 = 2847.2, rounded up 2848, total 3070 by hand, in the row and on the ledger (transfer_from of 3070 DUSD, looked up by RPC). The relay's log shows that the gateway read no feed for this request. [89346b0d…](https://stellar.expert/explorer/testnet/tx/89346b0d3d80030bd9437ba04d0a68d21e8d69813b5e44c09453bae4c576b45c) |
| I-1b | The same wrong price, and a request in XLM | Pass: Same wrong price, the same wallet asked in XLM (cap 3 XLM, balance 9998 XLM): 503 price_unavailable in 0.15 s, 'There is no recent price for this asset that we can trust. Nothing was charged for this request. Try again in a few minutes, or pay in DUSD.' No row. The reason is the comparison: the relay's log shows Reflector's price (rewritten) and then RedStone's being read, and nothing after. |
| I-1c | The same wrong price, and a request in EURC | Pass: Same wrong price, the same wallet asked in EURC. It has a cap of 0.10 EURC and no trustline, so no EURC. 503 price_unavailable in 0.15 s, the same sentence, no row. The refusal comes before any balance check: with the true price the same wallet got 402 insufficient_balance a few seconds earlier (I-3a), and here the relay shows that the gateway read XLM at Reflector and at RedStone and stopped, without reading the EURC price. In the code the price is the first line of `require_cover`. [3b171b5c…](https://stellar.expert/explorer/testnet/tx/3b171b5cb1ab2a4b6ed3b4e6cc87af635de16a6518c636bc8495b0c3cacc2bbf) |
| I-1d | How long a dollar answer takes with a slow feed and with a dead one | Pass: Time of a dollar answer, 10 requests each, one after the other, each paid before the next (demo model, no delay): plain 0.13 to 0.16 s, mean 0.140. With the relay delaying every feed answer by 5 s: 0.13 to 0.16 s, mean 0.137. With the feed dead (relay answers 503, 5 requests): 0.13 to 0.15 s, mean 0.140. Paid 3.7 to 6.0 s after the question in all three. All 27 dollar rows in that gateway's database (these 25, I-1a and one more) have `xlm_usd` 0.118 and no `rate_time`. The relay logged no feed read at all during the 25 requests. That the relay's delay works: an XLM request under it got 503 after 2.01 s. Ledger: first row of each series, 1324 units each (221 + 2848 less a credit of 1745). [63d401b1…](https://stellar.expert/explorer/testnet/tx/63d401b12b55c7dc4ecbebf1813c7658108514804da1e931e05ac44578b65829) [cd3e36ac…](https://stellar.expert/explorer/testnet/tx/cd3e36acab549d43fa5488d0bd2fa329ddd767f9a6d0114153a50cf8fdd15d1e) [2e36f39c…](https://stellar.expert/explorer/testnet/tx/2e36f39c5c98709ec81de7e59175fba049fc5340bb913bf9a71cfa81b4193699) |
| I-2a | Reflector alone 3% lower at the charge | Pass: 5% rule, Reflector alone 3% lower at the charge (accepted at the true 0.11089081631011, model delayed 10 s, relay switched after 4 s): the row shows the saved price 0.11089081631011. AI cost 222 / 0.11089081631011 = 2001.97, rounded up 2002, fee 23807 stroops, credit 14775, total 11034 by hand, in the row and on the ledger. The saved price is used because Reflector alone then differs from RedStone by more than 2%, not because of the 5% rule: see I-2e, where both feeds move by 3% and the new price is used. [7803657b…](https://stellar.expert/explorer/testnet/tx/7803657beca372b7a4ca87c714eb11ffbb4763c3941a7a205bc941c2a9c6b011) |
| I-2b | Reflector alone 8% lower at the charge | Pass: Reflector alone 8% lower at the charge: the row shows the saved price 0.11089081631011, AI cost 2002 (at the new price it would be 2177), total 11034 by hand = row = ledger. [7d325650…](https://stellar.expert/explorer/testnet/tx/7d325650f05beb1eaf694b7be4cac79435bb08ce4b069c924ce1fc8536161d7f) |
| I-2c | Reflector alone 8% higher at the charge | Pass: Reflector alone 8% higher at the charge: the row shows the saved price, AI cost 2002 (at the new price 1854), total 11034 by hand = row = ledger. [f5e0cd4c…](https://stellar.expert/explorer/testnet/tx/f5e0cd4c74fd101312adeb442655c3460f32d179cf002ce7cdc6b918386548b7) |
| I-2d | Both feeds 4% higher at the charge | Pass: Both feeds 4% higher at the charge, so they still agree: the row shows the new price 0.11532644896251. AI cost 222 / 0.11532644896251 = 1924.97, rounded up 1925, plus 23807 less the credit 14775: total 10957 by hand = row = ledger. [2a4777a7…](https://stellar.expert/explorer/testnet/tx/2a4777a7c56fd12bbee8e0d2768e7e00b86077e5c57e0d6b69da45d7b68e2440) |
| I-2e | Both feeds 3% lower at the charge | Pass: Added by the tester: both feeds 3% lower at the charge: the row shows the new price 0.1075640918208, AI cost 222 / 0.1075640918208 = 2063.9, rounded up 2064, fee 23807, no credit yet, total 25871 by hand = row = ledger. [4e3d2ea2…](https://stellar.expert/explorer/testnet/tx/4e3d2ea2b74b868103530bbcda50cbe1027adfcedeaaf0c1d419774722a5fcba) |
| I-2f | Both feeds 8% lower, and 8% higher, at the charge | Pass: Added by the tester, the 5% rule on its own: both feeds 8% lower at the charge, so they agree and only the 5% rule can refuse the price: the row shows the saved price, AI cost 2002, total 11034 by hand = row = ledger. Both feeds 8% higher: the same, saved price, 11034. [6566658d…](https://stellar.expert/explorer/testnet/tx/6566658d26252e2ab2090c071bc78c47663bf033dff0c8c54a83465c0b735ea2) [ea6cc2cb…](https://stellar.expert/explorer/testnet/tx/ea6cc2cb5ebdfd7a42f6df6d5d2f74bc901d106ff4bf1299723e953988b1d878) |
| I-2g | Both feeds just under and just over 5% away at the charge | Pass: Added by the tester, the edge. Saved price 0.11108884003927. Both feeds times 1.05 (0.11664328204123, a hair under 5% because the relay cuts the last digit): new price, AI cost 1904, total 10936. Times 1.051: saved price, 1999, total 11031. Times 0.953 (the saved price is 4.93% above the new one): new price 0.10586766455742, 2097, total 11129. Times 0.951 (5.15% above): saved price, 11031. So the 5% is measured from the lower of the two. Each by hand = row = ledger. A first try at times 1.05 was charged at the saved price of 00:30. The tester did not see the cause directly, but the feed read 15 seconds later gave Reflector's 00:35 price, 0.18% higher, and with it the step is 5.19%, so the saved price is right. [b1c5ed7f…](https://stellar.expert/explorer/testnet/tx/b1c5ed7fd73dfcf10414bf0f951ed093d47b8f0fb36e8b125ecb111b6f704578) [d099496c…](https://stellar.expert/explorer/testnet/tx/d099496cf245de26c4b18b8904eefd7c90a9050d668257a9e30b81989a7fdac6) [f436c3e6…](https://stellar.expert/explorer/testnet/tx/f436c3e622004c28acf28b1330fb17470c10b670d16b25208425bfbb0ccfd104) [cb20f320…](https://stellar.expert/explorer/testnet/tx/cb20f32064f6a06ba831d6148cda41aa926b6ec183089dc352d8197d7489308e) [227b269b…](https://stellar.expert/explorer/testnet/tx/227b269b72242a613772c7827d41a5125adbd5d95614987306a5e3706e94b253) [4f78f46c…](https://stellar.expert/explorer/testnet/tx/4f78f46cd7c655fbe984ed6a9f8675aec0dff8a992a63b15f63728340f3d047e) |
| I-3a | EURC from a wallet without a trustline: the corrected sentence | Pass: EURC asked by a wallet without a trustline (cap of 0.10 EURC granted on Stellar, true prices): 402 insufficient_balance, 'Your account GDJS...YCBB holds 0.0000000 and this request could cost up to 0.0111621 EURC, of which 0.0103829 is the network fee, with 5% added in case the price moves. Add EURC to this account, which first needs a trustline for EURC if it has none. A shorter answer lowers only the rest.' It names the trustline. The fee is right by hand: 0.1 XLM times 0.1108295960775 / 1.06742925472209 = 103828.5, rounded up 103829. [3b171b5c…](https://stellar.expert/explorer/testnet/tx/3b171b5cb1ab2a4b6ed3b4e6cc87af635de16a6518c636bc8495b0c3cacc2bbf) |
| I-3b | The corrected sentence for an unpaid answer, after a debt in XLM | Pass: The unpaid sentence. A second wallet asked in XLM, and the tester cancelled its XLM permission on Stellar while the model waited: the row became unpaid with contract_error_9. Its next questions, in DUSD and in XLM, both got 402 unpaid_balance: 'An earlier answer is still unpaid: 0.0002002 XLM plus a network fee of up to 0.1000000 XLM. Make sure your account holds enough, grant permission again, and repeat your request. It will be collected first.' The fee has its unit. The tester did not collect the debt afterwards. [c9dd40fc…](https://stellar.expert/explorer/testnet/tx/c9dd40fc834f161f25e3970554285a356b23cb489ca32218876ffb99fbb04878) |
| I-4a | `python3 demo.py` from a fresh clone | Pass: Fresh clone, no keys, only PORT changed: `python3 demo.py` finished by itself, eight steps, and stayed serving. Two dollar payments (3075 and 1328 units, fee at 0.118: 24130 stroops = 2848 units), the XLM permission, one XLM payment of 25865 units (2058 + 23807, price 0.110829 published at 00:25:00Z, which is what Reflector gave the tester), both permissions cancelled, step 8 refused with insufficient_permission ('remaining cap is 0.0000000 ... 0.0118000 is the network fee'). All seven transactions looked up by RPC: two approves, three transfer_from with these amounts to the receiving address, two approves of 0. [3dcb713f…](https://stellar.expert/explorer/testnet/tx/3dcb713f592963a027594511b6e10137d0b80874054c50503ed29aea602a2b23) [877a0124…](https://stellar.expert/explorer/testnet/tx/877a012477d4955f219bdb1bb7bd4286bb95ee05fe3a47571340d659f203b32b) [91d044c0…](https://stellar.expert/explorer/testnet/tx/91d044c0b2c879cd2470423fe780caac9a586af6b59b588171fa32e1471e694e) [cd6b99e7…](https://stellar.expert/explorer/testnet/tx/cd6b99e793fe70b65215ece9094c140d002d94aa08f74c36bed48659658263e3) [786e84cc…](https://stellar.expert/explorer/testnet/tx/786e84ccc4580f651bb08c934568796c581e0503ca259741f2e5c074e955d9d1) [6601a7e7…](https://stellar.expert/explorer/testnet/tx/6601a7e7fb72a507032e33ad9c9e7484ef036348ad894a3cb35662977ca24378) [e6710e6c…](https://stellar.expert/explorer/testnet/tx/e6710e6cf7a841147816dce1097b30462da41baf99d0ddf2ce333f59228a5eb1) |
| I-4b | `python3 demo.py --smart-account` from a fresh clone | Pass: Fresh clone, no keys: `python3 demo.py --smart-account` (software key in place of a passkey), eleven steps: smart account created, 5 DUSD received, rule added, linked, paid 118227 and 225 units from the smart account (fee at the fixed 0.118), a payment of 881549 units above the budget FAILED with error 3221, a payment of 5000 units to the gateway's own address FAILED with error 3245, rule removed, step 11 refused. All seven looked up by RPC, the two failed ones are FAILED on the ledger with those errors. [76f6bc94…](https://stellar.expert/explorer/testnet/tx/76f6bc9449664de8573fecf8c951460c1edf39ddb990d4067ca7a52e580e0c8d) [d3353b64…](https://stellar.expert/explorer/testnet/tx/d3353b64650f4810c65bab7caadbc52cf205be53fa698902206041d5331a9c64) [b8853cc2…](https://stellar.expert/explorer/testnet/tx/b8853cc2cee98be607b8e2ec8713092cc405870a0b563484860ff88271e3b130) [56999d87…](https://stellar.expert/explorer/testnet/tx/56999d875991498c63883358978dd668aab37388387861a802aba2c3f93403e9) [59259df3…](https://stellar.expert/explorer/testnet/tx/59259df34355bc5ef3d9441a9c543a979a31fccdfaeb3a9f9b82687e0edbf972) [3e148a39…](https://stellar.expert/explorer/testnet/tx/3e148a39f80e16198524857552cc48a667dc556222b847176abd6c2c4ef85840) [12efcd8d…](https://stellar.expert/explorer/testnet/tx/12efcd8d72aeebd3377f961ed706091cfef2e079384ef82651033129720bba18) |
| I-4c | `python3 demo.py --test` in the fresh clone | Pass: `python3 demo.py --test` in the fresh clone: 382 passed in 22.99 s. |
| I-4d | The default browser suite against Layer 2 | Pass: tests/browser `node page.mjs` (default suite, Chrome with its virtual authenticator in place of a passkey) against the Layer 2 gateway on port 8071: 18 tests and the start line, 'All passed' (FR-14a to FR-14f, FR-15b, FR-16b, FR-17a, FR-17c, FR-18b, L2-8a to L2-8e, L2-10a, L2-10b). The gateway was the one that `demo.py --smart-account` leaves serving after its eleven steps (`gateway.main --payment-method smart_account`), not a separate `--serve --smart-account` start. Its 24 transactions looked up by RPC: all SUCCESS (5 account creations, 7 rules added, 5 removed, 7 transfers). [827d6d52…](https://stellar.expert/explorer/testnet/tx/827d6d5245162f54d8bd38101c324ba36ab421a2f4e50dd0dad41fd99024bf4a) [61336cf7…](https://stellar.expert/explorer/testnet/tx/61336cf782cc227fee67ed3f16a50ab28c259efa6aa127eae03893696201b004) [b3f67d97…](https://stellar.expert/explorer/testnet/tx/b3f67d97fe0b1cd4735b1ce5150f902f76c211cd1bb3f80252600e7425636cfe) [01322679…](https://stellar.expert/explorer/testnet/tx/01322679b5bcae866230709fe1155d20a66eab4d36829535651036571062949c) [0af2e912…](https://stellar.expert/explorer/testnet/tx/0af2e9124f8957621e81a0b8e01d61d5286b41db498760a24485ac862d90b9b6) [97023251…](https://stellar.expert/explorer/testnet/tx/970232514a40ee6ee6846f5083351df255d49ac6025fd73f7ab8ffc63efa3ac9) [fb309334…](https://stellar.expert/explorer/testnet/tx/fb3093343e2073ae25b55522e7d69b2e80842995c3398120d433eca6a42f99d7) [2e3d66b3…](https://stellar.expert/explorer/testnet/tx/2e3d66b34c78327311926f9dd786e6ab7bb598465da2f6227fa5cde6eccfe76c) [d7c56fda…](https://stellar.expert/explorer/testnet/tx/d7c56fda2ac2559502821f2f615f9569a9679e37bbc7b478e3cbec79a6e8da3c) [8a08265f…](https://stellar.expert/explorer/testnet/tx/8a08265f0037b4c8c425487aa5d5ae22f64b0f5ff88464904052e935fe01fd82) [5e015eea…](https://stellar.expert/explorer/testnet/tx/5e015eea879f7075cadb4d02c7694eab851f83b93f8ae28853c0cc23bf6a38ae) [96086277…](https://stellar.expert/explorer/testnet/tx/96086277b47dbc2b6605f406aa244dc495f0cc50da456ef1733bf104846f340a) [d554442b…](https://stellar.expert/explorer/testnet/tx/d554442b3b446473a1a2099109b3f851552ad29e1adaa9aaca24d54616c1f35e) [af51985e…](https://stellar.expert/explorer/testnet/tx/af51985eda52112e3b2aad4424a028b056161dfb3dfbc800338b67b3f8256ab0) [79001581…](https://stellar.expert/explorer/testnet/tx/790015817cf9a2edcd3c9fa42751d679bc51f1aef1f67f7e52bd825eb349ddf0) [2a7c658b…](https://stellar.expert/explorer/testnet/tx/2a7c658b41694c0cd2f14bbaff52c517c57e7ffcaa0e11f4e17588356521926e) [69ff8214…](https://stellar.expert/explorer/testnet/tx/69ff82147170d63e08886fa829a183f6cee4b2460a7aa061345cd30442eeac97) [c9e736eb…](https://stellar.expert/explorer/testnet/tx/c9e736ebb32120361048705a01bc175f5ce7ccec8e8a8319bd4ea109014d3bb0) [ed1217ce…](https://stellar.expert/explorer/testnet/tx/ed1217ceff293f33189fac2559e13354c4402fbae443369d52f46785946938c9) [90798f99…](https://stellar.expert/explorer/testnet/tx/90798f99de925780091c7ccef6d53367e5ac2c656d1b9e7f112b330c3e08bd7e) [dd32859c…](https://stellar.expert/explorer/testnet/tx/dd32859cc2503ac127409bba07cae9a3f7d167cf228cbb39980396f9740f2c11) [6e3813fc…](https://stellar.expert/explorer/testnet/tx/6e3813fc180bf3c9bfcaefda5e7e4f14d02d08c6630148767bf15b9c72b9167a) [ca749992…](https://stellar.expert/explorer/testnet/tx/ca749992f42375586e36276ecf769b1a04526e9aefc7a2773010df17e8927517) [a2398a9b…](https://stellar.expert/explorer/testnet/tx/a2398a9b11dcb1f6279f71478181c88b9fbf1c56157126433dfa50f5aa510cec) |
| I-4e | The browser suite `assets` against Layer 1 | Pass: `node page.mjs assets` against the Layer 1 gateway on port 8070 (the one `demo.py` leaves serving): 'All passed' (FR-19a twice, FR-19d twice, L3-P1). Looked up by RPC: approve of 10000000 XLM, transfer_from of 25855 XLM, approve of 1000000 DUSD, transfer_from of 3075 DUSD (dollar fee at 0.118), approve of 0 on the XLM contract, transfer_from of 1330 DUSD after it, approve of 0 on the DUSD contract. [72153be2…](https://stellar.expert/explorer/testnet/tx/72153be21952ea195607374d1efee3bbceddec00cb2d9fdb9f6cc26fbfaa6616) [de53c2d2…](https://stellar.expert/explorer/testnet/tx/de53c2d2b2e09db9e51dfc52f4895a3f1d0deeab7d029d72caff7ebbf2a36ec3) [f7aeeef3…](https://stellar.expert/explorer/testnet/tx/f7aeeef3e83ff4cae6fae9efb780e0e1347f412477f9dac36ec790e0e3fbb33a) [ee24f017…](https://stellar.expert/explorer/testnet/tx/ee24f0179c427baed01590f232520647d3b9db169f15be30896b8c6f64a0bb07) [e4dd4963…](https://stellar.expert/explorer/testnet/tx/e4dd49637fd5a24479da202cd2f168c3669077dfe529847a77b144375140bc2f) [0c223ae4…](https://stellar.expert/explorer/testnet/tx/0c223ae41e6b35e920c95c5f93c9ee0bc796bcaa2d54a08836a9fd24e7fc86d9) [53a37bf2…](https://stellar.expert/explorer/testnet/tx/53a37bf2321e6dad85eee55018808283dbcd7bd0f9ce9f79e3278920a9249c99) |
| I-4f | The browser suite `stale-price` | Pass: `node page.mjs stale-price` against Layer 1 restarted with PRICE_MAX_AGE_SECONDS=1: 'All passed' (XLM refused with the sentence and nothing charged, the dollar still pays). Looked up by RPC: the two approves and one transfer_from of 3075 DUSD. There is no XLM payment. [79e8e08b…](https://stellar.expert/explorer/testnet/tx/79e8e08b9d5d7592418d9eeb51d06a981b8fc5560d4466aa89f54e887eade938) [c971b19c…](https://stellar.expert/explorer/testnet/tx/c971b19c69f56b5e042ed660fd2051237d40cf7cd24d13d7b8c985eea9192d88) [91600e1f…](https://stellar.expert/explorer/testnet/tx/91600e1f4091b87a79db673492430ac1b9da4412fa1a6add25e23503465623bc) |
| I-5 | The secret scan over all branches | Pass: Secret scan of TEST_CASES section 7 in the fresh clone, over all ten remote branches (179 commits with `--all`): both commands gave 0 results. Again after a fetch at 00:40, with `258c879` (184 commits): 0 and 0. The tester counted the matches and printed none. `git ls-files` has no .env, no data/ and no .db file, and `git status` was clean in all three clones at the end. |

### Shared payment: the engineer's runs on testnet

FR-22 at `10a420c`, on 29 December, 01:47 to 01:53 UTC, with the demo model. Run by the engineer who built it. **Independent test pending.** The release manager looked up every transaction with `getTransaction` and listed all payments to the receiving account in ledgers 6497040 to 6497200 with `getTransactions`: status, time, the fee charged, the function and the amount are from the ledger. The AI cost of 0.0001127, the fee credit, and that a row of the gateway matches each payment are the engineer's statements. The whole table is in [DETAILS.md](../docs/DETAILS.md#five-answers-one-payment-each-or-one-payment-for-all).

| ID | What was tried | Result |
|---|---|---|
| SP-1 | Layer 1, five answers, one payment each | Engineer's result; independent test pending: 0.0008387 DUSD paid, 46,665 stroops charged. Looked up by the release manager on Stellar's RPC server on 29 December at 02:05 UTC: five `transfer_from`, all SUCCESS, 01:48:21 to 01:48:41, 9,333 stroops each, amounts 3075, 1328, 1327, 1328 and 1329 units, which is 8387. [6d312f4a…](https://stellar.expert/explorer/testnet/tx/6d312f4ad03d07a94bcdca4c8a1c779d9733fa9e00c638bac08816e766873599) [da2ed83d…](https://stellar.expert/explorer/testnet/tx/da2ed83d02a0e578b52f01454f66e2e818e90263d9cb34b24a47ad3678a4580c) [878d9299…](https://stellar.expert/explorer/testnet/tx/878d929954f5857a1f428e9dbb9f01232c1946232e284a45ab5387883383a9a2) [ac94423a…](https://stellar.expert/explorer/testnet/tx/ac94423a4e946577371d52baadc616cf33af46d5a59364c5af93549afdfbc82e) [dcaa42e7…](https://stellar.expert/explorer/testnet/tx/dcaa42e74ffec0f4dafedafacb06fa54f9ca0f1a04723e790d3802feeca77350) |
| SP-2 | Layer 1, five answers, one payment | Engineer's result; independent test pending: 0.0003975 DUSD paid, 9,333 stroops charged. Looked up by the release manager on Stellar's RPC server on 29 December at 02:05 UTC: one `transfer_from`, SUCCESS, 01:47:56, 9,333 stroops, 3975 units. [b3c33517…](https://stellar.expert/explorer/testnet/tx/b3c33517ff0b68c67d1a367586068849161d2d6fda01a5247362f2aaf65d8b1a) |
| SP-3 | Layer 2, a new smart account, five answers, one payment each | Engineer's result; independent test pending: 0.0144548 DUSD paid, 1,191,543 stroops charged. Looked up by the release manager on Stellar's RPC server on 29 December at 02:05 UTC: five `transfer` from one account, all SUCCESS, 01:49:56 to 01:50:16, fees 896,945, 73,593, 73,631, 73,668 and 73,706 stroops, amounts 118227, 225, 8252, 8919 and 8925 units, which is 144548. [d0ab786a…](https://stellar.expert/explorer/testnet/tx/d0ab786a160f226b724b6b4400431ed6cafe46f71f55359ceabd0d132f854af7) [3b16c288…](https://stellar.expert/explorer/testnet/tx/3b16c28890962267c71ad6217c190f26863e2dafe7dc62025914c53b1702b107) [52634048…](https://stellar.expert/explorer/testnet/tx/5263404813a105d22bb73758da6f9cbeb57c569e5b51d88048210bf7e05cfbfb) [bb43bff3…](https://stellar.expert/explorer/testnet/tx/bb43bff32abdadac1106c3d0733e40af2e52b9a10547ab496882c38a17e1ef79) [2b8fa478…](https://stellar.expert/explorer/testnet/tx/2b8fa478fc624f8533bdc8e00effba3f59149215955383101303e7ca6f39374d) |
| SP-4 | Layer 2, a new smart account, five answers, one payment | Engineer's result; independent test pending: 0.0119127 DUSD paid, 896,945 stroops charged. Looked up by the release manager on Stellar's RPC server on 29 December at 02:05 UTC: one `transfer` from another account, SUCCESS, 01:49:21, 896,945 stroops, 119127 units. [a135c7f8…](https://stellar.expert/explorer/testnet/tx/a135c7f84c32cdb22d760e37f5219ff4913f36c26e0fbb838ee259ab228f925c) |
| SP-5 | Layer 2, the account of SP-3 again, five answers, one payment each | Engineer's result; independent test pending: 0.0044686 DUSD paid, 369,091 stroops charged. Looked up by the release manager on Stellar's RPC server on 29 December at 02:05 UTC: five `transfer`, all SUCCESS, 01:50:41 to 01:51:01, fees 73,743, 73,781, 73,818, 73,856 and 73,893 stroops, amounts 8930, 8933, 8936, 8940 and 8947 units, which is 44686. [16b97d7f…](https://stellar.expert/explorer/testnet/tx/16b97d7f79e86f3fa23bc552302c4737f82fdb5290a33b04f158193a23bbd8f1) [5827e17c…](https://stellar.expert/explorer/testnet/tx/5827e17c266ea254d80f0080f320ee9e654a2b313ba06a33b1bd189202e6a8d8) [2ed8e1ca…](https://stellar.expert/explorer/testnet/tx/2ed8e1ca11be64e8684313175450caaee6b94147e979991705b24dec28b121b1) [a1fb9623…](https://stellar.expert/explorer/testnet/tx/a1fb9623c020af99c37b1d608b9b54516c12a2877b9ff69b8759e5992c1fa18b) [ed89901f…](https://stellar.expert/explorer/testnet/tx/ed89901fd61e244cfb8e1254da4ace45cada2faeb392bbc2b75ff5ba570e4a91) |
| SP-6 | Layer 2, the account of SP-4 again, five answers, one payment | Engineer's result; independent test pending: 0.0001127 DUSD paid, the fee covered by a credit of 0.0011498, 73,591 stroops charged. Looked up by the release manager on Stellar's RPC server on 29 December at 02:05 UTC: one `transfer`, SUCCESS, 01:51:21, 73,591 stroops, 1127 units. [f19c6544…](https://stellar.expert/explorer/testnet/tx/f19c6544d37726bffbd89a32b8da39cac437faebed1660affab839506d049912) |
| SP-7 | Two answers in XLM, one payment | Engineer's result; independent test pending. Looked up by the release manager on Stellar's RPC server on 29 December at 02:05 UTC: one `transfer_from` on the XLM contract, SUCCESS, 01:51:46, 9,032 stroops, 27857 units. That it carried two answers is the engineer's statement. [a3390be6…](https://stellar.expert/explorer/testnet/tx/a3390be68ae3a986d3d2478c0605a2612647355b4f14e5572252ca4772e333e5) |
| SP-8 | One answer alone, paid by the timer with `PAY_AFTER_SECONDS=10` | Engineer's result; independent test pending. Looked up by the release manager on Stellar's RPC server on 29 December at 02:05 UTC: SUCCESS, 01:52:11, 9,333 stroops, 3075 units. The wait of 10 seconds cannot be seen on the ledger. [52f5ebd1…](https://stellar.expert/explorer/testnet/tx/52f5ebd15cf6bfa54f57664dc3a0e5fc48ffcc9a11385541f92b7ed0cd029738) |
| SP-9 | `kill -9` while 2 of 5 answers wait, then a restart | Engineer's result; independent test pending: paid once. Looked up by the release manager on Stellar's RPC server on 29 December at 02:05 UTC: SUCCESS, 01:52:46, 9,333 stroops, 3300 units. It is the only payment to the receiving account between SP-8 and SP-10. [06180472…](https://stellar.expert/explorer/testnet/tx/06180472dca52d72863610ee5c356005cfd641f5d8ad2e251587a77076d58efc) |
| SP-10 | `kill -9` after the hash was saved, then a restart | Engineer's result; independent test pending: paid once. Looked up by the release manager on Stellar's RPC server on 29 December at 02:05 UTC: SUCCESS, 01:53:16, 9,333 stroops, 3300 units. Two more payments of that wallet follow, of 676 and 703 units, at 01:55:41 and 01:56:01 (ledgers 6497136 and 6497140), which the engineer's report does not name. So the ledger alone does not show "paid once" for SP-9 and SP-10: that rests on the gateway's rows. [a09e4b30…](https://stellar.expert/explorer/testnet/tx/a09e4b302e4483ed1d6de84011ebc32e1cbad33345a4526e1d27dce021049a2d) |
| SP-11 | Not run by anyone | The browser suites with answers that wait; a payment for several answers in EURC on testnet; the timer and a crash with a smart account on testnet; more than five answers per payment on testnet; the demos with more than one answer per payment |
