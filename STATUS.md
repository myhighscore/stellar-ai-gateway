# Status of Layer 1

Written 26 December 2026, 22:00 UTC. Everything below was run in one cloud Linux session (Python 3.13, Node 22.24), not on the founders' computers.

**Layer 1 works end to end with the demo model and DUSD, and with Claude Haiku 5.5 paid in Circle's testnet USDC. It has not been run with the OpenAI model or the Varial extension.** Checks from 27 December, on the founders' own computer, are in [VERIFICATION.md](VERIFICATION.md).

## What works, and how it was checked

| What | How |
|---|---|
| One command from a fresh clone | `python3 demo.py` in a new folder with empty package caches: 82 seconds, nothing edited |
| Sign in, allow, ask, pay, cancel, refused | The simulated customer, and the page in Chrome with a throwaway wallet |
| The charge equals the recorded total, and goes to the receiving address | Read the transfer event of a payment from Stellar: 2,007 units, and the record says 0.0002007 |
| Stellar enforces the cap | A payment one unit above the cap failed on the network, with contract error 9 |
| Cancelling works with the gateway off | Cancelled with the server stopped, then Stellar refused an ordinary payment |
| An unpaid answer blocks the wallet, then settles | Cancelled during an answer, was refused, allowed again, and both answers were paid once |
| No double charge after a crash | Killed the gateway five times at different moments. Five answers, five payments, and the wallet lost exactly the sum of the five totals |

## Manual tests

Names are from `requirements/TEST_CASES.md`.

| # | Test | Result |
|---|---|---|
| 1 | FR-12a and NFR-7a, full demo from a fresh clone | Pass. A new folder on the same machine, not a second computer |
| 2 | FR-12b, second run skips finished setup | Pass |
| 3 | FR-1a, `examples/chat.py` with the OpenAI library | Pass |
| 4 | FR-5a and FR-5c, cost by hand and amount on Stellar | Pass |
| 5 | FR-6b, FR-6c and FR-6e, exact limit and no permission | Pass. 0.0120644 refused, 0.0120645 answered |
| 6 | FR-7a to FR-7e, unpaid answer | Pass |
| 7 | FR-8b, FR-8c and FR-8e, cancel with the gateway off | Pass |
| 8 | FR-8d, the Stellar CLI command in the README | Pass with CLI 30.0.1, giving a test key directly instead of a saved `mywallet` |
| 9 | NFR-2a, `--prove-cap` | Pass |
| 10 | FR-13a, FR-9a, FR-9b, FR-4a and FR-4b on the page | Pass. FR-9b was a page reload only, without restarting the gateway |
| 11 | NFR-5a, stop during payment, five times | Pass. Used a hard kill and restarted at once, which is stricter than the written test |
| 12 | NFR-1b and NFR-3b, pasted secret key, and no prompt, token or key in the logs and database | Pass |
| 13 | NFR-10a, mainnet setting refused | Pass |
| 14 | NFR-8a, automated tests with no network | Pass |
| 15 | FR-2b and FR-2c, one question to each real model | Claude Haiku 5.5: pass, on 27 December. OpenAI: **blocked**, no key |

The secret scan of the git history (NFR-3a) and the file list check (NFR-3c) were also clean.

**Skipped, for later:** FR-2a, FR-2e, FR-3a to FR-3d, FR-4c to FR-4e, FR-5b, FR-5d, FR-6a, FR-6d, FR-8a, FR-9c, FR-9d, FR-10a, FR-11a, FR-13b, NFR-1a, NFR-3d, NFR-4a to NFR-4e, NFR-5b, NFR-5c, NFR-6a, NFR-7b, NFR-9a, NFR-10b, and all of section 8. Automated tests cover much of FR-3, FR-11, NFR-4 and NFR-5b. All Layer 2 and 3 tests are skipped because those layers do not exist.

## Automated tests

`python3 demo.py --test`: **94 passed** in about 4 seconds.

They cover A-BILL, A-PRE, A-AUTH, A-PROV, A-PAY and A-STR from section 9, with these exceptions:
- **A-PRE-6** (expired grant): not separate. Stellar itself reports an expired allowance as 0, and the zero case is tested.
- **A-PAY-12** (gateway has no XLM) and **A-PAY-13** (app disconnects): not written.
- **A-STR-2:** runs against the in-memory payment and `AllowancePayment`. The Layer 2 class does not exist yet.
- **A-L2 and A-L3:** later layers.

## On testnet

DUSD token contract: [`CA2YQVGOTRBZCHEPRFADJVZSIP5OSOKYQFCCGIGGP3UQ5NPSV3ZMWEXF`](https://stellar.expert/explorer/testnet/contract/CA2YQVGOTRBZCHEPRFADJVZSIP5OSOKYQFCCGIGGP3UQ5NPSV3ZMWEXF). It is Stellar's built-in token contract, switched on for our test dollar. Each fresh clone makes its own.

| Account | Address |
|---|---|
| Gateway | `GAK3DKE32UZWAVVPSZF7BFGNDPJFEI4KTGHVVKU4AQ3N7HSXE6WEQCPE` |
| Receiving | `GDIKY24DA5ZGU5LMHAC7KVGEOW4IW3I6FJQ7U4JQXZKI4FVDLRRG4SGY` |
| DUSD issuer | `GBZFHOP6OCQ7QQWXZPL5COEWKX4DZRSCYCD7QLVGODXFDIAOAINIYOMP` |
| Simulated customer | `GAGCVD2WGMJBHEZ7RNKC2EUXRCEE6HKBOPALIO4WHKSQB6KGRRN4ZGDA` |

Transactions, all from 26 December. They were fetched again from Horizon, Stellar's public API, on a second computer. Each one exists and matches its description: amount, asset, sender and receiver. [VERIFICATION.md](VERIFICATION.md) has the details.

| What | Transaction |
|---|---|
| Demo: allow 0.10 | [a6d5fa7a…](https://stellar.expert/explorer/testnet/tx/a6d5fa7ad2691c36d07b6055961f7578f158e6f575f3d952c4ebc07824a336d7) |
| Demo: first payment, 0.0002011 | [5485dbd2…](https://stellar.expert/explorer/testnet/tx/5485dbd29ce1e14ba610e77c94ca59efc0aae6218d5f9ac8de036be8b58ff6e5) |
| Demo: second payment, 0.0001327 | [10ab24f7…](https://stellar.expert/explorer/testnet/tx/10ab24f7875681601f6bdfb53549ea243ee239b3e2ee0df43d9dbab7095538e3) |
| Demo: cancel | [6376c2bc…](https://stellar.expert/explorer/testnet/tx/6376c2bcdbefd3162e8c7da5955b24b9eeedaa8088b204e299feb86609754f35) |
| Payment above the cap, **failed as intended** | [01549eb5…](https://stellar.expert/explorer/testnet/tx/01549eb5355e37d67f1a1a9dfdfe2f46f08716eb367f81565a5c121e01df288e) |
| Cancel with the gateway off | [7518ef79…](https://stellar.expert/explorer/testnet/tx/7518ef7987852f9a03b932e8d1b2212f2dd1a5fc222fdca46a8b7f66badac473) |
| Payment checked by hand, 0.0002007 | [ebfe2333…](https://stellar.expert/explorer/testnet/tx/ebfe233310367830635117aea00aebc1053bab0c706a44f5b05928252302a10c) |
| Allow, from the page | [4bc8cfef…](https://stellar.expert/explorer/testnet/tx/4bc8cfeffe42f0ce36bea10327f48c2de535c184c58a525345ae953087f9abd3) |
| Cancel, from the page | [b72967ca…](https://stellar.expert/explorer/testnet/tx/b72967ca80b03dfedcf4a0f3d03eb4a2b26856003fdd561d507f87bf1fc9c13c) |

On 27 December, from our own computer, with a new DUSD contract [`CAGVNMTTQ4H3OARGXRPSW45Y2FOREFEKRRD2BXTROCACEN4H3KMU6PF7`](https://stellar.expert/explorer/testnet/contract/CAGVNMTTQ4H3OARGXRPSW45Y2FOREFEKRRD2BXTROCACEN4H3KMU6PF7):

| What | Transaction |
|---|---|
| Claude Haiku 5.5: allow 0.10 | [00ca40b1…](https://stellar.expert/explorer/testnet/tx/00ca40b11f9519701a74eb76ddb9632715bbb7ee370cb727ba73f984982200cb) |
| Claude Haiku 5.5: payment for one answer, 0.0001243 | [9e04f32f…](https://stellar.expert/explorer/testnet/tx/9e04f32f12b0d0ce3d220677bf03bf3bb2d5b84c4a0ebc50ea93eb19dd755887) |
| Claude Haiku 5.5: cancel | [5b3a5331…](https://stellar.expert/explorer/testnet/tx/5b3a53310afbf4fc7f14308c16e727264e60369de5fa961a5f353e32c8705826) |

From the fresh clone on the same day, with DUSD contract [`CB6KOE2MPWHARRQEYGWFOREQRXT57JUSVAVU6WQAKLZQJTYQXLGYPDBX`](https://stellar.expert/explorer/testnet/contract/CB6KOE2MPWHARRQEYGWFOREQRXT57JUSVAVU6WQAKLZQJTYQXLGYPDBX):

| What | Transaction |
|---|---|
| Fresh clone: allow 0.10 | [56059853…](https://stellar.expert/explorer/testnet/tx/560598538b2ae16ee93c9b8fdb2b12af4eac233c568ad91e7bda9061f9691715) |
| Fresh clone: first payment, 0.0002011 | [286929ac…](https://stellar.expert/explorer/testnet/tx/286929acc19ae321178bdb3abad414214cddf77cb89f428a2d45a73f2a3b5a1a) |
| Fresh clone: second payment, 0.0001327 | [0b555138…](https://stellar.expert/explorer/testnet/tx/0b555138acacf1d3f860936555ed53aac3ed22365ed7dbd8be37170666d54ad6) |
| Fresh clone: cancel | [5f71502b…](https://stellar.expert/explorer/testnet/tx/5f71502b58851b44f25585571c73f9336fb2d8a8e91dfe62827788b3bcb138e3) |

With Claude Haiku 5.5 and Circle's testnet USDC on the same day, on Circle's token contract [`CBIELTK6YBZJU5UP2WWQEUCYKLPU6AUNZ2BQ4WWFEIE3USCIHMXQDAMA`](https://stellar.expert/explorer/testnet/contract/CBIELTK6YBZJU5UP2WWQEUCYKLPU6AUNZ2BQ4WWFEIE3USCIHMXQDAMA):

| What | Transaction |
|---|---|
| USDC: 20 from Circle's faucet | [1b8fe770…](https://stellar.expert/explorer/testnet/tx/1b8fe77095dfa62511a2b29fa5c905aa9c55b6e40e41b9c2f731923a2c986f50) |
| USDC: allow 0.10 | [13b82751…](https://stellar.expert/explorer/testnet/tx/13b827516028f8f3a2ce5f88edb8fde78b158ff862f3960476eb2b610c7efe07) |
| USDC: first payment, 0.0001991 | [28a44452…](https://stellar.expert/explorer/testnet/tx/28a44452d363795729e19c545cfa635f11452eb3f9fe5018fe1b4e7778ace62a) |
| USDC: second payment, 0.0001318 | [d9450081…](https://stellar.expert/explorer/testnet/tx/d945008169966a7b662b2299f5435e6998684eea7f7241106503def8a99771aa) |
| USDC: cancel | [9126d361…](https://stellar.expert/explorer/testnet/tx/9126d3616da228ab5aaaf933949ed5be8317f6f01c7bda961ed0e15d6aa7d01d) |

**Measured fee.** Every pull so far cost 9,333 or 9,334 stroops, about 0.0009 XLM or $0.0001. The gateway estimates 15,129 and credits the difference to the next charge. This answers open item 2 in DEV section 14.

## Blocked

- **The OpenAI model.** We have no OpenAI key. The adapter passes tests against sample replies we wrote. Whether `gpt-6-luna` accepts the answer limit with reasoning off is still unconfirmed.
- **Varial.** There was no wallet extension to test with. The code follows the types in `@stellar/varial-sdk` 7.0.0. The same sign-in format works with the throwaway wallet.

Nothing failed three times, so there is no `BLOCKERS.md`.

## What to do next

1. If we get an OpenAI key, add it to `.env`, run `python3 demo.py --serve`, and ask `gpt-6-luna` one short question (FR-2c, FR-5b).
2. Test Varial with Circle's testnet USDC (FR-4d), and keep the links for the README.
3. Then start Layer 2: add `gateway/payments/smart_account.py` with its linking endpoints, one line in `build_payment` in `gateway/main.py`, and `web/src/permission/smartAccount.js`.
