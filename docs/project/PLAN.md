# Plan: from Layer 1 to submission

Written 28 December 2026, 12:35 UTC. The columns "Done" were filled in at 21:16, and corrected at 22:42 and 23:20. All times are UTC, and on 28 December unless they say otherwise. All three layers are on `main` since 29 December, 01:02 (`ec98fc2`). The branch `layer1-verified` marks the last commit with only Layer 1, so we can always return to it (this session can push branches but not tags). The corrections made after Layer 2 was merged, and the short README, came into `main` at 23:10.
The task numbers are from `requirements/DEVELOPER_REQUIREMENTS.md` section 12 (DEV), the test numbers from `requirements/TEST_CASES.md`.

## Roles

| Role | Does |
|---|---|
| Lead | Plans, reviews, decides, merges. Writes no feature code |
| Engineering manager, with one worker per task | Builds one group at a time and runs the tests |
| Quality manager | Checks from the repository and the documents only, and looks up every transaction |
| Release manager | README, AGENTS, STATUS, SUBMISSION and the run instructions |
| Independent reviewer ("judge" in group B) | Tries a fresh clone at each gate and assesses it against the published criteria, knowing only the repository and the hackathon digest. Its findings are recorded here. Its scores go to the founders and are not published ([DECISIONS.md](DECISIONS.md#how-the-work-after-layer-1-was-organised)) |

## Group A: Layer 2, the smart account with a daily budget

State: built, and merged to `main` on 28 December.

| Step | Task | Owner | Proof that it is done | Budget | Done |
|---|---|---|---|---|---|
| A1 | C1: throwaway script. Python pays from a smart account as the limited signer, and the network refuses an over-budget transfer | Engineering | Two testnet transactions, one successful and one failed | 60 min | 12:43 |
| A2 | C4: `SmartAccountPayment`, link check, two tables, settings | Engineering | A-L2-1 to A-L2-5, A-STR-1 to A-STR-3, A-PRE-5 | 2 h | 12:49, `7385e1f` |
| A3 | Scripted Layer 2 demonstration, with a software key in place of a passkey (founders' decision). `--prove-cap`, `--cancel` and `--prove-cancelled` for Layer 2 | Engineering | One command, with a link for each step | 1.5 h | 12:52, `a25251c` |
| A4 | C2 and C3: page creates a passkey account, funds, grants, links and removes | Engineering | FR-14, FR-17 in Chromium with a virtual authenticator | 2.5 h | 13:21, `3950766` |
| A5 | C5: recipient limit (FR-16, a "should"). Start only when A2 to A4 pass. **Drop at 28 Dec 21:00** | Engineering | FR-16a, FR-16b | 1.5 h | 13:59, `ed6aa32` |
| A6 | C6: section 5 tests, L2-7, FR-18c, section 7 for Layer 2 | Quality | Run log in TEST_CASES section 11 | 1.5 h | Three rounds, done 17:15, 19:29 and 21:06. What is still open: [STATUS.md](STATUS.md#open-faults). The start-up code was tested a fourth time by 21:29, and the corrections in a fifth round by 23:05: 44 of 53 rows passed |
| A7 | Gate: the reviewer tries the branch, then merge and re-clone `main` | Lead, reviewer | The reviewer could run every claim | 45 min | Merged at 22:01, after the lead's own run from a fresh clone. The reviewer's result is [below](#gate-a7-the-reviewers-result) |

### Gate A7: the reviewer's result

The independent reviewer was a fresh AI agent that had only the public address of the repository and the digest of the hackathon's pages. It assessed the branch `layer2` at `1a0e927` against the four published criteria: working product, innovation, market fit and code quality.

| Its main findings | State on `main` since 23:10 |
|---|---|
| `--prove-cap` failed 2 of 8 times while a payment was still open | Corrected |
| 60 questions at once stopped the gateway for 14 seconds | Corrected |
| The default branch had Layer 1 only | Corrected: `main` has both layers |
| The page claimed that any OpenAI library works | Corrected |
| The demo answer spoke of an allowance in Layer 2 | Corrected |
| The README was too long | Corrected: the short README is on `main` |
| "No deposit" is not wholly exact, because of the fee credit | Not changed. The README says so |
| One answer per wallet is free | Not changed. The README says so |

The corrections and the short README were merged after the fifth round of tests and the lead's run from a fresh clone: both demonstrations to the end, 284 automated tests passed, and both secret scans without a result. What the fifth round left open is in [STATUS.md](STATUS.md#open-faults).

## Group B: Layer 3, EURC and XLM

State: built, and merged to `main` on 29 December, 01:02, for the allowance only. `main` is `ec98fc2`, which was the head of `layer3`.

Before the merge: the engineers' own tests (382 automated tests, and payments in XLM, EURC and DUSD on testnet). The first independent test, step B4 and the sixth round, at `4952b6e` from 28 December, 23:47, to 29 December, 00:12: 54 of 56 rows passed, H-13 failed and FR-19c was blocked. The repair of H-13 and three decisions of the lead of 29 December, 00:15, built in `a3eea5b`, `971e26f` and `7890e10`. The second independent test, the seventh round, at `489404d` on 29 December, 00:27 to 00:40: 20 of 20 rows passed, H-13 among them, without a payment in EURC. Then the reviewer's run, whose findings are [below](#gate-b4-the-reviewers-result), and the lead's own run from a fresh clone of `main`: the eight steps of `python3 demo.py`, with a payment in XLM at the price that the feed published at 01:00.

The work started on 28 December at 22:04, after the price-feed check D1 at 22:03 found both feeds fresh: Reflector's prices of XLM and EURC were 208 seconds old, and RedStone's price of XLM was 0.14% away. The plan was: merge by **29 Dec 08:00**, or leave it out.

| Step | Task | Owner | Proof | Budget |
|---|---|---|---|---|
| B1 | D1: read price feeds and their ages. Stop here if stale. Done at 22:03 | Engineering | Printed prices and ages | 20 min |
| B2 | D2: `OracleRates` with freshness, then the second XLM source (FR-21). Done on 28 Dec | Engineering | A-L3-1 to A-L3-8: engineers' results | 2 h |
| B3 | D3: asset header, a permission per asset, page selector. Done on 28 Dec, for the allowance. A rule per asset for smart accounts is not built | Engineering | FR-19, FR-20: engineers' results | 2 h |
| B4 | D4: section 6 tests, smoke test in USDC, gate, merge. The tests were done in the sixth round, with DUSD in place of USDC, and the repairs were tested in the seventh. Gate and merge: 29 Dec, 01:02 | Quality, judge, lead | Run log, the reviewer's findings | 1.5 h |

### Gate B4: the reviewer's result

The second review was by a fresh AI agent that had only the repository's address and the digest of the hackathon's pages. On 29 December it ran everything in the README from a fresh clone of the branch. All of it ran at the first try, and it confirmed every on-chain reference through Stellar's RPC server.

| What it found in the documents | State |
|---|---|
| The README did not give the API's limits: no streaming, tools, images or extra options, 1,024 output tokens, 16 KB, one request of a wallet at a time and three waiting | Corrected on the branch `final-docs` |
| A stranger cannot try EURC, because testnet has almost none to buy, and the README did not say so | Corrected on `final-docs`. The limit itself stays |
| The second price source, RedStone's, may be up to 25 hours old, which was not said beside "within 2%" | Corrected on `final-docs`. The limit itself stays |
| A free answer can also cost us a network fee, when the pull fails on Stellar | Corrected on `final-docs`: the README and DETAILS say so. The limit itself stays |
| The fixed XLM price of 0.118 dollars was copied on 26 December. On 29 December the feed said about 0.111, so the fee part of a dollar payment is converted about 6% too high | Not changed in `config/prices.json`. The README and DETAILS say so since `final-docs` |
| The fee against the AI cost was worded vaguely | Corrected on `final-docs`: numbers in the README, the arithmetic in [docs/DETAILS.md](../DETAILS.md#what-a-request-costs) |
| The README's picture was of an older page: numbered headings, port 8010, Layer 2 | Corrected on `final-docs`: a new picture of 29 December, port 8000, with rows in XLM and DUSD |
| PLAN.md published the scores of our own first review | Corrected on `final-docs`: removed here. The findings stay |

| What it found in the code | State |
|---|---|
| On the page, an old answer stayed visible under a refusal | Corrected in `d1047df`, checked by the engineer |
| A port that was already taken was noticed only after the set-up | Corrected in `a9c57d8`, checked by the engineer |
| The repository had no lint configuration and no test workflow | Corrected in `998e952` (`ruff.toml`) and `a39325f` (`.github/workflows/tests.yml`). The run on `main` at `78c9589` passed on Ubuntu, Windows and macOS: [STATUS.md](STATUS.md) |

`final-docs` and `final-fixes` are on `main` since 29 December, 01:30 UTC (`78c9589`).

## Group D, shared payment

State: merged into `main` on 29 December 2026 at 03:47 UTC (`6cf938b`), after the lead's own run from a fresh clone (five demonstrations to their ends, 442 automated tests, a secret scan with no finding) and an outside review of the branch. Both are the lead's report. The review's scores are not recorded in the repository ([DECISIONS.md](DECISIONS.md#how-the-work-after-layer-1-was-organised)). Built and tested independently twice, with one repair after the second test that no tester has run. One payment for several answers (FR-22), built on the branch `shared-payment`. The lead decided it on 29 December 2026, after the founders asked for whatever makes the product more convincing within the schedule ([DECISIONS.md](DECISIONS.md#one-payment-for-several-answers)). This group was first called "C1" here: C1 is a step of group C below, so it is group D now.

| Step | Task | Owner | Proof | Done |
|---|---|---|---|---|
| 1 | The gateway: two settings, the functions for several answers, the timer, recovery after a crash, `waiting` in `/v1/usage`, 31 tests | Engineering | `python3 demo.py --test`, payments on testnet | 29 Dec, 01:32 to 01:58 UTC (`a1b7376`, `ec3b919`, `10a420c`) |
| 2 | `python3 demo.py --shared-payment`, the page, and the engineer's open points | Engineering | Its tests and runs | Started 29 Dec, 02:02 UTC. The demo command is on the branch since `fe58df9`, with an option `--answers-per-payment` of `gateway.main` for that one run (`113b0d5`). The page: `4733c69` |
| 3 | Documents, the measured table in the README, and the process documents moved to `docs/project/` | Release | Link check, every hash by RPC, `python3 demo.py --test` | 29 Dec, from 02:02 UTC |
| 4 | Independent test | Quality, tester J | [TEST_CASES](../../requirements/TEST_CASES.md#shared-payment-the-independent-test) | 29 Dec, 02:02 to 02:28 UTC, at `9601b72` (the rows themselves 02:03 to 02:25): 42 rows, 38 Pass and 4 Fail (J3.5, J4.17, J4.19, J7) |
| 5 | The lead's decisions on the four Fails, and the repairs | Lead, Engineering, Release | [DECISIONS.md](DECISIONS.md#after-the-independent-test-of-the-shared-payment), the engineer's tests | J4.19 and J4.17 accepted and stated as limits. J7 repaired in `167f005`. J3.5, the payment before a request that is not covered: kept as built and accepted, so one repair and three accepted. Decisions made on 29 Dec, 02:55 UTC. The documents: `6129e28`, `491bc37`, and the correction for J3.5 after `178e718`. The second independent test is step 6 |
| 6 | Second independent test: the demo command, the page and the repairs | Quality, tester K | [TEST_CASES](../../requirements/TEST_CASES.md#shared-payment-the-second-independent-test) | 29 Dec, 02:52 to 03:10 UTC, at `178e718` (code `167f005`): 29 rows, 28 Pass and 1 Fail (K1.7). J7 retested: Pass |
| 7 | The lead's decision on K1.7, and the repair | Lead, Engineering, Release | [DECISIONS.md](DECISIONS.md#after-the-second-independent-test-of-the-shared-payment), the engineer's tests | Repaired in `0915d53`: the demonstration asks no sixth question and leaves nothing owed, and the 405 message names no method. No tester has run it. `python3 demo.py --test` at `0915d53`: 442 passed on 29 Dec at 03:18 UTC |
| 8 | Gate: the lead's own run and an outside review, then the lead decides on the merge into `main` | Lead | Both testers' results, the repairs, the lead's run, the review | Merged on 29 Dec, 03:47 UTC: `main` is at `6cf938b`. The lead's run from a fresh clone: five demonstrations to their ends, 442 tests, secret scan clean. The outside review's findings in the documents and the small repairs it named follow on the branch `last-fixes`. The run is [GATE-1](../../requirements/TEST_CASES.md#the-leads-gate-runs-of-29-december), from 03:22 to 03:46 UTC, and is also the retest of K1.7: Pass |
| 9 | The last fixes after the outside review, on the branch `last-fixes`: the fee line of the shared demonstration, `examples/agent.py`, `requirements.in`, the payment test double out of the production package, the workflow, and the documents | Engineering, Release, Lead | The lead's run, GitHub's run | Merged on 29 Dec, 04:13 UTC: `main` is at `dc7e8d3`. The lead's run from a fresh clone of `last-fixes`, 03:59 to 04:11 UTC ([GATE-3](../../requirements/TEST_CASES.md#the-leads-gate-runs-of-29-december)): three demonstrations to their ends, 443 tests, ruff clean, secret scan without a result. GitHub's runs [52444900428](https://github.com/yazanmuhsen/stellar-ai-gateway/actions/runs/52444900428) of `last-fixes` and [52447098566](https://github.com/yazanmuhsen/stellar-ai-gateway/actions/runs/52447098566) of `main`, both at `dc7e8d3`: success on all five jobs |

## Group C: submission readiness

State: complete with the round on the branch `final-record`, 29 Dec, 05:20 UTC (the lead's statement). What remains is the founders': the list in [SUBMISSION.md](SUBMISSION.md#what-the-founders-do-by-hand).

| Step | Task | Owner | Proof | Done |
|---|---|---|---|---|
| C1 | README, AGENTS.md, STATUS.md, SUBMISSION.md, `L2_PASSKEY_TEST.md` | Release | TEST_CASES section 8 | 15:42, and again after each round, last at 23:20, after the fifth round. SUBMISSION.md: a first draft at 23:25, and its final form on 29 December on the branch `final-docs`. README does not link to it: it is for the founders |
| C2 | Bring REQUIREMENTS, DEV and ARCHITECTURE into line with what shipped | Release | Read against the code | Layers 1 and 2: 22:42. Layer 3: 28 Dec, 23:56, on `layer3`, together with README, DETAILS, TEST_CASES, DECISIONS, STATUS and SUBMISSION |
| C3 | Secret scan, fresh-clone run, every hash looked up | Quality | Commands and output | Fresh clone and hashes: 21:16. Secret scan: 19:26. Again by the lead at `dc7e8d3` on 29 Dec, 03:59 to 04:11 UTC (fresh clone and secret scan), and by the release manager at 04:17 UTC (the 18 transactions and 6 contracts of the README, by RPC). Again by the lead before the merge of `last-docs`, from a fresh clone on 29 Dec, 04:49 to 04:59 UTC: 8, 11 and 6 steps, 456 tests, ruff clean, and both secret-scan commands with 0 results over 264 commits of all branches ([GATE-4](../../requirements/TEST_CASES.md#the-leads-gate-runs-of-29-december)). `main` is at `70c74e1` since 05:00 UTC. The commits after it, on `final-record`, change only Markdown, and the lead repeats the scan after that merge |
| C4 | Final run by the reviewer, fixes, second run | Reviewer, engineering | Both sets of findings | The reviewer's run: 29 Dec, [above](#gate-b4-the-reviewers-result). Fixes: on `main` since 29 Dec, 01:30 UTC (`78c9589`), from `final-docs` and `final-fixes`. An outside review of the shared payment came before its merge, and its fixes are step 9 of group D: on `main` since 29 Dec, 04:13 UTC (`dc7e8d3`). The first outside review of `main`: 29 Dec, 04:14 to 04:30 UTC, at `dc7e8d3` (the lead's report, without scores). It ran every README command, the page with a throwaway wallet and with a virtual passkey, both examples, the browser suite `allowance` and the 443 tests, and confirmed the README's 18 transaction hashes and six contract ids on the network. The faults it named that stay are in [STATUS.md](STATUS.md) and under "Limits" in [DETAILS.md](../DETAILS.md#what-is-unfinished-mocked-or-manual). What remains: its round of fixes on the branch `last-docs` ([DECISIONS.md](DECISIONS.md#after-the-first-outside-review-of-main)), which is on `main` since 29 Dec, 05:00 UTC (`70c74e1`). The second outside review of `main`: 29 Dec, 05:00 to 05:15 UTC, at `70c74e1` (the lead's report, without scores). Every README command worked the first time, also `--keep-grant` with `--prove-cap`, the page in both modes and both examples; it confirmed by RPC 18 of 18 hashes of the README, 23 of 23 further ones in DETAILS and 12 picked from other documents, the contract ids, and GitHub's run for `70c74e1` (the release manager read that run too: [52452971102](https://github.com/yazanmuhsen/stellar-ai-gateway/actions/runs/52452971102), success). The faults it named are stated, not repaired: README and DETAILS "Limits", and [DECISIONS.md](DECISIONS.md#proposed-not-built) |
| C5 | `FINAL_REPORT.md`, the final report to the founders | Lead | Reports only what was run | The lead's. The second outside review is done (29 Dec, 05:15 UTC). The repository has no `FINAL_REPORT.md` at `70c74e1` |

No new features after 29 Dec 09:00. Everything stops at 29 Dec 13:00.

## If we fall behind

Cut in this order (REQUIREMENTS section 8): FR-16, then Layer 3, then Layer 2. A working `main` is never traded for an unfinished feature.
