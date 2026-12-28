# Status

Written 28 December 2026 for commit `df3bdb9`. Everything is on Stellar testnet.

**Both layers work end to end with the demo model and DUSD, our own test dollar.** Layer 1 is the allowance. It has also worked with Claude Haiku 5.5 paid in Circle's testnet USDC. Layer 2 is the smart account with a daily budget. It has run only on Linux, and only with a simulated passkey device.

**Not run:** the OpenAI model, the Varial extension, and a passkey on a real device.

Independent check of Layer 2: in progress.

## Both layers, 28 December

Run in one cloud Linux session (Python 3.13.18, Node 22.24.0, Google Chrome for Testing 159), in a fresh clone with nothing edited.

| What | Commit | Result |
|---|---|---|
| `python3 demo.py`, the first run | `26cca6f` | Pass, 83 seconds |
| `python3 demo.py --smart-account` | `26cca6f` | Pass, 52 seconds |
| Every other command in the README, in its Linux form | `26cca6f` or `df3bdb9` | Pass, except the Layer 1 `--prove-cap`. See [the correction](#correction) |
| The page with a smart account: `node page.mjs` in `tests/browser`, with Chrome's simulated passkey device | `df3bdb9` | All 11 checks pass |
| The same with `remove-midway`: an unpaid answer blocks its wallet, and no other, until it is paid | `df3bdb9` | All 5 checks pass |
| The page with an allowance: `node page.mjs allowance` | `df3bdb9` | All 3 checks pass |
| The gateway killed five times, at different moments around a payment from a smart account | `df3bdb9` | Five answers, five payments, and the account lost exactly the sum of the five totals |
| [L2_PASSKEY_TEST.md](L2_PASSKEY_TEST.md), steps 4 to 21, with the same simulated device | `df3bdb9` | Pass. Every quoted sentence is what the page shows |
| The recipient policy built again from OpenZeppelin's commit `bb10b0a` | | Its hash equals that of the program on testnet |

One earlier run, on `ece9c6c`, stopped because Stellar's server was busy. The same command run again paid the open answer first and finished. Since `26cca6f` the programs ask a busy server again by themselves.

In a later run, one payment did not reach Stellar's ledger, and we stopped the gateway while it was waiting. After the restart it waited until that transaction had expired. Then it sent one new payment, which went through: [49f648bd…](https://stellar.expert/explorer/testnet/tx/49f648bdad39fd82813a6a2db2df3cb64af687fc0d80f3665dcd9d1ea12ee025).

Layer 2 tests, with their names from `requirements/TEST_CASES.md`:

| Test | Result |
|---|---|
| FR-14a to FR-14f, FR-15b, FR-16b, FR-17a, FR-17c, FR-18b, FR-18c | Pass on the page, with the simulated passkey device |
| FR-15a, FR-16a, FR-17b, FR-18a | Pass with the commands in the README. After FR-16a, the ordinary payment was checked by simulation and not sent |
| FR-14g | Only as an automated test |
| FR-15c | Not run. It needs 24 hours |

## Layer 1, 26 December

Run in one cloud Linux session (Python 3.13, Node 22.24), not on the founders' computers. Checks from 27 December, on the founders' own Windows computer, are in [VERIFICATION.md](VERIFICATION.md).

| What | How |
|---|---|
| One command from a fresh clone | `python3 demo.py` in a new folder with empty package caches: 82 seconds, nothing edited |
| Sign in, allow, ask, pay, cancel, refused | The simulated customer, and the page in Chrome with a throwaway wallet |
| The charge equals the recorded total, and goes to the receiving address | Read the transfer event of a payment from Stellar: 2,007 units, and the record says 0.0002007 |
| Stellar enforces the cap | A simulated payment one unit above the cap was refused with contract error 9. For the payment that was sent, see [the correction](#correction) |
| Cancelling works with the gateway off | Cancelled with the server stopped, then Stellar refused an ordinary payment |
| An unpaid answer blocks the wallet, then settles | Cancelled during an answer, was refused, allowed again, and both answers were paid once |
| No double charge after a crash | Killed the gateway five times at different moments. Five answers, five payments, and the wallet lost exactly the sum of the five totals |

### Correction

`python3 demo.py --prove-cap` for Layer 1 sends a payment whose approval names another amount. Stellar refuses it for that reason, before it looks at the allowance. So the payment of 26 December, [01549eb5…](https://stellar.expert/explorer/testnet/tx/01549eb5355e37d67f1a1a9dfdfe2f46f08716eb367f81565a5c121e01df288e), does not show that the cap holds. The error 9 that the command prints comes from a simulation.

On 28 December we sent such a payment with a matching approval, and Stellar did refuse it with error 9: [57a318b9…](https://stellar.expert/explorer/testnet/tx/57a318b910f41b4450a048796143351725a5fff58d36d2a5513ce045f5660e74). The changed script is not in this repository. The command itself is not corrected yet. With `--smart-account` it is right.

## Manual tests of Layer 1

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
| 9 | NFR-2a, `--prove-cap` | Failed on the network, but for another reason. See [the correction](#correction) |
| 10 | FR-13a, FR-9a, FR-9b, FR-4a and FR-4b on the page | Pass. FR-9b was a page reload only, without restarting the gateway |
| 11 | NFR-5a, stop during payment, five times | Pass. Used a hard kill and restarted at once, which is stricter than the written test |
| 12 | NFR-1b and NFR-3b, pasted secret key, and no prompt, token or key in the logs and database | Pass |
| 13 | NFR-10a, mainnet setting refused | Pass |
| 14 | NFR-8a, automated tests with no network | Pass |
| 15 | FR-2b and FR-2c, one question to each real model | Claude Haiku 5.5: pass, on 27 December. OpenAI: **blocked**, no key |

The secret scan of the git history (NFR-3a) and the file list check (NFR-3c) were also clean.

**Skipped, for later:** FR-2a, FR-2e, FR-3a to FR-3d, FR-4c to FR-4e, FR-5b, FR-5d, FR-6a, FR-6d, FR-8a, FR-9c, FR-9d, FR-10a, FR-11a, FR-13b, NFR-1a, NFR-3d, NFR-4a to NFR-4e, NFR-5b, NFR-5c, NFR-6a, NFR-7b, NFR-9a, NFR-10b, SUB-7 and SUB-8. Automated tests cover much of FR-3, FR-11, NFR-4 and NFR-5b. All Layer 3 tests are skipped because that layer does not exist.

## Automated tests

`python3 demo.py --test`: **132 passed** in about 5 seconds, on 28 December. They pass without a network too.

They cover A-BILL, A-PRE, A-AUTH, A-PROV, A-PAY, A-STR and A-L2 from section 9, with these exceptions:
- **A-PRE-6** (expired grant): not separate. Stellar itself reports an expired allowance as 0, and the zero case is tested.
- **A-PAY-12** (gateway has no XLM) and **A-PAY-13** (app disconnects): not written.
- **A-STR-2:** the full set of billing tests runs against the in-memory payment. One test takes a paid, an unpaid and a settled answer through both real payment classes.
- **A-L3:** Layer 3 does not exist.

## On testnet

Every transaction in this file and in VERIFICATION.md was looked up again on Stellar's RPC server on 28 December. Each one exists, with the status and amount given here. The server keeps them for about seven days.

### 28 December, both layers

From the fresh clone, on commit `26cca6f`, between 15:15 and 15:19 UTC. DUSD contract: [`CD63K5WC2S4SB6N2LKAZWWTKJKMTXZZG47QUVZLLNTWAW7JV6W6P4FWR`](https://stellar.expert/explorer/testnet/contract/CD63K5WC2S4SB6N2LKAZWWTKJKMTXZZG47QUVZLLNTWAW7JV6W6P4FWR). Gateway: `GDHUVPEJXQCXXKIQROY4VERQDXMCJIIBKOFGBJ2AYCPNO5OWLMCO3CYX`. Receiving: `GDWJ3BL4PULEGFPKNDCKCMIZWK3PREDKZPGOAODW5HZ5LDY3SQPB7RIJ`. Smart account: [`CCXWB25N6IOMV7LRR5JRVD26FGNHGWN4OJJWZKQLUROENTTBXU2YAWBM`](https://stellar.expert/explorer/testnet/contract/CCXWB25N6IOMV7LRR5JRVD26FGNHGWN4OJJWZKQLUROENTTBXU2YAWBM).

| What | Transaction |
|---|---|
| Layer 1: allow 0.10 | [8bee1020…](https://stellar.expert/explorer/testnet/tx/8bee10207f7630c6821a01d0c2519f4f80aae25635e35529a163eae6075c913e) |
| Layer 1: first payment, 0.0002013 | [6e9bfb29…](https://stellar.expert/explorer/testnet/tx/6e9bfb2902c3a44c84b0f391e566c324ee0aafa5a7b6bc3cf7c049fd6ce17d47) |
| Layer 1: second payment, 0.0001328 | [3f2070e3…](https://stellar.expert/explorer/testnet/tx/3f2070e3ef6edb561fa76154e07b3612f38268f3aafad2428990454535eca8e2) |
| Layer 1: cancel | [db895123…](https://stellar.expert/explorer/testnet/tx/db895123e4144422b75b6c0000fd3773ca6d23968bec24abc45ab0de5415c6fb) |
| Layer 1: payment above the allowance, **failed as intended**, error 9 | [57a318b9…](https://stellar.expert/explorer/testnet/tx/57a318b910f41b4450a048796143351725a5fff58d36d2a5513ce045f5660e74) |
| Layer 2: 5 DUSD to the smart account | [9bfdf517…](https://stellar.expert/explorer/testnet/tx/9bfdf517d9d72b841e74ec912d66aec804776228fbb85e68fa077b8fcb37f94d) |
| Layer 2: add the gateway's rule | [59eb423f…](https://stellar.expert/explorer/testnet/tx/59eb423f127dd200a1ab1d024e87df3232cce1b1860437b8e0ec4a954009f3d3) |
| Layer 2: first payment, 0.0117544 | [b31a4d53…](https://stellar.expert/explorer/testnet/tx/b31a4d536ef1e2e7acd1e7eb9712ee551f479b8da8dd119c5f7f665b17063972) |
| Layer 2: second payment, 0.0000225 | [173faa18…](https://stellar.expert/explorer/testnet/tx/173faa183ce74550ca591c980e4e1b0fb9ac91e94216f16bea91f6287361e1f5) |
| Layer 2: payment above the budget, **failed as intended**, error 3221 | [efb35814…](https://stellar.expert/explorer/testnet/tx/efb358145a33d5df19d1fdfa77c3efe0cdba2a02a80e00f07b7589210f5d61de) |
| Layer 2: payment to another address, **failed as intended**, error 3245 | [b12f8bbc…](https://stellar.expert/explorer/testnet/tx/b12f8bbc4c84feb425ea905a6f092ed163d8a60cf8c431dde1e804fbb77ff267) |
| Layer 2: remove the rule | [de5dffce…](https://stellar.expert/explorer/testnet/tx/de5dffcee13af80c519250bab24ee165f1f7bbf37f298d424c1ffe6e13c09d5d) |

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
| Payment above the cap. Failed, but see [the correction](#correction) | [01549eb5…](https://stellar.expert/explorer/testnet/tx/01549eb5355e37d67f1a1a9dfdfe2f46f08716eb367f81565a5c121e01df288e) |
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

**Measured fee, Layer 1.** Every pull so far cost 9,333 or 9,334 stroops, about 0.0009 XLM or $0.0001. The gateway estimates 15,129 and credits the difference to the next charge. This answers open item 2 in DEV section 14. The fees of Layer 2 are in [DECISIONS.md](DECISIONS.md#the-recipient-limit-fr-16).

## Blocked

- **The OpenAI model.** We have no OpenAI key. The adapter passes tests against sample replies we wrote. Whether `gpt-6-luna` accepts the answer limit with reasoning off is still unconfirmed.
- **Varial.** There was no wallet extension to test with. The code follows the types in `@stellar/varial-sdk` 7.0.0. The same sign-in format works with the throwaway wallet.
- **A passkey on a real device.** It needs a person with a fingerprint reader, a camera, a PIN or a phone.

Nothing failed three times, so there is no `BLOCKERS.md`.

## What to do next

1. Do [L2_PASSKEY_TEST.md](L2_PASSKEY_TEST.md) on a real device. It also runs Layer 2 on Windows for the first time.
2. Correct the Layer 1 form of `--prove-cap` in `tools/prove.py`, then remove "Known fault" from the README.
3. Test Varial with Circle's testnet USDC (FR-4d): [WALLET_TEST.md](WALLET_TEST.md).
4. If we get an OpenAI key, add it to `.env`, run `python3 demo.py --serve`, and ask `gpt-6-luna` one short question (FR-2c, FR-5b).
