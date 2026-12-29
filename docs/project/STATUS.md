# Status

Written 28 December 2026, and brought up to date on 29 December 2026 at 01:20 UTC, after Layer 3 was merged, at 03:52 UTC, after one payment for several answers was merged, and at 04:18 UTC, after the last fixes were merged. Everything is on Stellar testnet.

**`main` has all three layers** since 29 December, 01:02 UTC (`ec98fc2`). Layer 1 is the allowance, Layer 2 the smart account with a daily budget, and Layer 3 payment in EURC or XLM, with the allowance only. `main` also has every correction named in this file, among them those of `bb02dc3`. Since 29 December, 01:30 UTC (`78c9589`), it also has the branches `final-docs` (documents and the README's picture) and `final-fixes` (the repairs of three faults that the second review found in the code, [PLAN.md](PLAN.md#gate-b4-the-reviewers-result)). `layer1-verified` and `layer2-verified` are the states to go back to, and do not change.

**One payment for several answers is on `main`:** merged into `main` on 29 December 2026 at 03:47 UTC (`6cf938b`), after the lead's own run from a fresh clone (five demonstrations to their ends, 442 automated tests, a secret scan with no finding) and an outside review of the branch. Both are the lead's report. The review's scores are not recorded in the repository ([DECISIONS.md](DECISIONS.md#how-the-work-after-layer-1-was-organised)). It is FR-22 ([DECISIONS.md](DECISIONS.md#one-payment-for-several-answers)), switched off by default, and was built on the branch `shared-payment`. The gateway's part was built on 29 December, 01:32 to 01:58 UTC (`a1b7376`, `ec3b919`, `10a420c`). A demo command (`fe58df9`) and the page's part (`4733c69`) followed. The release manager ran `python3 demo.py --shared-payment` to its end at `e5e441b` on 29 December at 02:16 UTC: one payment for five answers ([e56303ca…](https://stellar.expert/explorer/testnet/tx/e56303caf90af013f37271bd44e017218ce65defe98a6ab4ef23e87d6aaa745e)), and 438 automated tests passed there. That run still asked a sixth question whose answer stayed owed. Since `0915d53` the command asks five questions only and ends like `python3 demo.py`, with the cancel and the refusal of the next request, so it leaves nothing owed ([why](DECISIONS.md#after-the-second-independent-test-of-the-shared-payment)). Before that, at `9601b72`, 429 automated tests passed with `python3 demo.py --test` on 29 December at 02:03 UTC, in 34 seconds, run by the release manager on Linux: the 398 of `main` and the 31 of `tests/test_shared_payment.py`. What the engineer ran on testnet, what the release manager looked up, and what nobody ran is in [TEST_CASES.md](../../requirements/TEST_CASES.md#shared-payment-the-engineers-runs-on-testnet).

**`main` is at `dc7e8d3` since 29 December, 04:13 UTC.** The lead merged the branch `last-fixes` then: the round after the outside review of the shared payment. It has eleven commits. In the code: the payment test double moved out of the production package (`e984021`), `requirements.in` (`ecc1f04`), the fee line of the shared demonstration, which now names the network fee before the credit (`d8fd381`), `examples/agent.py` (`ff030f1`), and the workflow with one macOS job (`39b28a8`). The other six are documents, among them the README in 1,346 words. Before the merge the lead ran `dc7e8d3` from a fresh clone without keys, from 03:59 to 04:11 UTC: `python3 demo.py` 8 steps, `python3 demo.py --shared-payment` 6 steps, `python3 demo.py --smart-account` 11 steps, 443 tests, ruff clean and both commands of the secret scan without a result. That is the lead's report ([GATE-3](../../requirements/TEST_CASES.md#the-leads-gate-runs-of-29-december)). Read by the release manager from GitHub's API: run [52444900428](https://github.com/yazanmuhsen/stellar-ai-gateway/actions/runs/52444900428) of `last-fixes` and run [52447098566](https://github.com/yazanmuhsen/stellar-ai-gateway/actions/runs/52447098566) of `main`, both at `dc7e8d3`, each ended with success on all five jobs (read at 04:14 and 04:18 UTC, without the jobs' logs). The branch `last-docs` follows with documents only, and is not on `main` yet.

**What remains:** two outside reviews of `main`, with one round of fixes between them, and the final report to the founders. The lead says that an outside review of `main` was running on 29 December at 04:14 UTC. [PLAN.md](PLAN.md#group-c-submission-readiness) has the steps.

**The independent test of the shared payment is done:** tester J, 29 December, 02:02 to 02:28 UTC, at `9601b72`, 42 rows, 38 Pass and 4 Fail ([TEST_CASES.md](../../requirements/TEST_CASES.md#shared-payment-the-independent-test)). The money was right in every run, and nothing was paid twice. The lead's decisions are in [DECISIONS.md](DECISIONS.md#after-the-independent-test-of-the-shared-payment): the decisions were made on 29 December at 02:55 UTC. Three Fails are accepted and stated: with N answers per payment a wallet can take up to N answers in each asset without paying (J4.19); the timer does not try a failed payment again (J4.17); and the gateway pays what waits before a request that is not covered, which in dollars is followed by a refusal that does not mention the payment (J3.5: kept as built, because in XLM and EURC that payment can let the request through, which the engineer ran on testnet). One is repaired: the default demonstrations start their gateway with one answer per payment whatever `.env` says (J7, `167f005`). The three accepted rows stay Fails.

**The second independent test is done:** tester K, 29 December, 02:52 to 03:10 UTC, at `178e718` (code `167f005`), 29 rows, 28 Pass and 1 Fail ([TEST_CASES.md](../../requirements/TEST_CASES.md#shared-payment-the-second-independent-test)). It covered the demo command and its variants, the page with answers that wait, and the repairs; the money was right to the unit in every run, and the repair of J7 passed (K3.1 to K3.3). The Fail, K1.7: a demo run that followed a `--shared-payment` run collected the owed sixth answer without saying so. One repair came after this test (`0915d53`, [DECISIONS.md](DECISIONS.md#after-the-second-independent-test-of-the-shared-payment)): the demonstration asks no sixth question and leaves nothing owed, and the 405 message names no method. No tester has run it. The lead has, in the gate run at `6cf938b` on 29 December, 03:22 to 03:46 UTC: a second run of `--shared-payment` collected nothing from the first, and K1.7 counts as a Pass since then, on the lead's result ([GATE-1](../../requirements/TEST_CASES.md#the-leads-gate-runs-of-29-december)). Not tested by either tester: a shared payment in EURC, a real model, a real passkey, and Windows and macOS beyond the automated tests. At `491bc37`, which has the code of `167f005`, `python3 demo.py --test` passed 442 tests on 29 December at 02:38 UTC, run by the release manager on Linux, and at `0915d53` 442 again on 29 December at 03:18 UTC (the commit changed tests, and their number stayed the same). The gate, which is the lead's own run and an outside review, was held, and the branch is merged ([PLAN.md](PLAN.md#group-d-shared-payment)).

**All three layers work end to end with the demo model and DUSD, our own test dollar.** Layer 1 has also worked with Claude Haiku 5.5 paid in Circle's testnet USDC. Layer 2 has run only on Linux, and only with a software key or Chrome's simulated passkey device. Layer 3 has paid answers in XLM and in EURC on testnet. A stranger can try XLM but not EURC, because testnet has almost no EURC to buy.

**Never run:** a real model through Layer 2 or Layer 3, the OpenAI model, the Varial extension, a passkey on a real device, a smart account that pays for a real model or in Circle's USDC, Layer 2 on Windows, and on macOS anything but the automated tests.

**Automated tests:** on the branch `last-fixes`, 443 passed with `python3 demo.py --test` on 29 December at 03:56 UTC, in 30 seconds, run by the release manager on Linux at `ff030f1`: the 442 of `main` at `6cf938b` (03:48 UTC, 31 seconds) and one that the engineer added for the fee line of the shared demonstration. Before that, 398 passed with `python3 demo.py --test` on 29 December at 01:38 UTC, in 21 seconds, run by the release manager on Linux on the branch `pitch`, whose code is that of `main` at `78c9589`. The repairs of `final-fixes` added 16 tests to the 382 that passed at `ad4dc96` at 01:17 UTC.

**On GitHub's runners:** since `a39325f`, GitHub runs `python demo.py --test` for every push and pull request ([`.github/workflows/tests.yml`](../../.github/workflows/tests.yml)) on Ubuntu, Windows and macOS, each with Python 3.11 and 3.13, and on one of these six jobs also `ruff format --check .` and `ruff check .`. The release manager read run [52425654036](https://github.com/yazanmuhsen/stellar-ai-gateway/actions/runs/52425654036) on `main` at `78c9589`, and the log of each job, on 29 December at 01:37 UTC. All six jobs succeeded. Ubuntu: 398 passed with each Python, and both ruff commands passed. Windows: 390 passed and 8 were skipped with each Python, in 107 and 103 seconds; the 8 need Unix signals, links or file modes, and the tests themselves say to skip them on Windows. macOS: 398 passed with each Python. Since `39b28a8` on 29 December the workflow asks for one macOS job, with Python 3.13, and a newer push to a branch cancels the run of the older one, because GitHub had cancelled macOS jobs that waited in its queue. Only these offline tests ran there. No demonstration, no page and nothing on testnet has run on GitHub's runners, so on macOS nothing else has ever run, and on Windows only Layer 1, on 27 December.

**Before the merge of Layer 3,** the lead ran `main`'s code from a fresh clone: 382 tests at 00:41 UTC, and `python3 demo.py` through its eight steps with a payment in XLM at the feed's price of 00:40. The lead reports the same eight steps from a fresh clone of `main` after the merge, with a payment in XLM at the feed's price of 01:00. Tester I counted the same 382 at `489404d`.

## Layer 3

**Built, tested independently at `4952b6e`, and its repairs tested again independently at `489404d`. The one fault, H-13, is repaired in `a3eea5b` and passes.** Tester H, an AI agent that wrote none of the code, tested it from 28 December, 23:47, to 29 December, 00:12 UTC: 56 rows, of which 54 passed, 1 failed (H-13) and 1 was blocked (FR-19c, no public price site can be opened from our computer). In XLM, DUSD and EURC every charge that the tester worked out by hand equals the row and the transfer on Stellar to the last unit, and every answer was paid once, also after a kill and with a debt. The tester's 65 transactions were looked up on Stellar's RPC server on 29 December: 63 succeeded, and 2 failed as intended in the demonstration of Layer 2 (errors 3221 and 3245).

**H-13, the one failure:** a wrong XLM price at Reflector set the network fee of a dollar payment, with no comparison with RedStone. With the tester's relay making that price five times too high, 11,966 units of DUSD were taken where about 1,175 were due ([c8e010f8…](https://stellar.expert/explorer/testnet/tx/c8e010f8885ce9acf232bcefa8926a7e2bbf8d89ed3d5601ef7ef21d7dc0da33)). Repaired by three decisions of the lead of 29 December, 00:15 UTC ([DECISIONS.md](DECISIONS.md#layer-3-three-decisions-after-the-independent-test)), built in three commits. `a3eea5b`: dollars use the fixed XLM price again and ask no feed, and every XLM price that is used is compared with RedStone, also for the fee of a EURC payment. `971e26f`: At the charge the new price is used only if neither the asset's price nor the XLM price is more than 5% away from the one saved when the request was accepted; otherwise the saved price is used, as when the feed fails. 5% is counted as a part of the lower of the two prices. A debt collected later uses its saved price if the market moved more. `7890e10`: four texts.

**The independent retest of the repairs, the seventh round:** tester I, an AI agent that wrote none of the code, tested at `489404d` on 29 December, 00:27 to 00:40 UTC: 20 rows, 20 passed. The code there is that of `7890e10` and of `258c879`; the commits between change only documents. With the wrong XLM price of H-13 a dollar payment took 3,070 units at the fixed price and the gateway read no feed ([89346b0d…](https://stellar.expert/explorer/testnet/tx/89346b0d3d80030bd9437ba04d0a68d21e8d69813b5e44c09453bae4c576b45c)), and XLM and EURC were refused with 503. A dollar answer took 0.13 to 0.16 seconds, also with a slow or a dead feed. The 5% rule did on the ledger what it says, in XLM, at 3%, 4%, 8% and on both sides of the edge. Both corrected sentences are as written. From fresh clones: both demonstrations, the 382 automated tests, the browser suites default (against Layer 2), `assets` and `stale-price`, and the secret scan. The tester's 67 transactions were looked up on Stellar's RPC server on 29 December: 65 succeeded, and 2 failed as intended in the demonstration of Layer 2 (errors 3221 and 3245). **Not tested by this tester:** any payment in EURC; the 5% rule after a restart or for a debt collected later; the browser suites `allowance`, `eurc`, `remove-midway` and `late-budget`.

**What the engineer ran on the repairs:** 382 automated tests pass, among them H-13 as the tester described it and twelve cases around 5%; one answer each in DUSD and XLM on testnet, with the amounts worked out by hand ([a338a906…](https://stellar.expert/explorer/testnet/tx/a338a9069772f88a829cb5426b10db00e9ba6c170afc6567749b6ea62996ab7c) and [0093c1ed…](https://stellar.expert/explorer/testnet/tx/0093c1ed161e67064b7fe1b9ad6dbcd59ed815c525f2b75c01547b5f13934f66), both successful on Stellar's RPC server, 29 December, 00:21 UTC); and the browser suites `assets`, `allowance`, `stale-price` and `eurc`. **Not run by the engineer:** a wrong feed live after the repair, and Layer 2's page suites after these commits. Tester I ran both, see above and the rows I-1a to I-5 of [TEST_CASES.md](../../requirements/TEST_CASES.md#layer-3-the-retest-of-the-repairs). The merge into `main` followed on 29 December, 01:02 UTC.

**Known limit of the 5% rule.** For EURC the network fee part can be up to 10.25% above the accepted one, when XLM rises and EURC falls by 5% each. The total passes the stated highest cost only if the fee is near its maximum of 0.1 XLM.

**The commits after `4952b6e` and before the repairs** (ten, up to `858e592`: documents, and four sentences on the page and in the demonstration) were tested by the tester only with `python3 demo.py --test` (365 passed), the browser suites `assets` and `allowance`, and an old data folder (H-23). The suites `eurc` and `stale-price` were not run there.

With `PAYMENT_METHOD=allowance`, an answer can be paid in DUSD or USDC, in EURC or in XLM: the header `X-Payment-Asset`, or **Pay in** on the page. The prices come from Reflector's feed on testnet, and XLM's is checked against RedStone's. With a smart account only the dollar can be used. [docs/DETAILS.md](../DETAILS.md#how-each-layer-works) says how it works.

| What the engineers ran on 28 December | Transaction, read from Stellar's RPC server |
|---|---|
| One wallet paid in XLM, EURC and DUSD through the API | [4cd10128…](https://stellar.expert/explorer/testnet/tx/4cd101280c14f5d3af3c554d82e58d5c450a4740d4118b59a1e4e69e072c57d9), [8971bcb1…](https://stellar.expert/explorer/testnet/tx/8971bcb123810a5b691e53770bdcc30edf4fcec5eb6575f2f7ed65e5433737ad), [16965424…](https://stellar.expert/explorer/testnet/tx/169654249368a08fa661acf420d2facb6a97c54b4d1887aa403adff88163863e) |
| A charge at the saved price, after the feed was cut off | [be66dff8…](https://stellar.expert/explorer/testnet/tx/be66dff8b294ca531c196b35b95f7e5f1047c9d8431cf8c6793aaa9d30c3e721) |
| Step 6 of `python3 demo.py`, paid in XLM | [19b051b8…](https://stellar.expert/explorer/testnet/tx/19b051b8172aa6f66d4b5648e4a1f2e97a3e2d82ba702ecc27eef4719f9ba49a) |
| The page in Chrome: paid in XLM and in EURC | [c0a26e1b…](https://stellar.expert/explorer/testnet/tx/c0a26e1bd811c3411ec495e4d217ebc0f60b08c7c9e13cdc155fdf19b4ee41b2), [f47bb9d3…](https://stellar.expert/explorer/testnet/tx/f47bb9d3b2f67ce8287efd5460445618681dfefaf209aa93baef5d9d1a06a0b7) |
| The page with a price that is too old: XLM refused, the dollar still paid | [c6597b1c…](https://stellar.expert/explorer/testnet/tx/c6597b1c0c1609976b7c420d58dc2033bb8d94b0e3572d0ad07a8fbcd20700eb). This one is the `approve` of 0.10 DUSD in that run, not the payment |

All nine transactions of the engineers of 28 December succeeded on Stellar, and so did the two of 29 December that are named above. The amounts are what Stellar recorded, and the prices are from the gateway's records.

**Not tested in Layer 3, by anyone:** the 5% rule live in EURC, after a restart, or for a debt collected later (automated only); the browser suites `remove-midway` and `late-budget` after the three commits of the repair, and `allowance` and `eurc` there by a tester (the engineer ran these two); USDC (`DEMO_MODE=false`: every dollar was DUSD); a real AI model; EURC beyond two answers by the tester (a debt in EURC, an EURC price that is old or has moved at the charge, cancelling only EURC, allowing EURC from the page, Circle's faucet); a comparison of the prices with a public price site (FR-19c: not done, no public price site can be opened from our machine); a wallet with little more XLM than it must keep on the page (FR-19e passed through the API); the page while only the dollar is offered; a debt in XLM collected live by a gateway that started without prices (automated only); the Varial wallet; Windows and macOS.

**Known limits of Layer 3:** after a start without prices, EURC and XLM stay off until the next start, also when the feed answers again a second later. The gateway then does not show a wallet its open XLM permission: `python3 demo.py --cancel` and the page of a gateway with prices still close it. EURC has a single price source, Reflector, so nothing checks its price against a second one. A row in dollars shows no price on the page (the API returns it). The header `X-Payment-Asset` sent twice is read as its first value. FR-19c is not done. A wallet that owes XLM is blocked if the same `data` folder is then run with a smart account. `--prove-cap` is about the dollar only. The highest cost in EURC and XLM has 5% added. EURC's price is the feed's, 1.067 dollars on 28 December, whatever a euro costs elsewhere, and testnet's feeds may differ from real prices. A rule per asset for smart accounts (DEV 6.4) is not built. The prices are Reflector's and RedStone's, not ours.

## Independent check

The testers were eleven AI agents (testers A to K in TEST_CASES.md), not people. None of them had written the code. They tested in nine rounds: five on 28 December, the sixth, of Layer 3, from 23:47 that day to 00:12 UTC on 29 December, the seventh, the retest of its repairs, from 00:27 to 00:40 UTC, and the eighth and ninth, of one payment for several answers, from 02:02 to 02:28 and from 02:52 to 03:10 UTC, each in clones of its own, all on one cloud Linux computer. The engineers and the release manager, who wrote this file, are AI agents too ([PLAN.md](PLAN.md)). The only runs by people that we have on record are the founders' own, of Layer 1 ([VERIFICATION.md](VERIFICATION.md)). [TEST_CASES.md](../../requirements/TEST_CASES.md#11-run-log) has every result, with its commit.

This is the count on `main` after nine rounds, made on 29 December at 04:18 UTC with the command in [TEST_CASES.md](../../requirements/TEST_CASES.md#11-run-log):

| | Pass | Fail | Blocked | Cut |
|---|---|---|---|---|
| The 188 tests of the plan | 173 | 2 | 11 | 2 |
| 307 more checks | 283 | 23 | 0 | 0 |

One of the 307, TWO-GATEWAYS, has only its engineer's result and is in no column. H-13 is no longer one of the failures: it failed at `4952b6e`, was repaired in `a3eea5b`, and passed at `489404d` when tester I repeated it. The 20 rows of the seventh round and the 71 of the eighth and ninth (42 and 29) are among the 307. FR-19c is one of the 11 blocked rows.

A test that was run again counts once, with its newest result. From the second round on, no answer was paid twice, and no payment was lost. The fifth round was run at `69a8ece`: 53 rows, 44 passed and 9 failed, and none of the nine lost or took money. The sixth round was run at `4952b6e`: 56 rows, 54 passed, 1 failed and 1 was blocked. Its failure, H-13, took too much money from the tester's own wallet, while the tester's relay gave the gateway a wrong price. The seventh round was run at `489404d`: 20 rows, all passed, among them H-13 again.

### Open faults

These are the open faults of the first five rounds. The three of the eighth round that are still open, of one payment for several answers (J4.19, J4.17 and J3.5), are named at the top of this file, with K1.7 of the ninth round, which passed the lead's retest, and [the list with every test](../../requirements/TEST_CASES.md#11-run-log) is in the run log. A fault that was corrected stays here until a tester has repeated it. None in this table lost or took money. H-13, of the sixth round, took money as described above: it passed in the seventh round and is no longer in this table.

| Fault | State |
|---|---|
| When a wallet sends several questions at once, the 429 says that the payment for the last answer has not settled, although there was no such answer and no payment (REFUSE-BURST, and with it NFR-6a). Low to medium: the advice to wait is right | Corrected in `bb02dc3` (commit `82e7ece`), which is on `main` since 29 December. Tested again by the engineer, not by a tester |
| `--cancel` without a connection says that the permission is still open, also after it was cancelled (CANCEL-UNREACHABLE). Low, and wrong in the safe direction | Corrected in `bb02dc3` (commit `0e2d863`), which is on `main` since 29 December. Tested again by the engineer, not by a tester |
| If an AI company answers with valid JSON that has holes, the error is 500 and not 502 (EXTRA-27b). Nothing is charged | Corrected in `bb02dc3` (commit `9f04bac`), which is on `main` since 29 December. Tested again by the engineer, not by a tester |
| The page showed "0.00" while a budget was open, when every transaction arrived 70 seconds late or after a reload (BUSY-5, BREAK-11) | The page was changed in `c8a18d5`. No tester repeated these two as a whole. Five checks that cover parts of them passed in the fifth round |
| With Python 3.14, `--cancel` said that there is nothing to cancel while a permission was open, if `data/` belonged to another user (START-F4) | Corrected in `bd1710e`, with an automated test. Not tested again yet by a tester |
| `demo.py` ends in a traceback when only the database belongs to another user, or when a lock file was damaged by hand, and in an error of npm when it is started right after a `kill -9` during npm (START-F5, START-F10, START-F12) | Open. For the last one, four of four tries failed in the fifth round, and the README says to wait a minute |
| After an update from Layer 1, a second gateway can start beside the old one, and `data/` keeps its old rights (START-F2, START-F3) | Known limits. [docs/DETAILS.md](../DETAILS.md#if-something-goes-wrong) says what to do |
| The automated tests miss mistakes that a tester built into the code: 2 of 30 old ones (BREAK-OWN), and in the fifth round 9 of 12 that had been missed before (BREAK-OWN-2). The worst, by which an answer could be paid twice, is noticed since `7d6621e`. One new mistake is missed: `--prove-cap` without its wait for payments that were sent | Open. The new one: corrected in `bb02dc3` (commit `1755f32`), which is on `main` since 29 December. Tested again by the engineer, not by a tester |
| After the site's data was cleared, the page says that only the browser that made the access can remove it, in that very browser (BREAK-E10) | Open. Half corrected: the page now adds that the access ends by itself |
| A sentence on the page can be out of date after a change in another tab or another browser, or after the gateway got a new key (BREAK-E2, BREAK-E7, BREAK-E11, BREAK-E12, BREAK-10). Each new budget starts its own 24 hours (BREAK-E9) | Known limits. [DECISIONS.md](DECISIONS.md#layer-2-the-page) has more of them |

The tester of the sixth round also wrote ten notes about Layer 3 that no test covers. The worst: the 5% that is added to the highest cost was not a ceiling, so one wrong EURC price at the moment of a charge could take up to the wallet's whole cap (corrected in `971e26f`, tested by the engineer, and in XLM by the tester of the seventh round); after a start without prices, EURC and XLM stay off until the next start (known limit); and a slow feed cost each dollar request 2 seconds (corrected in `a3eea5b`: dollars ask no feed). `python3 demo.py --keep-grant` prints its throwaway customer's gateway token on the terminal, also on `main`: this is by design and no fault, because it is the token of a throwaway testnet wallet, shown so that `examples/chat.py` can be tried.

The tester of the seventh round wrote four notes. In EURC the 5% is not quite a ceiling: the network fee part can be 10.25% above the accepted one (low; from the code, not run; it is the known limit above, which the lead accepted). EURC and XLM depend on RedStone following Reflector: a move of Reflector alone above 2% is never charged, and RedStone's price was 26 to 33 minutes old during the test (no weight given; no refusal was seen with the real feeds). The gateway logged no reason for a refused price (corrected in `d0443b8`: the log now has "No price to charge with:" and the reason, and never the question; checked by the engineer, not by a tester), and its 503 and 402 answers carry no `X-Gateway-Request-Id` (low, open). The documents that still said "being built" at `489404d` are corrected at `258c879`.

The tester of the fifth round also named six smaller things that no test covers. [TEST_CASES.md](../../requirements/TEST_CASES.md#11-run-log) lists them under the open faults. The first two: when the gateway's own account has no XLM, the customer is told to repeat the request, which cannot help, and waits 67 to 70 seconds each time. And when the gateway could not link a budget, the page says "Nothing was charged for this request" to a user who asked nothing.

**Found by the second review on 29 December, and not in that count.** A fresh AI agent with only the repository's address and the digest of the hackathon's pages ran everything in the README from a fresh clone: all of it ran at the first try, and every on-chain reference was confirmed through Stellar's RPC server. In the code it found three faults. They are corrected on `main` since `78c9589`, and were checked by the engineer, not by a tester: on the page, an old answer stayed visible under a refusal (`d1047df`: a new question removes the answer before it); a port that is already taken was noticed only after the set-up (`a9c57d8`: `demo.py` now says so before it installs anything or creates accounts); and the repository had no lint configuration and no test workflow (`998e952`, `a39325f`). What it found in the documents is corrected, also on `main`: [PLAN.md](PLAN.md#gate-b4-the-reviewers-result) has the list. One of those findings is a fault that stays: the fixed XLM price in `config/prices.json` is 0.118 dollars, of 26 December, and the feed said about 0.111 on 29 December, so the fee part of a dollar payment is converted about 6% too high until the file is updated.

### Corrected faults

Each of these failed in one round and passed in a later one.

| Fault | Corrected in | Passed at |
|---|---|---|
| The page said something false about a budget: another amount than the one that was allowed (BREAK-E1), "0.00" or "Cancelled" while a budget was open, or the result of the wallet that had signed out (BREAK-E3 to BREAK-E6, BREAK-E8, BREAK-E15, BREAK-E19, BREAK-E21, BREAK-E22, BREAK-E26) | `937304a`, `c8a18d5` | `69a8ece` |
| 45 questions at once from one wallet stopped the gateway for everybody for 14 seconds (EXTRA-5) | `0b9d48a` | `69a8ece` |
| Refusals named the wrong cause or amount: after an unpaid answer, with an empty smart account, when no payment got through, or when the gateway had no XLM (BUSY-4, EXTRA-19, and these parts of NFR-6a) | `7fed9c0`, `e01944b` | `69a8ece` |
| If an AI company answered with something that is not JSON, the error was 500 and not 502 (EXTRA-27) | `1e500a0` | `69a8ece` |
| `demo.py` emptied the folder that a linked `.venv` leads to (START-F6), and gave a traceback for a file named `.venv` (START-21) | `1d43721` | `69a8ece` |
| `demo.py` gave a traceback or useless advice after `kill -9`, with an old `.venv`, with files of another user, or when started twice at once (ten of the START rows). Another user of the computer could read a new key for a moment (START-24) | Commits up to `2cbbe33` | `2cbbe33` |
| Two gateways started in one folder collected one answer twice (EXTRA-7) | `bc6a71e` | `654e8da` |
| On a busy testnet, the page's transactions were lost (FR-14a) | `3b8f411` | `654e8da` |
| A budget that renews every two minutes was accepted as a daily one (ATTACK-15) | `71f3050` | `654e8da` |
| Ctrl+C in the first seconds spoiled every later run (EXTRA-12). Tracebacks with Python 3.9 (EXTRA-13), or with another program on the port (EXTRA-24). A proxy setting hid the gateway (EXTRA-25) | `1be4ced` | `654e8da`, EXTRA-24 at `56c4412` |
| Tracebacks for wrong values in `.env` (EXTRA-17). Its first line was ignored after a byte-order mark (EXTRA-10) | `c04fe99`, `ed6d273` | `654e8da` |
| Three people asked for test money at once, and two got none (EXTRA-18) | `6f54331` | `654e8da` |
| On a computer whose clock was slow, no payment succeeded, and nothing named the cause (EXTRA-30) | `523b8be` | `654e8da` |
| Three automated tests passed although the code was broken on purpose (A-BILL-13, A-STR-1, A-STR-4) | `4d6a991` | `654e8da` |
| The page said "Cancelled" while the gateway could still take the daily budget (BREAK-8, BREAK-9, BREAK-14) | `c70bbde`, `bd47225` | `4590991` |
| When every reply of Stellar's server was lost, finished steps were called unfinished (BUSY-3) | `6d4551e` | `4590991` |
| When Stellar's server was busy, **Remove access** worked in 4 of 90 tries (BUSY-6) | `fdc8d01` | `4590991` |
| When the browser had lost the passkey's record, the page did not say so (BREAK-13) | `96a8eda` | `4590991` |

## Our own runs

The release manager ran these on one cloud Linux computer (Python 3.13.18, Node 22.24.0, Google Chrome for Testing 159), with the port changed from 8000 to 8010.

| What | Commit | Result |
|---|---|---|
| A fresh clone: `python3 demo.py`, ready after 86 seconds, then `--smart-account`, after 61 | `1185c89` | Pass. Each of the 11 transactions did on Stellar what the program printed: for example [6fdd3b8c…](https://stellar.expert/explorer/testnet/tx/6fdd3b8cb604288604e3ed3399e75696e78a17bb4e584ae800e3afb7d436d913), a payment from an allowance, and [2a8edc06…](https://stellar.expert/explorer/testnet/tx/2a8edc062aa9b98486cdf15195635958c3cd03bc6fb45e22039f37de53db8029), one from a smart account |
| In that clone: `--keep-grant`, `--prove-cap`, `--cancel` and `--prove-cancelled` in both layers, and `--prove-recipient` | `0e3ef44` | Pass. Stellar refused the payments above the limits with errors 9 and 3221, and the one to another address with error 3245 |
| `python3 demo.py --serve` in the same folder while the first start was running | `1185c89` | Pass. It stopped with a plain message |
| `python3 demo.py --test`, after the Python in `.venv` had been taken away | `1185c89` | Pass. `.venv` was made again, and 251 tests passed |
| [L2_PASSKEY_TEST.md](L2_PASSKEY_TEST.md), steps 4 to 21, with the simulated device | `4c082d8` | Pass. Every quoted sentence is what the page shows |
| [WALLET_TEST.md](WALLET_TEST.md), steps 8 to 18. A small program of ours took the place of Varial, so this says nothing about Varial itself | `4c082d8` in DUSD, `5a1222c` in Circle's testnet USDC | Pass. Every quoted text is what the page shows |
| Every `demo.py` command that the README then had, in a fresh clone with empty package caches. The first `python3 demo.py` took 2 minutes 45 seconds, the first `--smart-account` 59 seconds | `5a1222c` | Pass. The transactions are [below](#28-december-both-layers) |
| The page with a smart account and the simulated device: sign in, create the account, add 5 test dollars, allow 0.10, ask. The picture that the README had until 29 December was from this run | `69a8ece` | Pass. The payment of 0.0116656 is [081be1d5…](https://stellar.expert/explorer/testnet/tx/081be1d570e2af17a43c0f3ac454ef3994d131ca096c107d50b1f12820caa6c0) |
| Ctrl+C in the first run while it made `.venv`, installed, built the page and checked the accounts, and right after an answer | `654e8da`, and with `--smart-account` after an answer `5a1222c` | Pass. The same command went on each time, and the open answer was paid first |
| Stellar away at the start, and all transactions lost during a payment | `5a1222c` | Pass. The demo stopped and said so. The next run paid the open answer first and finished |

## Layer 1, 26 December

It ran on a cloud Linux computer on 26 December, and on 27 December on the founders' own Windows computer, with Claude Haiku 5.5 and with Circle's testnet USDC. [VERIFICATION.md](VERIFICATION.md) is the record of that day.

**Correction.** The payment above the cap of 26 December, [01549eb5…](https://stellar.expert/explorer/testnet/tx/01549eb5355e37d67f1a1a9dfdfe2f46f08716eb367f81565a5c121e01df288e), does not show that the cap holds. Its approval named another amount, and Stellar refused it for that, before it looked at the allowance. Since `fa8ca5a`, `python3 demo.py --prove-cap` approves exactly what it sends, and reads the reason from the payment itself. Stellar refused [6dde44e3…](https://stellar.expert/explorer/testnet/tx/6dde44e3e86eb3aa915a92e83487ad2b247329f81f9661903f0e8090ead04f7e) and [670ad8dd…](https://stellar.expert/explorer/testnet/tx/670ad8dd48fdf57cbc38f91b00631d9135fc702755a5883c35e75efd7ad0d5a9) with error 9, "not enough allowance".

## On testnet

Every transaction in this file and in VERIFICATION.md was looked up on Stellar's RPC server on 28 December. Each one exists, with the status and amount given here. The server keeps them for about seven days. Those of the testers are in [TEST_CASES.md](../../requirements/TEST_CASES.md#11-run-log).

### 28 December, both layers

From the fresh clone, on commit `5a1222c`, between 18:43 and 18:47 UTC. DUSD contract: [`CBON4UDEY6LUG2BQNTWB4OJVHGTU77IESME3WQBLU7DVZB25353PJI5U`](https://stellar.expert/explorer/testnet/contract/CBON4UDEY6LUG2BQNTWB4OJVHGTU77IESME3WQBLU7DVZB25353PJI5U). Gateway: `GCDOWFYB6XKH7KO3JMDKQJ2TGRPH7WXALIZXUADA5KZ4UMDVII6OWMNG`. Receiving: `GAOGRJPKFGV3SMSJKZJN6ZW75QI2NIXS6W3GFCC7ZRGHR2QN7UTXFXW3`. Smart account: [`CBVVOE43DF2JSQNVFJ7DFRSQZ5DPQRFGXB7ZAYKPAAKDLOFT65JSP5M7`](https://stellar.expert/explorer/testnet/contract/CBVVOE43DF2JSQNVFJ7DFRSQZ5DPQRFGXB7ZAYKPAAKDLOFT65JSP5M7).

| What | Transaction |
|---|---|
| Layer 1: allow 0.10 | [f9e21eb6…](https://stellar.expert/explorer/testnet/tx/f9e21eb649b31b6fd484c9b95a2778d7293d454129b0e0292a77aad6c08c7a26) |
| Layer 1: first payment, 0.0003075 | [3e89a184…](https://stellar.expert/explorer/testnet/tx/3e89a184b04e661d2768bb6adf5dbe6e188d6bdee066aa70deb1599a56647d5a) |
| Layer 1: second payment, 0.0001328 | [2bc9fdf9…](https://stellar.expert/explorer/testnet/tx/2bc9fdf90172854b3dd20304c63af2b50c5bc891b1ed1d9b8b54d5d159466bba) |
| Layer 1: cancel | [1f6db51e…](https://stellar.expert/explorer/testnet/tx/1f6db51e66c71b1b9daca8ea9c55b6950279e197d4fa90e8b9a77bd12e2a2433) |
| Layer 1: payment above the allowance, **failed as intended**, error 9 | [670ad8dd…](https://stellar.expert/explorer/testnet/tx/670ad8dd48fdf57cbc38f91b00631d9135fc702755a5883c35e75efd7ad0d5a9) |
| Layer 2: 5 DUSD to the smart account | [0da03070…](https://stellar.expert/explorer/testnet/tx/0da03070755979a73b6654f2a2cca3756790700744bd9e04822bf53f49173332) |
| Layer 2: add the gateway's rule | [0f6ee91e…](https://stellar.expert/explorer/testnet/tx/0f6ee91e855ee3d115cbb4db89da38581499abad7ce7744b3bb627a0ef9d39ba) |
| Layer 2: first payment, 0.0116482 | [e87fbf22…](https://stellar.expert/explorer/testnet/tx/e87fbf2217f2ad0cefcb777296970e33c8bffd6535e5e5c4770f78e2830bca4d) |
| Layer 2: second payment, 0.0000225 | [1dabc524…](https://stellar.expert/explorer/testnet/tx/1dabc524eb1b2041a85e7574acc8d6cbfc1de9bfd709118219d31da088d60d26) |
| Layer 2: payment above the budget, **failed as intended**, error 3221 | [5f795214…](https://stellar.expert/explorer/testnet/tx/5f795214fd423206bebf0ace13a9372157744016320276b5e1a110519c58cee5) |
| Layer 2: payment to another address, **failed as intended**, error 3245 | [78bf961b…](https://stellar.expert/explorer/testnet/tx/78bf961be1e9ddb5307050a221667c5f8ee7b5793aa95deba917a30561af01f5) |
| Layer 2: remove the rule | [36d8df29…](https://stellar.expert/explorer/testnet/tx/36d8df2936ea34bc347ec0b53897d356814a03fcf1579244c8509f2372508590) |

The recipient policy was put on testnet the same day: [191ad37b…](https://stellar.expert/explorer/testnet/tx/191ad37bff182fc7bf3b47d28c64d5c5a80507824b5f29d9c1926438afc30e9c) uploads the program at 13:39:31 UTC, and [c9db89a5…](https://stellar.expert/explorer/testnet/tx/c9db89a5ad0cc2230955925162157eb62a29d30183dc5b1f9708eee75f1f9cf5) creates the contract ten seconds later.

### 26 December, Layer 1

DUSD token contract: [`CA2YQVGOTRBZCHEPRFADJVZSIP5OSOKYQFCCGIGGP3UQ5NPSV3ZMWEXF`](https://stellar.expert/explorer/testnet/contract/CA2YQVGOTRBZCHEPRFADJVZSIP5OSOKYQFCCGIGGP3UQ5NPSV3ZMWEXF). It is Stellar's built-in token contract, switched on for our test dollar. Each fresh clone makes its own.

| What | Transaction |
|---|---|
| Demo: allow 0.10 | [a6d5fa7a…](https://stellar.expert/explorer/testnet/tx/a6d5fa7ad2691c36d07b6055961f7578f158e6f575f3d952c4ebc07824a336d7) |
| Demo: first payment, 0.0002011 | [5485dbd2…](https://stellar.expert/explorer/testnet/tx/5485dbd29ce1e14ba610e77c94ca59efc0aae6218d5f9ac8de036be8b58ff6e5) |
| Demo: second payment, 0.0001327 | [10ab24f7…](https://stellar.expert/explorer/testnet/tx/10ab24f7875681601f6bdfb53549ea243ee239b3e2ee0df43d9dbab7095538e3) |
| Demo: cancel | [6376c2bc…](https://stellar.expert/explorer/testnet/tx/6376c2bcdbefd3162e8c7da5955b24b9eeedaa8088b204e299feb86609754f35) |
| Payment above the cap. Failed, but [for another reason](#layer-1-26-december) | [01549eb5…](https://stellar.expert/explorer/testnet/tx/01549eb5355e37d67f1a1a9dfdfe2f46f08716eb367f81565a5c121e01df288e) |
| Cancel with the gateway off | [7518ef79…](https://stellar.expert/explorer/testnet/tx/7518ef7987852f9a03b932e8d1b2212f2dd1a5fc222fdca46a8b7f66badac473) |
| Payment checked by hand, 0.0002007 | [ebfe2333…](https://stellar.expert/explorer/testnet/tx/ebfe233310367830635117aea00aebc1053bab0c706a44f5b05928252302a10c) |
| Allow, from the page | [4bc8cfef…](https://stellar.expert/explorer/testnet/tx/4bc8cfeffe42f0ce36bea10327f48c2de535c184c58a525345ae953087f9abd3) |
| Cancel, from the page | [b72967ca…](https://stellar.expert/explorer/testnet/tx/b72967ca80b03dfedcf4a0f3d03eb4a2b26856003fdd561d507f87bf1fc9c13c) |

On 27 December in Amman (26 December, 22:21 UTC), from our own computer, with a new DUSD contract [`CAGVNMTTQ4H3OARGXRPSW45Y2FOREFEKRRD2BXTROCACEN4H3KMU6PF7`](https://stellar.expert/explorer/testnet/contract/CAGVNMTTQ4H3OARGXRPSW45Y2FOREFEKRRD2BXTROCACEN4H3KMU6PF7):

| What | Transaction |
|---|---|
| Claude Haiku 5.5: allow 0.10 | [00ca40b1…](https://stellar.expert/explorer/testnet/tx/00ca40b11f9519701a74eb76ddb9632715bbb7ee370cb727ba73f984982200cb) |
| Claude Haiku 5.5: payment for one answer, 0.0001243 | [9e04f32f…](https://stellar.expert/explorer/testnet/tx/9e04f32f12b0d0ce3d220677bf03bf3bb2d5b84c4a0ebc50ea93eb19dd755887) |
| Claude Haiku 5.5: cancel | [5b3a5331…](https://stellar.expert/explorer/testnet/tx/5b3a53310afbf4fc7f14308c16e727264e60369de5fa961a5f353e32c8705826) |

From the fresh clone at 22:25 UTC, with DUSD contract [`CB6KOE2MPWHARRQEYGWFOREQRXT57JUSVAVU6WQAKLZQJTYQXLGYPDBX`](https://stellar.expert/explorer/testnet/contract/CB6KOE2MPWHARRQEYGWFOREQRXT57JUSVAVU6WQAKLZQJTYQXLGYPDBX):

| What | Transaction |
|---|---|
| Fresh clone: allow 0.10 | [56059853…](https://stellar.expert/explorer/testnet/tx/560598538b2ae16ee93c9b8fdb2b12af4eac233c568ad91e7bda9061f9691715) |
| Fresh clone: first payment, 0.0002011 | [286929ac…](https://stellar.expert/explorer/testnet/tx/286929acc19ae321178bdb3abad414214cddf77cb89f428a2d45a73f2a3b5a1a) |
| Fresh clone: second payment, 0.0001327 | [0b555138…](https://stellar.expert/explorer/testnet/tx/0b555138acacf1d3f860936555ed53aac3ed22365ed7dbd8be37170666d54ad6) |
| Fresh clone: cancel | [5f71502b…](https://stellar.expert/explorer/testnet/tx/5f71502b58851b44f25585571c73f9336fb2d8a8e91dfe62827788b3bcb138e3) |

With Claude Haiku 5.5 and Circle's testnet USDC at 22:35 UTC, on Circle's token contract [`CBIELTK6YBZJU5UP2WWQEUCYKLPU6AUNZ2BQ4WWFEIE3USCIHMXQDAMA`](https://stellar.expert/explorer/testnet/contract/CBIELTK6YBZJU5UP2WWQEUCYKLPU6AUNZ2BQ4WWFEIE3USCIHMXQDAMA):

| What | Transaction |
|---|---|
| USDC: 20 from Circle's faucet | [1b8fe770…](https://stellar.expert/explorer/testnet/tx/1b8fe77095dfa62511a2b29fa5c905aa9c55b6e40e41b9c2f731923a2c986f50) |
| USDC: allow 0.10 | [13b82751…](https://stellar.expert/explorer/testnet/tx/13b827516028f8f3a2ce5f88edb8fde78b158ff862f3960476eb2b610c7efe07) |
| USDC: first payment, 0.0001991 | [28a44452…](https://stellar.expert/explorer/testnet/tx/28a44452d363795729e19c545cfa635f11452eb3f9fe5018fe1b4e7778ace62a) |
| USDC: second payment, 0.0001318 | [d9450081…](https://stellar.expert/explorer/testnet/tx/d945008169966a7b662b2299f5435e6998684eea7f7241106503def8a99771aa) |
| USDC: cancel | [9126d361…](https://stellar.expert/explorer/testnet/tx/9126d3616da228ab5aaaf933949ed5be8317f6f01c7bda961ed0e15d6aa7d01d) |

**Measured fee, Layer 1.** A payment usually costs 9,333 to 9,335 stroops, about 0.0009 XLM or $0.0001. The testers also saw 10,233 and 10,234. The gateway charges an estimate of 24,129 or 24,130 and credits the difference to the next charge. The fees of Layer 2 are in [DECISIONS.md](DECISIONS.md#the-recipient-limit-fr-16).

## What to do next

1. Do [L2_PASSKEY_TEST.md](L2_PASSKEY_TEST.md) on a real device. It needs a person with a fingerprint reader, a camera, a PIN or a phone. It also runs Layer 2 on Windows for the first time.
2. Test Varial with Circle's testnet USDC (FR-4d): [WALLET_TEST.md](WALLET_TEST.md). The code follows the types in `@stellar/varial-sdk` 7.0.0.
3. If we get an OpenAI key, add it to `.env`, run `python3 demo.py --serve`, and ask `gpt-6-luna` one short question (FR-2c, FR-5b). Whether that model accepts the answer limit with reasoning off is still unconfirmed.
4. The founders do the steps that only they can do, in the order of [SUBMISSION.md](SUBMISSION.md#what-the-founders-do-by-hand): among them a real model through Layers 2 and 3, and the comparison of the feed's prices with a public price site (FR-19c).
5. Decide whether to update the XLM price in `config/prices.json`. `pitch`, `final-docs` and `final-fixes` are merged.
6. The branch `shared-payment` is merged ([PLAN.md](PLAN.md#group-d-shared-payment)). The branch `last-fixes`, with what the outside review named after it, is merged too: `main` is at `dc7e8d3` since 29 December, 04:13 UTC. The branch `last-docs` has the last corrections to the documents: the lead decides on its merge into `main`.
7. Two outside reviews of `main`, with one round of fixes between them. After the last commit, section 8 of [TEST_CASES.md](../../requirements/TEST_CASES.md#8-submission) is due again, with the secret scan and a run from a fresh clone.
8. The lead's final report to the founders (`FINAL_REPORT.md`, [PLAN.md](PLAN.md#group-c-submission-readiness)).
