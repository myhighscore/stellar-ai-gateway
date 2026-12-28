# Pay-as-you-go AI gateway on Stellar

One address for several AI models, paid from your own Stellar account after each answer. There is no deposit with us and no card.

The gateway holds a key on **your own smart account**, and that key can do one thing there: take one token, up to a daily budget, to one address, until a date you choose. Stellar, not our software, checks this on every payment. You can remove the key without us.

A basic version, where you approve an allowance, needs only an ordinary Stellar wallet.

It is for independent developers who want models from more than one AI company without an account, a card and a prepaid balance at each one. It runs on **Stellar testnet only**. Nothing in it has real value.

## How to run

**You need** Python 3.11 or later, Node.js 22.12 or later, Git and an internet connection. On Debian and Ubuntu, also the `python3-venv` package. You do not need a wallet, an AI key or an account.

```
git clone https://github.com/yazanmuhsen/stellar-ai-gateway.git
cd stellar-ai-gateway
python3 demo.py
```

The first run took one to three minutes on our computers. It installs packages into `.venv`, builds the page, creates and funds testnet accounts, and starts the gateway. Then a simulated customer signs in, allows 0.10, asks two questions, cancels, and is refused. It prints a link for the permission, each payment and the cancellation, and keeps serving the page at <http://localhost:8000>. Press Ctrl+C to stop.

To see the smart account, stop the first demo and run:

```
python3 demo.py --smart-account
```

On Windows, use `py demo.py` and `py demo.py --smart-account`.

This is part of what it printed on 28 December 2026, without the links, which are [below](#on-testnet). DUSD is our own test dollar.

```
4. Added a rule: the gateway may take up to 0.10 DUSD a day for seven days,
   and only to its receiving address GDWJ3BL4PULEGFPKNDCKCMIZWK3PREDKZPGOAODW5HZ5LDY3SQPB7RIJ
6. Asked: How do I pay for this answer?
   AI cost 0.0000227 + network fee 0.0117317 = 0.0117544 DUSD
7. Asked: Who can stop the payments?
   AI cost 0.0000225 + network fee 0.0000000 = 0.0000225 DUSD
   Credit from an earlier payment, which cost less than estimated, lowered this fee by 0.0010237
8. Can the gateway's key spend more than the budget?
The policy refused it. The spending history and the balance did not change.
Reason: error 3221 (spending limit exceeded)
9. Can the gateway's key send the money to its own address?
The policy refused it. The spending history and the balance did not change.
Reason: error 3245 (recipient not allowed)
10. Removed the gateway's rule directly on Stellar
11. Asked again and was refused: Your remaining cap is 0.0000000 and this request could cost up to 0.0120649 DUSD. Grant a higher cap, or ask for a shorter answer.
```

If testnet does not answer, the demo stops and says so. Run the same command again: an answer left unpaid is paid first. If the very first run stopped because `python3-venv` was missing, install it and delete the `.venv` folder before you run again.

| Command | What it does |
|---|---|
| `python3 demo.py --serve` | Starts the gateway and the page without the simulated customer |
| `python3 demo.py --keep-grant` | Runs the customer, leaves the permission open, and prints the customer's gateway token. Stop it with Ctrl+C before you run the next command |
| `python3 demo.py --prove-cap` | Sends a payment one unit above the limit. Run `--keep-grant` first |
| `python3 demo.py --smart-account --prove-recipient` | Sends a payment to another address. Run `--smart-account --keep-grant` first |
| `python3 demo.py --cancel` | Cancels the simulated customer's permission. Works with the gateway off |
| `python3 demo.py --prove-cancelled` | After a cancel, asks Stellar whether an ordinary payment would work. Sends nothing |
| `python3 demo.py --test` | Runs the automated tests. Works offline once installed |

Add `--smart-account` to use the smart account in place of the allowance.

### Settings

`demo.py` creates `.env` from `.env.example` and fills in new testnet keys. You can change:

| Name | Example | Meaning |
|---|---|---|
| `PAYMENT_METHOD` | `allowance` | `smart_account` does the same as adding `--smart-account` |
| `OPENAI_API_KEY` | `your-openai-key` | Optional. Adds `gpt-6-luna` |
| `ANTHROPIC_API_KEY` | `your-anthropic-key` | Optional. Adds `claude-haiku-5-5` |
| `DEMO_MODE` | `true` | `true` pays in DUSD, our test dollar. `false` pays in Circle's testnet USDC |
| `DEMO_DELAY_SECONDS` | `0` | Testing only. The demo model waits this long, 0 to 45 seconds |
| `PORT` | `8000` | Port on this computer. If you change it, change it in `examples/chat.py` too |

`.env` also holds the gateway's own testnet key. It is never committed.

### Switch to real models and Circle's USDC

Each works without the other. After changing `.env`, stop the gateway with Ctrl+C and start it again.

- **Real models:** put your own key after `OPENAI_API_KEY=` or `ANTHROPIC_API_KEY=`. One is enough. The company bills you for its use. The demo model stays in the list, labelled as simulated.
- **Circle's testnet USDC:** set `DEMO_MODE=false` and run `python3 demo.py --serve`. The simulated customer and the throwaway wallet are not available in this mode. You need a testnet wallet with a trustline for USDC and funds from [Circle's faucet](https://faucet.circle.com), which is a web page. [WALLET_TEST.md](WALLET_TEST.md) has the steps.

### Use it from your code

Copy your gateway token from the page, then:

```
GATEWAY_TOKEN=your-gateway-token .venv/bin/python examples/chat.py
```

In PowerShell on Windows: `$env:GATEWAY_TOKEN="your-gateway-token"; .venv\Scripts\python examples\chat.py`

[examples/chat.py](examples/chat.py) is ordinary code for OpenAI's Python library. Only the address and the key differ. Streaming, images and tools are not supported, and unknown fields such as `temperature` are refused rather than ignored.

## What each layer does

Both use the same gateway, prices and page.

**Layer 1, an allowance**

1. **Sign in.** Your wallet signs one message, and you get a gateway token. There is no password, and the gateway never sees your key.
2. **Allow.** Your wallet calls `approve` on the token contract: this gateway may take up to 0.10, for seven days.
3. **Ask.** Your app calls `POST /v1/chat/completions`, as OpenAI's Python library does. Before a model is called, the gateway reads your balance and limit from Stellar, and refuses if they could not cover the highest possible cost.
4. **Pay.** You get the answer. Then the gateway calls `transfer_from` for the exact amount. Each answer has its own transaction.
5. **Cancel.** Your wallet calls `approve` with 0. This goes straight to Stellar.

**Layer 2, a smart account with a daily budget**

1. **Sign in** as above.
2. **Create a smart account.** It is a small program on Stellar that holds your money. Only your passkey (fingerprint, face or device PIN) controls it.
3. **Add money** to it.
4. **Allow.** Your passkey approves one rule for the gateway's key: `transfer` of this token only, up to 0.10 in any 24 hours, only to our receiving address, for seven days.
5. **Ask** and **pay** as above. The gateway's key signs one `transfer` for each answer.
6. **Remove access.** Your passkey removes the rule. This goes straight to Stellar.

| | Allowance | Smart account |
|---|---|---|
| What limits the gateway | One total, until a date | An amount in any 24 hours, one address to pay, until a date |
| The most it could take in seven days, with the 0.10 above | 0.10 | About 0.80, because the budget renews |
| What a thief with the gateway's key could do | Send what is left of every allowance to any address | Move money only to our receiving address, within each budget |
| What you need | A Stellar wallet | A browser with passkeys, and a Stellar wallet to sign in |

The page can make a throwaway test wallet for either.

```mermaid
flowchart LR
  App["Your app"] -->|"question and token"| GW["Gateway (Python)"]
  GW -->|"answer"| App
  GW --> AI["OpenAI, Anthropic or the demo model"]
  GW -->|"read the limit, then take the payment"| ST["Stellar testnet"]
  You["Your wallet or passkey"] -->|"allow or cancel"| ST
```

If a payment fails after an answer was given, that wallet gets no more answers until the amount is paid. One answer is not charged twice, even after a crash: the transaction's hash is saved before it is sent, and a new payment is made only when the old one can no longer happen.

### Try the page with a passkey

```
python3 demo.py --serve --smart-account
```

Open <http://localhost:8000>, not `http://127.0.0.1:8000`: a passkey belongs to a name, not to a number. Choose **Use a throwaway test wallet** and follow the numbered steps on the page. [L2_PASSKEY_TEST.md](L2_PASSKEY_TEST.md) says what you should see.

### Cancel without the gateway

**Layer 1** needs none of our code, only the [Stellar CLI](https://developers.stellar.org/docs/tools/cli) with your wallet added to it as `mywallet`. The contract and gateway addresses are shown at <http://localhost:8000/config>, so note them while the gateway runs.

```
stellar contract invoke --id TOKEN_CONTRACT --source-account mywallet --network testnet -- \
  approve --from YOUR_ADDRESS --spender GATEWAY_ADDRESS --amount 0 --live_until_ledger 0
```

**Layer 2** needs our page, because a passkey works only at the address where it was made. Stop the gateway, and serve the page on its own from the project folder:

```
python3 -m http.server 8000 --bind 127.0.0.1 --directory web/dist
```

On Windows, start it with `py` in place of `python3`. Open <http://localhost:8000> in the browser that made the account and press **Remove access**.

## On testnet

| What it shows | What Stellar recorded | Transaction | UTC |
|---|---|---|---|
| The key's limits | `add_context_rule`: one token, 1000000 units (0.10) in 17280 ledgers (about a day), one recipient, until ledger 6610420 | [59eb423f…](https://stellar.expert/explorer/testnet/tx/59eb423f127dd200a1ab1d024e87df3232cce1b1860437b8e0ec4a954009f3d3) | 28 Dec 2026, 15:16 |
| Payment from a smart account | `transfer` of 0.0117544 DUSD from `CCXW…AWBM` to our receiving address `GDWJ…7RIJ` | [b31a4d53…](https://stellar.expert/explorer/testnet/tx/b31a4d536ef1e2e7acd1e7eb9712ee551f479b8da8dd119c5f7f665b17063972) | 28 Dec 2026, 15:16 |
| Over the daily budget | **Failed**, error 3221: `transfer` of 0.0882232 when 0.0882231 was left | [efb35814…](https://stellar.expert/explorer/testnet/tx/efb358145a33d5df19d1fdfa77c3efe0cdba2a02a80e00f07b7589210f5d61de) | 28 Dec 2026, 15:16 |
| To another address | **Failed**, error 3245: `transfer` of 0.0005000 to the gateway's own address `GDHU…3CYX` | [b12f8bbc…](https://stellar.expert/explorer/testnet/tx/b12f8bbc4c84feb425ea905a6f092ed163d8a60cf8c431dde1e804fbb77ff267) | 28 Dec 2026, 15:16 |
| Access removed | `remove_context_rule` | [de5dffce…](https://stellar.expert/explorer/testnet/tx/de5dffcee13af80c519250bab24ee165f1f7bbf37f298d424c1ffe6e13c09d5d) | 28 Dec 2026, 15:16 |
| Layer 1: payment | `transfer_from` of 0.0002013 DUSD | [6e9bfb29…](https://stellar.expert/explorer/testnet/tx/6e9bfb2902c3a44c84b0f391e566c324ee0aafa5a7b6bc3cf7c049fd6ce17d47) | 28 Dec 2026, 15:15 |
| Layer 1: over the allowance | **Failed**, error 9: `transfer_from` of 0.0997063 when 0.0997062 was left | [57a318b9…](https://stellar.expert/explorer/testnet/tx/57a318b910f41b4450a048796143351725a5fff58d36d2a5513ce045f5660e74) | 28 Dec 2026, 15:19 |
| Layer 1: Circle's USDC, for an answer from Claude Haiku 5.5 ([details](VERIFICATION.md#3-circles-test-usdc)) | `transfer_from` of 0.0001991 USDC | [28a44452…](https://stellar.expert/explorer/testnet/tx/28a44452d363795729e19c545cfa635f11452eb3f9fe5018fe1b4e7778ace62a) | 26 Dec 2026, 22:35 |

An explorer may show only that a payment failed. For about seven days after a transaction, the Stellar CLI also shows the error number: `stellar tx fetch events --network testnet --hash HASH`.

These contracts were on testnet on 28 December 2026:

| Contract | Address on testnet | Deployed by |
|---|---|---|
| Recipient policy: pay only listed addresses | [`CDG4KCV4A7WEV4RKGJMYCCBCGX7WMQN3H5VOT5UV4IMYJBPYYQE2SKIS`](https://stellar.expert/explorer/testnet/contract/CDG4KCV4A7WEV4RKGJMYCCBCGX7WMQN3H5VOT5UV4IMYJBPYYQE2SKIS) | Us |
| Daily budget policy | [`CC3CEYQAP6NPNFIYSWL5MVZRCPJZGWX4XO7WDEJOUVGO2FZX5OONYPA5`](https://stellar.expert/explorer/testnet/contract/CC3CEYQAP6NPNFIYSWL5MVZRCPJZGWX4XO7WDEJOUVGO2FZX5OONYPA5) | Smart Account Kit team |
| Passkey verifier | [`CC7EKIHQP3TN4CARQDND6CEOY2UXLWWC2X5GHTD5NLAT7BG5GPZIOM3F`](https://stellar.expert/explorer/testnet/contract/CC7EKIHQP3TN4CARQDND6CEOY2UXLWWC2X5GHTD5NLAT7BG5GPZIOM3F) | Smart Account Kit team |
| Verifier for the gateway's key | [`CAAVTMCBXEIBPR64EAASKFXERVPYFZA2JYP5A3BG6PESWEFUJX5IHKN4`](https://stellar.expert/explorer/testnet/contract/CAAVTMCBXEIBPR64EAASKFXERVPYFZA2JYP5A3BG6PESWEFUJX5IHKN4) | Smart Account Kit team |
| The smart account in the table above. Each user gets a copy of the same program | [`CCXWB25N6IOMV7LRR5JRVD26FGNHGWN4OJJWZKQLUROENTTBXU2YAWBM`](https://stellar.expert/explorer/testnet/contract/CCXWB25N6IOMV7LRR5JRVD26FGNHGWN4OJJWZKQLUROENTTBXU2YAWBM) | Program: Smart Account Kit team. Copy: the user |
| DUSD in the table above. Each fresh clone makes its own | [`CD63K5WC2S4SB6N2LKAZWWTKJKMTXZZG47QUVZLLNTWAW7JV6W6P4FWR`](https://stellar.expert/explorer/testnet/contract/CD63K5WC2S4SB6N2LKAZWWTKJKMTXZZG47QUVZLLNTWAW7JV6W6P4FWR) | `demo.py` |

## Credits

We wrote no smart contract.

- **OpenZeppelin** wrote the smart account and all the policies and verifiers above, in [stellar-contracts](https://github.com/OpenZeppelin/stellar-contracts). The account and the daily budget are from v0.8.0, the verifiers from an earlier commit, and the recipient policy from commit [`bb10b0a`](https://github.com/OpenZeppelin/stellar-contracts/tree/bb10b0a51dd331e6cacb6adf7bf87b706e413a12/examples/multisig-smart-account/recipient-guard-policy).
- **The Smart Account Kit team** deployed all of these except the recipient policy on testnet, and wrote [the kit](https://github.com/stellar/smart-account-kit) that our page uses. Their records are [here](https://github.com/stellar/smart-account-kit/blob/main/docs/deployments-stellar-accounts-0.8-2026-10-25.md) and, for the verifiers, [here](https://github.com/stellar/smart-account-kit/blob/main/docs/deployments-protocol-27-2026-07-09.md).
- **We** deployed the recipient policy, unchanged. [DECISIONS.md](DECISIONS.md#the-recipient-limit-fr-16) has the commands to build it again and compare.
- **Stellar's** token contract is built into the network.

## What a request costs

`AI cost + network fee`, each rounded up to 0.0000001. The AI cost is the token counts the provider reports, at the provider's list price in [config/prices.json](config/prices.json), with no markup.

**On short answers the network fee is larger than the AI cost.** One demo answer has an AI cost of 0.0000227. In test dollars, the network fee for it is about:

| | Allowance | Smart account |
|---|---|---|
| Usual payment | 0.00011 | 0.00085 |
| First payment from a new smart account | | 0.010 |
| First payment under a new rule on the same account | | 0.006 |

First payments also pay rent for storage on Stellar. You are charged an estimate, because the amount must be fixed before the payment is sent. If the real fee is lower, the difference comes off your next charges. The fee for one answer is never more than 0.1 XLM, which is 0.0118 test dollars. [DECISIONS.md](DECISIONS.md#the-recipient-limit-fr-16) has the measurements.

## What is unfinished, mocked or manual

**Simulated or done by hand**
- **The demo model is fake.** It returns fixed text, calls no AI and has an invented price. It is labelled as simulated in the model list, in its answers and on the page. The payments for it are real testnet transactions.
- **DUSD is our own test dollar**, issued by `demo.py`. It is not Circle's USDC.
- **The customer in the demo is a script** with its own throwaway wallet. For the smart account it uses a software key in place of a passkey. The page uses a real passkey.
- **Fixed prices.** Model prices are copied by hand, with the date. The XLM price that converts the network fee is a fixed number in the same file. We top up our accounts at the AI companies by hand.

**Not tested**
- **A passkey on a real device.** Our automated check of the page used Chrome's simulated passkey device. Nobody has tried a fingerprint reader or a phone yet.
- **Safari, Firefox and Edge**, and the **Varial** wallet extension.
- **Layer 2 anywhere but on Linux**, and with anything but the demo model and DUSD.
- **The OpenAI model.** Its adapter is tested only against sample replies written from OpenAI's documented format, so only one real provider is verified. Claude Haiku 5.5 has answered three questions, and each charge was checked against Anthropic's own token counts.

**Known fault**
- **`python3 demo.py --prove-cap` proves less than it says for Layer 1.** Its payment does fail on Stellar, but because its approval names another amount, before the allowance is checked. The error 9 it prints comes from a simulation. We sent the failed Layer 1 payment in the table above with a corrected copy of the script, which is not in this repository. With `--smart-account` the command is right.

**Limits**
- **You trust us for two things that Stellar cannot check:** the token counts, and an honest page. A changed page could ask your passkey to approve something else.
- **We trust each user for one answer.** Someone who cancels before we collect gets that answer free, and no more until it is paid.
- **A smart account can be managed only in the browser that made it**, and the page cannot move money back out of it.
- **In this demo, the receiving account's key is on the same computer as the gateway**, in `data/receiver.json`. The gateway never opens it, but someone who takes over the whole computer could. In real use it must be kept elsewhere.
- **One payment at a time.** The gateway sends one transaction after another, roughly one every five seconds, which suits a demo and not a busy service.
- **Not built:** Layer 3, payment in EURC or XLM.

**To settle before any real use**
- **The smart account contracts have not been audited in the versions used here.** [The kit's security page](https://github.com/stellar/smart-account-kit/blob/main/SECURITY.md) says that OpenZeppelin's audit covers an earlier version and that the kit itself has had none. The recipient policy is newer still: it is in OpenZeppelin's release candidate v0.9.0-rc.1, not in a full release.
- **Reselling model access.** [Anthropic's terms](https://www.anthropic.com/legal/commercial-terms?facet2=pdf) forbid it without approval, and [OpenAI's](https://openai.com/policies/business-terms) forbid reselling access to an account.

## Code

| Path | What is in it |
|---|---|
| `gateway/` | The server. `chat.py` runs a request, `billing.py` does prices and charge states |
| `gateway/payments/` | `base.py` is the payment interface, `allowance.py` is Layer 1, `smart_account.py` is Layer 2, and `linking.py` connects a wallet to its smart account |
| `web/` | The page, in plain JavaScript. Allowing and cancelling are in `src/permission/` |
| `customer/` | The simulated customers. The gateway never imports them |
| `tools/` | Testnet setup, and the checks that Stellar enforces the limits |
| `tests/` | Automated tests, with an in-memory payment, a stand-in for Stellar and fake providers. `browser/` drives the page in Chrome |

[STATUS.md](STATUS.md) has test results and more transactions. [VERIFICATION.md](VERIFICATION.md) has the Layer 1 checks on a second computer. [DECISIONS.md](DECISIONS.md) has the reasons behind the choices. [AGENTS.md](AGENTS.md) has the rules for changing the code. The design is in [requirements/ARCHITECTURE.md](requirements/ARCHITECTURE.md).

Licensed under [MIT](LICENSE).
