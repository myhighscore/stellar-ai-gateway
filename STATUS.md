# Status

Written 28 December 2026 for commit `5a1222c`. Everything is on Stellar testnet.

**Both layers work end to end with the demo model and DUSD, our own test dollar.** Layer 1 is the allowance. It has also worked with Claude Haiku 5.5 paid in Circle's testnet USDC. Layer 2 is the smart account with a daily budget. It has run only on Linux, and only with a software key or Chrome's simulated passkey device.

**Never run:** the OpenAI model, the Varial extension, a passkey on a real device, a smart account that pays for a real model or in Circle's USDC, Layer 2 on Windows, and anything on macOS.

## Both layers, 28 December

Run on one cloud Linux computer (Python 3.13.18, Node 22.24.0, Google Chrome for Testing 159) by the release manager of [PLAN.md](PLAN.md), who is an AI agent. The port was changed from 8000 to 8010.

| What | Commit | Result |
|---|---|---|
| Every `demo.py` command in the README, in a fresh clone with empty package caches. The first `python3 demo.py` took 2 minutes 45 seconds, the first `--smart-account` 59 seconds | `5a1222c` | Pass. The transactions are [below](#28-december-both-layers) |
| `python3 demo.py --test` | `5a1222c` | 197 passed, in 14 to 17 seconds, also without a network |
| [L2_PASSKEY_TEST.md](L2_PASSKEY_TEST.md), steps 4 to 21, with the simulated device | `5a1222c` | Pass. Every quoted sentence is what the page shows |
| [WALLET_TEST.md](WALLET_TEST.md), steps 8 to 18, in Circle's testnet USDC. A small program of ours took the place of Varial, so this says nothing about Varial itself | `5a1222c` | Pass. Every quoted text is what the page shows |
| Ctrl+C in the first run while it made `.venv`, installed, built the page and checked the accounts, and right after an answer | `654e8da`, and with `--smart-account` after an answer `5a1222c` | Pass. The same command went on each time, and the open answer was paid first |
| The page in Chrome: `node page.mjs` in `tests/browser`, then with `remove-midway` (an unpaid answer blocks its wallet, and no other, until it is paid), then with `allowance` | `5a1222c` | All 11, 5 and 3 checks pass |
| Stellar away at the start, and all transactions lost during a payment | `5a1222c` | Pass. The demo stopped and said so. The next run paid the open answer first and finished |
| A second gateway in the same folder, and `kill` | `5a1222c` | Pass. The second one did not start. `kill` stopped the demo and its gateway |

## Independent check

Two testers, AI agents who wrote none of the code, ran the tests of [TEST_CASES.md](requirements/TEST_CASES.md#11-run-log) and 56 of their own, on commits `a315eb0` and `64b7a73`. Of 222 checks, 194 passed, 19 found a fault, and 9 were blocked or cut. NFR-6a failed for both, so these are 18 faults:

| Fault | Fixed in | Tested again |
|---|---|---|
| Two gateways started in one folder collected one answer twice (EXTRA-7) | `bc6a71e` | In progress |
| On a busy testnet, the page's transactions were lost (FR-14a) | `3b8f411` | In progress |
| A budget that renews every two minutes was accepted as a daily one (ATTACK-15) | `71f3050` | In progress |
| Ctrl+C in the first seconds spoiled every later run (EXTRA-12). Tracebacks with Python 3.9 (EXTRA-13), or with another program on the port (EXTRA-24). A proxy setting hid the gateway (EXTRA-25) | `1be4ced` | In progress |
| Tracebacks for wrong values in `.env` (EXTRA-17). Its first line was ignored after a byte-order mark (EXTRA-10) | `c04fe99`, `ed6d273` | In progress |
| Three people asked for test money at once, and two got none (EXTRA-18) | `6f54331` | In progress |
| On a computer whose clock was slow, no payment succeeded, and nothing named the cause (EXTRA-30) | `523b8be` | In progress |
| Three automated tests passed although the code was broken on purpose (A-BILL-13, A-STR-1, A-STR-4) | `4d6a991` | In progress |
| Refusals that name the wrong cause or amount (NFR-6a) | In part, with EXTRA-18 and EXTRA-30 | In progress |
| 45 or 90 questions at once from one wallet stop the gateway for everybody, for 14 to 30 seconds (EXTRA-5) | Not fixed | |
| A gateway without XLM for fees keeps customers waiting 69 seconds and tells them to check their own wallet (EXTRA-19) | Not fixed | |
| If an AI company answers with something that is not JSON, the error is 500 and not 502 (EXTRA-27). Nothing is charged | Not fixed | |

What is left of NFR-6a: with an empty smart account the refusal speaks of "your wallet", and the refusal after an unpaid answer names the AI cost without the network fee.

## Layer 1, 26 December

It ran in a cloud Linux session on 26 December, and on 27 December on the founders' own Windows computer, with Claude Haiku 5.5 and with Circle's testnet USDC. [VERIFICATION.md](VERIFICATION.md) is the record of that day.

**Correction.** The payment above the cap of 26 December, [01549eb5…](https://stellar.expert/explorer/testnet/tx/01549eb5355e37d67f1a1a9dfdfe2f46f08716eb367f81565a5c121e01df288e), does not show that the cap holds. Its approval named another amount, and Stellar refused it for that, before it looked at the allowance. Since `fa8ca5a`, `python3 demo.py --prove-cap` approves exactly what it sends, and reads the reason from the payment itself. Stellar refused [6dde44e3…](https://stellar.expert/explorer/testnet/tx/6dde44e3e86eb3aa915a92e83487ad2b247329f81f9661903f0e8090ead04f7e) and [670ad8dd…](https://stellar.expert/explorer/testnet/tx/670ad8dd48fdf57cbc38f91b00631d9135fc702755a5883c35e75efd7ad0d5a9) with error 9, "not enough allowance".

## On testnet

Every transaction in this file and in VERIFICATION.md was looked up again on Stellar's RPC server on 28 December. Each one exists, with the status and amount given here. The server keeps them for about seven days.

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

| Account | Address |
|---|---|
| Gateway | `GAK3DKE32UZWAVVPSZF7BFGNDPJFEI4KTGHVVKU4AQ3N7HSXE6WEQCPE` |
| Receiving | `GDIKY24DA5ZGU5LMHAC7KVGEOW4IW3I6FJQ7U4JQXZKI4FVDLRRG4SGY` |
| DUSD issuer | `GBZFHOP6OCQ7QQWXZPL5COEWKX4DZRSCYCD7QLVGODXFDIAOAINIYOMP` |
| Simulated customer | `GAGCVD2WGMJBHEZ7RNKC2EUXRCEE6HKBOPALIO4WHKSQB6KGRRN4ZGDA` |

On 27 December these transactions were also fetched from Horizon, Stellar's public API, on a second computer. Each one exists and matches its description: amount, asset, sender and receiver. [VERIFICATION.md](VERIFICATION.md) has the details.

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

**Measured fee, Layer 1.** A payment usually costs 9,333 to 9,335 stroops, about 0.0009 XLM or $0.0001. The testers also saw 10,233 and 10,234. The gateway charges an estimate of 24,129 or 24,130 and credits the difference to the next charge. This answers open item 2 in DEV section 14. The fees of Layer 2 are in [DECISIONS.md](DECISIONS.md#the-recipient-limit-fr-16).

## Blocked

- **The OpenAI model.** We have no OpenAI key. The adapter passes tests against sample replies we wrote. Whether `gpt-6-luna` accepts the answer limit with reasoning off is still unconfirmed.
- **Varial.** There was no wallet extension to test with. The code follows the types in `@stellar/varial-sdk` 7.0.0. The same sign-in format works with the throwaway wallet.
- **A passkey on a real device.** It needs a person with a fingerprint reader, a camera, a PIN or a phone.

## What to do next

1. Do [L2_PASSKEY_TEST.md](L2_PASSKEY_TEST.md) on a real device. It also runs Layer 2 on Windows for the first time.
2. Test Varial with Circle's testnet USDC (FR-4d): [WALLET_TEST.md](WALLET_TEST.md).
3. If we get an OpenAI key, add it to `.env`, run `python3 demo.py --serve`, and ask `gpt-6-luna` one short question (FR-2c, FR-5b).
