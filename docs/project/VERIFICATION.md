# Verification of Layer 1

Run on 27 December 2026 (Amman time) on the founders' own Windows 11 computer: Python 3.14.7, Node 24.19.0. This file reports only what was observed.

| Step | Result |
|---|---|
| 1. Fresh-clone run | **Pass.** 178 seconds |
| 2. Real models | **Claude: pass.** **OpenAI: blocked,** because we have no OpenAI key |
| 3. Circle's test USDC | **Pass.** A founder used the faucet by hand |
| 4. On-chain evidence | **Pass** for everything recorded so far |
| 5. README | **Pass** |
| 6. Manual wallet test | **Written, not run.** See [WALLET_TEST.md](WALLET_TEST.md) |
| 7. Publish | **Pass.** <https://github.com/yazanmuhsen/stellar-ai-gateway> |

## 1. Fresh-clone run

**Pass.** Cloned the local repository into a new temporary folder and ran `py demo.py`, the Windows command from the README. It took 178 seconds from start to finish and every step completed: packages installed, page built, accounts created, signed in, allowed 0.10, two paid answers, cancelled, and the next question refused. Nothing was edited. The package managers' download caches were not cleared, so a computer that has never held the project may take longer.

- `py demo.py --prove-cancelled`, run in the clone after its cancel: Stellar refused an ordinary payment with contract error 9.
- `py demo.py --test`, run in the original folder and not the clone: 94 passed in 7.12 seconds.
- The README did not say to clone the repository first. That was added before this run.

On this computer `python3` is only a shortcut to the Microsoft Store. The README already says to use `py demo.py` on Windows.

## 2. Real models

**Claude Haiku 5.5: pass.** One paid call here and two in step 3, each with an answer limit of 40 tokens. Anthropic's API accepts the model name. The figures below are for the first call.

| | Input tokens | Output tokens |
|---|---|---|
| Anthropic's own usage figures, logged as they arrived | 20 | 24 |
| The gateway's answer and its billing record | 20 | 24 |

- By hand: 20 × $0.10 + 24 × $0.50 per million = $0.0000140. The gateway recorded an AI cost of 0.0000140.
- With the network fee of 0.0001103, the total was 0.0001243. Stellar shows a transfer of exactly 0.0001243 DUSD from the customer to the receiving account.
- After the cancel, the next question was refused with `insufficient_permission`. The gateway checks permission before it calls the model, so this was not a paid call.

This ran with `DEMO_MODE=true`, so the model was real but the payment was in DUSD, our own test token. The request was to run it outside demo mode. That needed Circle's USDC, which arrived later. The two calls in step 3 ran with `DEMO_MODE=false`.

**OpenAI: blocked.** `gpt-6-luna` has never been called. Whether it accepts our request is unknown.

Prices, checked in each company's own documentation:

| Model | Listed price per million tokens (input, cached, output) | Same as `config/prices.json` |
|---|---|---|
| `claude-haiku-5-5` | $0.10, $0.01, $0.50 for prompts up to 100,000 tokens | Yes. The gateway's 16 KB request limit keeps prompts below that |
| `gpt-6-luna` | $0.10, $0.01, $0.50 | Yes |

Sources: [Claude Haiku 5.5](https://platform.claude.com/docs/en/models/haiku-5-5/overview), [OpenAI pricing](https://developers.openai.com/api/docs/pricing.md).

## 3. Circle's test USDC

**Pass.** [Circle's faucet](https://faucet.circle.com) is a web page protected by reCAPTCHA, so a founder sent the 20 USDC by hand. Everything else ran from a script outside this repository, with `DEMO_MODE=false`, against the unmodified gateway. It used a fresh test account, `GDM2RTHTHKOGY3KC4HZ2EPVDHA67Q4E7ZKYFQIHNGR6OB2W5C4Z2IPZM`, with a trustline for USDC from Circle's issuer.

1. Allowed the gateway to take up to 0.10 USDC.
2. Asked Claude Haiku 5.5 two questions. Both were answered and paid:

| | Tokens in / out, from Anthropic and in our record | AI cost by hand and in our record | Network fee | Total | Moved on Stellar |
|---|---|---|---|---|---|
| First | 20 / 37 | 0.0000205 | 0.0001786 | 0.0001991 | 0.0001991 USDC |
| Second | 20 / 39 | 0.0000215 | 0.0001103 | 0.0001318 | 0.0001318 USDC |

3. Cancelled, then asked again. The request was refused with `insufficient_permission`.

The account ended with 19.9996691 USDC, which is 20 minus the two totals. The transactions are in step 4. `DEMO_MODE` was then set back to `true`.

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

**Note of 28 December 2026.** 01549eb5 does not show that the cap holds. It failed because its approval named another amount. [STATUS.md](STATUS.md#layer-1-26-december) says how the cap was proved instead.

From an earlier trial run on this computer, on DUSD contract `CAGVNMTTQ4H3OARGXRPSW45Y2FOREFEKRRD2BXTROCACEN4H3KMU6PF7`:

| Transaction | Observed |
|---|---|
| [6da5efa9…](https://stellar.expert/explorer/testnet/tx/6da5efa9fc6a709e18eca478b976d8e4c79461d29d0a10229f26a1c8f1e9956e) | `approve` 0.10, customer to gateway |
| [65e1f804…](https://stellar.expert/explorer/testnet/tx/65e1f804cec4b8741de123cc29d5ab4da3e4eea18a760bdee18e394cabd5a70b) | 0.0002011 DUSD, customer to receiving account |
| [586227fe…](https://stellar.expert/explorer/testnet/tx/586227feb53d6ce1bfeac7f11f5c50d79b1ea875c5790d26bd8cebdf875896d5) | 0.0001327 DUSD, customer to receiving account |
| [aefec581…](https://stellar.expert/explorer/testnet/tx/aefec581118527c37dc9f94c78a022db1fbcbdea239fb385d9fdab9110ea9f13) | `approve` 0, customer to gateway |

From the fresh clone in step 1, on DUSD contract `CB6KOE2MPWHARRQEYGWFOREQRXT57JUSVAVU6WQAKLZQJTYQXLGYPDBX`:

| Transaction | Observed |
|---|---|
| [56059853…](https://stellar.expert/explorer/testnet/tx/560598538b2ae16ee93c9b8fdb2b12af4eac233c568ad91e7bda9061f9691715) | `approve` 0.10, customer to gateway |
| [286929ac…](https://stellar.expert/explorer/testnet/tx/286929acc19ae321178bdb3abad414214cddf77cb89f428a2d45a73f2a3b5a1a) | 0.0002011 DUSD, customer to receiving account |
| [0b555138…](https://stellar.expert/explorer/testnet/tx/0b555138acacf1d3f860936555ed53aac3ed22365ed7dbd8be37170666d54ad6) | 0.0001327 DUSD, customer to receiving account |
| [5f71502b…](https://stellar.expert/explorer/testnet/tx/5f71502b58851b44f25585571c73f9336fb2d8a8e91dfe62827788b3bcb138e3) | `approve` 0, customer to gateway |

From the Claude check in step 2, on contract `CAGVNMTT…U6PF7`:

| Transaction | Observed |
|---|---|
| [00ca40b1…](https://stellar.expert/explorer/testnet/tx/00ca40b11f9519701a74eb76ddb9632715bbb7ee370cb727ba73f984982200cb) | `approve` 0.10, customer to gateway |
| [9e04f32f…](https://stellar.expert/explorer/testnet/tx/9e04f32f12b0d0ce3d220677bf03bf3bb2d5b84c4a0ebc50ea93eb19dd755887) | 0.0001243 DUSD, customer to receiving account |
| [5b3a5331…](https://stellar.expert/explorer/testnet/tx/5b3a53310afbf4fc7f14308c16e727264e60369de5fa961a5f353e32c8705826) | `approve` 0, customer to gateway |

From the USDC flow in step 3. The approvals and the two payments are calls to Circle's token contract `CBIELTK6YBZJU5UP2WWQEUCYKLPU6AUNZ2BQ4WWFEIE3USCIHMXQDAMA`, and the asset's issuer is Circle's, `GBBD47IF…LFLA5`:

| Transaction | Observed |
|---|---|
| [1b8fe770…](https://stellar.expert/explorer/testnet/tx/1b8fe77095dfa62511a2b29fa5c905aa9c55b6e40e41b9c2f731923a2c986f50) | 20 USDC, from the faucet account `GAYF33NN…` to the test account |
| [13b82751…](https://stellar.expert/explorer/testnet/tx/13b827516028f8f3a2ce5f88edb8fde78b158ff862f3960476eb2b610c7efe07) | `approve` 0.10, test account to gateway |
| [28a44452…](https://stellar.expert/explorer/testnet/tx/28a44452d363795729e19c545cfa635f11452eb3f9fe5018fe1b4e7778ace62a) | 0.0001991 USDC, test account to receiving account |
| [d9450081…](https://stellar.expert/explorer/testnet/tx/d945008169966a7b662b2299f5435e6998684eea7f7241106503def8a99771aa) | 0.0001318 USDC, test account to receiving account |
| [9126d361…](https://stellar.expert/explorer/testnet/tx/9126d3616da228ab5aaaf933949ed5be8317f6f01c7bda961ed0e15d6aa7d01d) | `approve` 0, test account to gateway |

## 5. README

Demo mode is still the default. Added the `git clone` step, which was missing, a section that says what demo mode simulates and how to switch to real models and Circle's USDC, a Windows form of the example command, and a link to this file.

## 7. Publish

`.env` and `data/` are listed in `.gitignore`, and neither is in any commit.

Before the push, every object in the full commit history was searched for API keys, GitHub, AWS and Google tokens, private key blocks, gateway tokens, Stellar secret keys, runs of 12 seed-phrase words, and the exact secrets in this computer's `.env`. Nothing was found.

OpenAI was left untested, and the founders agreed to publish with that stated.

## What still needs the founders

1. Try the Varial wallet with [WALLET_TEST.md](WALLET_TEST.md).
2. Decide whether to get an OpenAI key. Without one, `gpt-6-luna` stays untested.
