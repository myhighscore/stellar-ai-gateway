# Plan: from Layer 1 to submission

Written 28 December 2026, 12:35 UTC. The columns "Done" were filled in at 21:16. All times are UTC, and on 28 December unless they say otherwise. Layer 1 is on `main`. The branch `layer1-verified` marks the same commit, so we can always return to it (this session can push branches but not tags). A few corrections to Layer 1 wait on the branch `layer1-fixes` until Layer 2 is merged.
The task numbers are from `requirements/DEVELOPER_REQUIREMENTS.md` section 12 (DEV), the test numbers from `requirements/TEST_CASES.md`.

## Roles

| Role | Does |
|---|---|
| Lead | Plans, reviews, decides, merges. Writes no feature code |
| Engineering manager, with one worker per task | Builds one group at a time and runs the tests |
| Quality manager | Checks from the repository and the documents only, and looks up every transaction |
| Release manager | README, AGENTS, STATUS, SUBMISSION and the run instructions |
| Independent judge | Scores a fresh clone at each gate, knowing only the repository and the hackathon digest |

## Group A: Layer 2, the smart account with a daily budget

State: built. The last corrections of the page are in work, and the merge is open. Branch `layer2`. Merge by **29 Dec 00:00**, or ship Layer 1.

| Step | Task | Owner | Proof that it is done | Budget | Done |
|---|---|---|---|---|---|
| A1 | C1: throwaway script. Python pays from a smart account as the limited signer, and the network refuses an over-budget transfer | Engineering | Two testnet transactions, one successful and one failed | 60 min | 12:43 |
| A2 | C4: `SmartAccountPayment`, link check, two tables, settings | Engineering | A-L2-1 to A-L2-5, A-STR-1 to A-STR-3, A-PRE-5 | 2 h | 12:49, `7385e1f` |
| A3 | Scripted Layer 2 demonstration, with a software key in place of a passkey (founders' decision). `--prove-cap`, `--cancel` and `--prove-cancelled` for Layer 2 | Engineering | One command, with a link for each step | 1.5 h | 12:52, `a25251c` |
| A4 | C2 and C3: page creates a passkey account, funds, grants, links and removes | Engineering | FR-14, FR-17 in Chromium with a virtual authenticator | 2.5 h | 13:21, `3950766` |
| A5 | C5: recipient limit (FR-16, a "should"). Start only when A2 to A4 pass. **Drop at 28 Dec 21:00** | Engineering | FR-16a, FR-16b | 1.5 h | 13:59, `ed6aa32` |
| A6 | C6: section 5 tests, L2-7, FR-18c, section 7 for Layer 2 | Quality | Run log in TEST_CASES section 11 | 1.5 h | Three rounds, done 17:15, 19:29 and 21:06. What is still open: [STATUS.md](STATUS.md#open-faults). The start-up code is being tested again |
| A7 | Gate: judge scores the branch, then merge and re-clone `main` | Lead, judge | Judge could run every claim | 45 min | Open |

## Group B: Layer 3, EURC and XLM

State: not started. Start only if Layer 2 is on `main` by 29 Dec 00:00. Merge by **29 Dec 08:00**, or leave it out.

| Step | Task | Owner | Proof | Budget |
|---|---|---|---|---|
| B1 | D1: read price feeds and their ages. Stop here if stale | Engineering | Printed prices and ages | 20 min |
| B2 | D2: `OracleRates` with freshness, then the second XLM source (FR-21) | Engineering | A-L3-1 to A-L3-8 | 2 h |
| B3 | D3: asset header, a permission per asset, page selector | Engineering | FR-19, FR-20 | 2 h |
| B4 | D4: section 6 tests, smoke test in USDC, gate, merge | Quality, judge, lead | Run log, judge's scores | 1.5 h |

## Group C: submission readiness

State: started. Always runs. Complete by **29 Dec 12:00**.

| Step | Task | Owner | Proof | Done |
|---|---|---|---|---|
| C1 | README, AGENTS.md, STATUS.md, SUBMISSION.md, `L2_PASSKEY_TEST.md` | Release | TEST_CASES section 8 | 15:42, and again after each round, last at 21:16. SUBMISSION.md: open |
| C2 | Bring REQUIREMENTS and DEV into line with what shipped | Release | Read against the code | Open |
| C3 | Secret scan, fresh-clone run, every hash looked up | Quality | Commands and output | Fresh clone and hashes: 21:16. Secret scan: 19:26. All due again after the last commit |
| C4 | Final judge run, fixes, second judge run | Judge, engineering | Both sets of scores | Open |
| C5 | `FINAL_REPORT.md` | Lead | Reports only what was run | Open |

No new features after 29 Dec 09:00. Everything stops at 29 Dec 13:00.

## If we fall behind

Cut in this order (REQUIREMENTS section 8): FR-16, then Layer 3, then Layer 2. A working `main` is never traded for an unfinished feature.
