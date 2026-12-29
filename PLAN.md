# Plan: from Layer 1 to submission

Written 28 December 2026, 12:35 UTC. The columns "Done" were filled in at 21:16, and corrected at 22:42 and 23:20. All times are UTC, and on 28 December unless they say otherwise. Layers 1 and 2 are on `main`. The branch `layer1-verified` marks the last commit with only Layer 1, so we can always return to it (this session can push branches but not tags). The corrections made after Layer 2 was merged, and the short README, came into `main` at 23:10.
The task numbers are from `requirements/DEVELOPER_REQUIREMENTS.md` section 12 (DEV), the test numbers from `requirements/TEST_CASES.md`.

## Roles

| Role | Does |
|---|---|
| Lead | Plans, reviews, decides, merges. Writes no feature code |
| Engineering manager, with one worker per task | Builds one group at a time and runs the tests |
| Quality manager | Checks from the repository and the documents only, and looks up every transaction |
| Release manager | README, AGENTS, STATUS, SUBMISSION and the run instructions |
| Independent reviewer ("judge" in group B) | Tries a fresh clone at each gate and scores it against the published criteria, knowing only the repository and the hackathon digest |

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

The independent reviewer was a fresh AI agent that had only the public address of the repository and the digest of the hackathon's pages. It scored the branch `layer2` at `1a0e927` 65 of 100.

| Criterion | Score |
|---|---|
| Working product | 25 of 30 |
| Innovation | 14 of 25 |
| Market fit | 11 of 25 |
| Code quality | 15 of 20 |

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

State: built, tested independently (sixth round), repairs built and tested again independently (seventh round); gate pending. It is on the branch `layer3`, for the allowance only, with the engineers' own tests (382 automated tests, and payments in XLM, EURC and DUSD on testnet). The independent test, step B4, was done at `4952b6e` from 28 December, 23:47, to 29 December, 00:12 UTC: 54 of 56 rows passed, H-13 failed and FR-19c was blocked. The repair of H-13 and three decisions of the lead of 29 December, 00:15 UTC, are built in `a3eea5b`, `971e26f` and `7890e10`, tested by the engineer, and tested again independently at `489404d` on 29 December, 00:27 to 00:40 UTC: 20 of 20 rows passed, H-13 among them, without a payment in EURC. Not on `main`. It started at 22:04, after the price-feed check D1 at 22:03 found both feeds fresh: Reflector's prices of XLM and EURC were 208 seconds old, and RedStone's price of XLM was 0.14% away. Merge by **29 Dec 08:00**, or leave it out.

| Step | Task | Owner | Proof | Budget |
|---|---|---|---|---|
| B1 | D1: read price feeds and their ages. Stop here if stale. Done at 22:03 | Engineering | Printed prices and ages | 20 min |
| B2 | D2: `OracleRates` with freshness, then the second XLM source (FR-21). Done on 28 Dec | Engineering | A-L3-1 to A-L3-8: engineers' results | 2 h |
| B3 | D3: asset header, a permission per asset, page selector. Done on 28 Dec, for the allowance. A rule per asset for smart accounts is not built | Engineering | FR-19, FR-20: engineers' results | 2 h |
| B4 | D4: section 6 tests, smoke test in USDC, gate, merge. The tests were done in the sixth round, with DUSD; the repairs are built; gate and merge are open | Quality, judge, lead | Run log, judge's scores | 1.5 h |

## Group C: submission readiness

State: started. Always runs. Complete by **29 Dec 12:00**.

| Step | Task | Owner | Proof | Done |
|---|---|---|---|---|
| C1 | README, AGENTS.md, STATUS.md, SUBMISSION.md, `L2_PASSKEY_TEST.md` | Release | TEST_CASES section 8 | 15:42, and again after each round, last at 23:20, after the fifth round. SUBMISSION.md: a first draft at 23:25, with the places that Layer 3 changes marked. README does not link to it yet |
| C2 | Bring REQUIREMENTS, DEV and ARCHITECTURE into line with what shipped | Release | Read against the code | Layers 1 and 2: 22:42. Layer 3: 28 Dec, 23:56, on `layer3`, together with README, DETAILS, TEST_CASES, DECISIONS, STATUS and SUBMISSION |
| C3 | Secret scan, fresh-clone run, every hash looked up | Quality | Commands and output | Fresh clone and hashes: 21:16. Secret scan: 19:26. All due again after the last commit |
| C4 | Final run by the reviewer, fixes, second run | Reviewer, engineering | Both sets of scores | Open |
| C5 | `FINAL_REPORT.md` | Lead | Reports only what was run | Open |

No new features after 29 Dec 09:00. Everything stops at 29 Dec 13:00.

## If we fall behind

Cut in this order (REQUIREMENTS section 8): FR-16, then Layer 3, then Layer 2. A working `main` is never traded for an unfinished feature.
