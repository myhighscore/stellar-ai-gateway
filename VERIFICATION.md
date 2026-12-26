# Verification of Layer 1

Run on 27 December 2026 (Amman time) on the founders' own Windows 11 computer: Python 3.14.7, Node 24.19.0. This file reports only what was observed.

| Step | Result |
|---|---|
| 1. Fresh-clone run | **Not done yet.** A trial from an unpacked copy completed. See below |
| 2. Real models | **Claude: pass, paid in DUSD.** **OpenAI: blocked,** because we have no OpenAI key |
| 3. Circle's test USDC | **Blocked.** The faucet needs a browser |
| 4. On-chain evidence | **Pass** for everything recorded so far |
| 5. README | **Pass** |
| 6. Manual wallet test | **Written, not run.** See [WALLET_TEST.md](WALLET_TEST.md) |
| 7. Publish | **Not done yet** |

## 1. Fresh-clone run

The project was unpacked from its zip file, not cloned, so this is a trial and not the fresh-clone check.

- `py demo.py --test`: 94 passed in 7.12 seconds. With installing the packages it took 1 minute 54 seconds.
- `py demo.py`: every step completed in about 2 minutes, with the Python packages already installed. It built the page, created the accounts, and the simulated customer signed in, allowed 0.10, got two paid answers, cancelled and was refused.
- `py demo.py --prove-cancelled`, run before the customer had granted anything: Stellar refused the payment with contract error 9. This does not show a refusal after a cancel.

On this computer `python3` is only a shortcut to the Microsoft Store. The README already says to use `py demo.py` on Windows.

## 2. Real models

**Claude Haiku 5.5: pass.** One paid call, with an answer limit of 40 tokens. Anthropic's API accepts the model name.

| | Input tokens | Output tokens |
|---|---|---|
| Anthropic's own usage figures, logged as they arrived | 20 | 24 |
| The gateway's answer and its billing record | 20 | 24 |

- By hand: 20 × $0.10 + 24 × $0.50 per million = $0.0000140. The gateway recorded an AI cost of 0.0000140.
- With the network fee of 0.0001103, the total was 0.0001243. Stellar shows a transfer of exactly 0.0001243 DUSD from the customer to the receiving account.
- After the cancel, the next question was refused with `insufficient_permission`. The gateway checks permission before it calls the model, so this was not a paid call.

This ran with `DEMO_MODE=true`, so the model was real but the payment was in DUSD, our own test token. The request was to run it outside demo mode. That needs Circle's USDC, which had not arrived (step 3).

**OpenAI: blocked.** `gpt-6-luna` has never been called. Whether it accepts our request is unknown.

Prices, checked in each company's own documentation:

| Model | Listed price per million tokens (input, cached, output) | Same as `config/prices.json` |
|---|---|---|
| `claude-haiku-5-5` | $0.10, $0.01, $0.50 for prompts up to 100,000 tokens | Yes. The gateway's 16 KB request limit keeps prompts below that |
| `gpt-6-luna` | $0.10, $0.01, $0.50 | Yes |

Sources: [Claude Haiku 5.5](https://platform.claude.com/docs/en/models/haiku-5-5/overview), [OpenAI pricing](https://developers.openai.com/api/docs/pricing.md).

## 3. Circle's test USDC

[Circle's faucet](https://faucet.circle.com) offers USDC on Stellar Testnet, but it is a web page protected by reCAPTCHA. This step stops here until someone uses it by hand.

A fresh test account with a USDC trustline is ready: `GDM2RTHTHKOGY3KC4HZ2EPVDHA67Q4E7ZKYFQIHNGR6OB2W5C4Z2IPZM`. To fund it, open the faucet, choose USDC and Stellar Testnet, paste that address and send.

## 4. On-chain evidence

Fetched from Horizon, Stellar's public API, by reading each transaction's contract call and its asset transfers.

From `STATUS.md`, all on DUSD contract `CA2YQVGO…MWEXF`:

| Transaction | Observed | Matches |
|---|---|---|
| a6d5fa7a | `approve` 0.10, customer to gateway | Yes |
| 5485dbd2 | 0.0002011 DUSD, customer to receiving account | Yes |
| 10ab24f7 | 0.0001327 DUSD, customer to receiving account | Yes |
| 6376c2bc | `approve` 0, customer to gateway | Yes |
| 01549eb5 | `transfer_from` of 996,022 units, failed, nothing moved | Yes |
| 7518ef79 | `approve` 0, customer to gateway | Yes |
| ebfe2333 | 0.0002007 DUSD, from `GAFDSXC3…` to receiving account | Yes |
| 4bc8cfef | `approve` 0.10, from `GCW2NH6B…` to gateway | Yes |
| b72967ca | `approve` 0, from `GCW2NH6B…` to gateway | Yes |

The four accounts in `STATUS.md` exist. The explorer lists the contract as the token contract of DUSD, created by the DUSD issuer. The failed transaction alone shows that the payment failed. The size of the cap at that moment was not checked again.

From the trial run on this computer, on DUSD contract `CAGVNMTTQ4H3OARGXRPSW45Y2FOREFEKRRD2BXTROCACEN4H3KMU6PF7`:

| Transaction | Observed |
|---|---|
| [6da5efa9…](https://stellar.expert/explorer/testnet/tx/6da5efa9fc6a709e18eca478b976d8e4c79461d29d0a10229f26a1c8f1e9956e) | `approve` 0.10, customer to gateway |
| [65e1f804…](https://stellar.expert/explorer/testnet/tx/65e1f804cec4b8741de123cc29d5ab4da3e4eea18a760bdee18e394cabd5a70b) | 0.0002011 DUSD, customer to receiving account |
| [586227fe…](https://stellar.expert/explorer/testnet/tx/586227feb53d6ce1bfeac7f11f5c50d79b1ea875c5790d26bd8cebdf875896d5) | 0.0001327 DUSD, customer to receiving account |
| [aefec581…](https://stellar.expert/explorer/testnet/tx/aefec581118527c37dc9f94c78a022db1fbcbdea239fb385d9fdab9110ea9f13) | `approve` 0, customer to gateway |

From the Claude check in step 2, on the same contract:

| Transaction | Observed |
|---|---|
| [00ca40b1…](https://stellar.expert/explorer/testnet/tx/00ca40b11f9519701a74eb76ddb9632715bbb7ee370cb727ba73f984982200cb) | `approve` 0.10, customer to gateway |
| [9e04f32f…](https://stellar.expert/explorer/testnet/tx/9e04f32f12b0d0ce3d220677bf03bf3bb2d5b84c4a0ebc50ea93eb19dd755887) | 0.0001243 DUSD, customer to receiving account |
| [5b3a5331…](https://stellar.expert/explorer/testnet/tx/5b3a53310afbf4fc7f14308c16e727264e60369de5fa961a5f353e32c8705826) | `approve` 0, customer to gateway |

## 5. README

Demo mode is still the default. Added the `git clone` step, which was missing, a section that says what demo mode simulates and how to switch to real models and Circle's USDC, a Windows form of the example command, and a link to this file.

## 7. Publish

`.env` and `data/` are listed in `.gitignore`. The commit history has not been searched yet, and nothing has been pushed.
