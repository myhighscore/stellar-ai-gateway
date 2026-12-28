# Details

What [README.md](../README.md) leaves out: more commands and settings, how each layer works, cancelling without the gateway, more proofs, costs, and every known limit. Everything runs on Stellar testnet.

On Windows, use `py` in place of `python3`.

## The demonstration

The first run took one to three minutes on our computers. It installs packages into `.venv`, builds the page, creates and funds testnet accounts, and starts the gateway. Then a simulated customer signs in, allows 0.10, asks two questions, cancels, and is refused. It prints a link for the permission, each payment and the cancellation, and keeps serving the page at <http://localhost:8000>. Press Ctrl+C to stop.

This is part of what `python3 demo.py --smart-account` printed on 28 December 2026. The links are [below](#more-on-testnet). DUSD is our own test dollar.

```
4. Added a rule: the gateway may take up to 0.10 DUSD a day for seven days,
   and only to its receiving address GAOGRJPKFGV3SMSJKZJN6ZW75QI2NIXS6W3GFCC7ZRGHR2QN7UTXFXW3
6. Asked: How do I pay for this answer?
   AI cost 0.0000227 + network fee 0.0116255 = 0.0116482 DUSD
   Credit from an earlier payment, which cost less than estimated, lowered this fee by 0.0001745
7. Asked: Who can stop the payments?
   AI cost 0.0000225 + network fee 0.0000000 = 0.0000225 DUSD
   Credit from an earlier payment, which cost less than estimated, lowered this fee by 0.0011499
8. Can the gateway's key spend more than the budget?
The policy refused it. The spending history and the balance did not change.
Reason: error 3221 (spending limit exceeded)
9. Can the gateway's key send the money to its own address?
The policy refused it. The spending history and the balance did not change.
Reason: error 3245 (recipient not allowed)
10. Removed the gateway's rule directly on Stellar
11. Asked again and was refused: Your remaining cap is 0.0000000 and this request could cost up to 0.0120649 DUSD …
```

## If something goes wrong

- **Testnet does not answer.** The demo stops and says so. Run the same command again.
- **After any stop,** also Ctrl+C in the middle, run the same command again. If the program was killed (`kill -9`), wait a minute first. The set-up goes on where it stopped, an unpaid answer is paid first, and the demonstration starts again.
- **`.venv` is broken,** for example after an upgrade of Python. The next run makes it again. If `.venv` is a link or a file, `demo.py` stops and asks you to remove it.
- **"A gateway is already running in this folder".** Only one start at a time works in a folder.
- **You update from a version before commit `bc6a71e`.** Stop the old gateway first. On Linux and macOS, also run `chmod 700 data` once.
- **A step on the page is "not confirmed".** It may still go through. Wait three minutes and look at the numbers before you try again.

## More commands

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

## Settings

`demo.py` creates `.env` from `.env.example` and fills in new testnet keys. You can change:

| Name | Example | Meaning |
|---|---|---|
| `PAYMENT_METHOD` | `allowance` | `smart_account` does the same as adding `--smart-account` |
| `OPENAI_API_KEY` | `your-openai-key` | Optional. Adds `gpt-6-luna` |
| `ANTHROPIC_API_KEY` | `your-anthropic-key` | Optional. Adds `claude-haiku-5-5` |
| `DEMO_MODE` | `true` | `true` pays in DUSD, our test dollar. `false` pays in Circle's testnet USDC |
| `DEMO_DELAY_SECONDS` | `0` | Testing only. The demo model waits this long, 0 to 45 seconds |
| `PORT` | `8000` | Port on this computer. If you change it, change it in `examples/chat.py` too |

`.env` also holds the gateway's testnet key, and is never committed.

## Switch to real models and Circle's USDC

Each works without the other. After changing `.env`, stop the gateway with Ctrl+C and start it again.

- **Real models:** put your own key after `OPENAI_API_KEY=` or `ANTHROPIC_API_KEY=`. One is enough. The company bills you for its use.
- **Circle's testnet USDC:** set `DEMO_MODE=false` and run `python3 demo.py --serve`. The simulated customer and the throwaway wallet are not available in this mode. You need a testnet wallet with a trustline for USDC and funds from [Circle's faucet](https://faucet.circle.com). [WALLET_TEST.md](../WALLET_TEST.md) has the steps.

## Use it from your code

Text questions work through OpenAI's library. Copy your gateway token from the page, then:

```
GATEWAY_TOKEN=your-gateway-token .venv/bin/python examples/chat.py
```

In PowerShell on Windows: `$env:GATEWAY_TOKEN="your-gateway-token"; .venv\Scripts\python examples\chat.py`

[examples/chat.py](../examples/chat.py) is ordinary code for OpenAI's Python library. Only the address and the key differ. Streaming, images, tools and extra options such as `temperature` are refused.

## How each layer works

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
6. **Remove access.** Your passkey removes the rule, straight on Stellar.

| | Allowance | Smart account |
|---|---|---|
| What limits the gateway | One total, until a date | An amount in any 24 hours, one address to pay, until a date |
| The most it could take in seven days, with the 0.10 above | 0.10 | About 0.80, because the budget renews |
| What a thief with the gateway's key could do | Send what is left of every allowance to any address | Move money only to our receiving address, within each budget |
| What you need | A Stellar wallet, or the page's throwaway one | The same, and a browser with passkeys |

```mermaid
flowchart LR
  App["Your app"] -->|"question and token"| GW["Gateway (Python)"]
  GW -->|"answer"| App
  GW --> AI["OpenAI, Anthropic or the demo model"]
  GW -->|"read the limit, then take the payment"| ST["Stellar testnet"]
  You["Your wallet or passkey"] -->|"allow or cancel"| ST
```

If a payment fails after an answer was given, that wallet gets no more answers until the amount is paid. One answer is not charged twice, even after a crash: the transaction's hash is saved before it is sent, and a new payment is made only when the old one can no longer happen.

## Try the page with a passkey

```
python3 demo.py --serve --smart-account
```

Open <http://localhost:8000>, not `http://127.0.0.1:8000`: a passkey belongs to a name, not to a number. Choose **Use a throwaway test wallet** and follow the numbered steps on the page. [L2_PASSKEY_TEST.md](../L2_PASSKEY_TEST.md) says what you should see.

## Cancel without the gateway

**Layer 1** needs none of our code, only the [Stellar CLI](https://developers.stellar.org/docs/tools/cli) with your wallet added to it as `mywallet`. <http://localhost:8000/config> shows the contract and gateway addresses. Note them while the gateway runs.

```
stellar contract invoke --id TOKEN_CONTRACT --source-account mywallet --network testnet -- \
  approve --from YOUR_ADDRESS --spender GATEWAY_ADDRESS --amount 0 --live_until_ledger 0
```

**Layer 2** needs our page, because a passkey works only at the address where it was made. Stop the gateway, and serve the page on its own from the project folder:

```
python3 -m http.server 8000 --bind 127.0.0.1 --directory web/dist
```

On Windows, start it with `py` in place of `python3`. Open <http://localhost:8000> in the browser that made the account and press **Remove access**.

## More on testnet

| What it shows | What Stellar recorded | Transaction | UTC, 2026 |
|---|---|---|---|
| The key's limits | `add_context_rule`: one token, 1000000 units (0.10) in 17280 ledgers (about a day), one recipient, until ledger 6612927 | [0f6ee91e…](https://stellar.expert/explorer/testnet/tx/0f6ee91e855ee3d115cbb4db89da38581499abad7ce7744b3bb627a0ef9d39ba) | 28 Dec, 18:45 |
| Payment from a smart account | `transfer` of 0.0116482 DUSD from `CBVV…P5M7` to our receiving address `GAOG…FXW3` | [e87fbf22…](https://stellar.expert/explorer/testnet/tx/e87fbf2217f2ad0cefcb777296970e33c8bffd6535e5e5c4770f78e2830bca4d) | 28 Dec, 18:45 |
| Over the daily budget | **Failed**, error 3221: `transfer` of 0.0883294 when 0.0883293 was left | [5f795214…](https://stellar.expert/explorer/testnet/tx/5f795214fd423206bebf0ace13a9372157744016320276b5e1a110519c58cee5) | 28 Dec, 18:45 |
| To another address | **Failed**, error 3245: `transfer` of 0.0005000 to the gateway's own address `GCDO…WMNG` | [78bf961b…](https://stellar.expert/explorer/testnet/tx/78bf961be1e9ddb5307050a221667c5f8ee7b5793aa95deba917a30561af01f5) | 28 Dec, 18:45 |
| Access removed | `remove_context_rule` | [36d8df29…](https://stellar.expert/explorer/testnet/tx/36d8df2936ea34bc347ec0b53897d356814a03fcf1579244c8509f2372508590) | 28 Dec, 18:45 |
| Layer 1: payment | `transfer_from` of 0.0003075 DUSD | [3e89a184…](https://stellar.expert/explorer/testnet/tx/3e89a184b04e661d2768bb6adf5dbe6e188d6bdee066aa70deb1599a56647d5a) | 28 Dec, 18:43 |
| Layer 1: over the allowance | **Failed**, error 9: `transfer_from` of 0.0996019 when 0.0996018 was left | [670ad8dd…](https://stellar.expert/explorer/testnet/tx/670ad8dd48fdf57cbc38f91b00631d9135fc702755a5883c35e75efd7ad0d5a9) | 28 Dec, 18:44 |
| Layer 1: Circle's USDC, for an answer from Claude Haiku 5.5 ([details](../VERIFICATION.md#3-circles-test-usdc)) | `transfer_from` of 0.0001991 USDC | [28a44452…](https://stellar.expert/explorer/testnet/tx/28a44452d363795729e19c545cfa635f11452eb3f9fe5018fe1b4e7778ace62a) | 26 Dec, 22:35 |

An explorer may not show the error number. For about seven days after a transaction, the Stellar CLI does: `stellar tx fetch events --network testnet --hash HASH`.

These contracts were on testnet on 28 December 2026:

| Contract | Address | Deployed by |
|---|---|---|
| Recipient policy: pay only listed addresses | [`CDG4KCV4A7WEV4RKGJMYCCBCGX7WMQN3H5VOT5UV4IMYJBPYYQE2SKIS`](https://stellar.expert/explorer/testnet/contract/CDG4KCV4A7WEV4RKGJMYCCBCGX7WMQN3H5VOT5UV4IMYJBPYYQE2SKIS) | Us |
| Daily budget policy | [`CC3CEYQAP6NPNFIYSWL5MVZRCPJZGWX4XO7WDEJOUVGO2FZX5OONYPA5`](https://stellar.expert/explorer/testnet/contract/CC3CEYQAP6NPNFIYSWL5MVZRCPJZGWX4XO7WDEJOUVGO2FZX5OONYPA5) | Smart Account Kit team |
| Passkey verifier | [`CC7EKIHQP3TN4CARQDND6CEOY2UXLWWC2X5GHTD5NLAT7BG5GPZIOM3F`](https://stellar.expert/explorer/testnet/contract/CC7EKIHQP3TN4CARQDND6CEOY2UXLWWC2X5GHTD5NLAT7BG5GPZIOM3F) | Smart Account Kit team |
| Verifier for the gateway's key | [`CAAVTMCBXEIBPR64EAASKFXERVPYFZA2JYP5A3BG6PESWEFUJX5IHKN4`](https://stellar.expert/explorer/testnet/contract/CAAVTMCBXEIBPR64EAASKFXERVPYFZA2JYP5A3BG6PESWEFUJX5IHKN4) | Smart Account Kit team |
| The smart account in the table above. Each user gets a copy of the same program | [`CBVV…P5M7`](https://stellar.expert/explorer/testnet/contract/CBVVOE43DF2JSQNVFJ7DFRSQZ5DPQRFGXB7ZAYKPAAKDLOFT65JSP5M7) | Program: Smart Account Kit team. Copy: the user |
| DUSD in the table above. Each fresh clone makes its own | [`CBON…JI5U`](https://stellar.expert/explorer/testnet/contract/CBON4UDEY6LUG2BQNTWB4OJVHGTU77IESME3WQBLU7DVZB25353PJI5U) | `demo.py` |

## Credits

We wrote no smart contract.

- **OpenZeppelin** wrote the smart account and all the policies and verifiers above, in [stellar-contracts](https://github.com/OpenZeppelin/stellar-contracts). The account and the daily budget are from v0.8.0, the verifiers from an earlier commit, [`1e513890`](https://github.com/OpenZeppelin/stellar-contracts/commit/1e513890ecf79833c9d6e7ef38a9358001c0b111), and the recipient policy from commit [`bb10b0a`](https://github.com/OpenZeppelin/stellar-contracts/tree/bb10b0a51dd331e6cacb6adf7bf87b706e413a12/examples/multisig-smart-account/recipient-guard-policy).
- **The Smart Account Kit team** deployed all of these except the recipient policy on testnet, and wrote [the kit](https://github.com/stellar/smart-account-kit) that our page uses. Their records are [here](https://github.com/stellar/smart-account-kit/blob/main/docs/deployments-stellar-accounts-0.8-2026-10-25.md) and, for the verifiers, [here](https://github.com/stellar/smart-account-kit/blob/main/docs/deployments-protocol-27-2026-07-09.md).
- **We** deployed the recipient policy, unchanged. [DECISIONS.md](../DECISIONS.md#the-recipient-limit-fr-16) has the commands to build it again and compare.
- **Stellar's** token contract is built into the network.

## What a request costs

`AI cost + network fee`, each rounded up to 0.0000001. The AI cost is the token counts the provider reports, at the provider's list price in [config/prices.json](../config/prices.json), with no markup.

**On short answers the network fee is larger than the AI cost.** One demo answer has an AI cost of 0.0000227 test dollars. The network fee for it is about:

| | Allowance | Smart account |
|---|---|---|
| Usual payment | 0.00011 | 0.0009 |
| First payment of a new wallet or smart account | 0.00028 | up to 0.0118 |
| First payment after you change the budget | 0.00011 | 0.006 |

You are charged the most that Stellar could take for the payment, because the amount must be fixed before the payment is sent. What Stellar does not take is a credit that lowers your next charges. It is never paid out, so whoever leaves loses it. In the run above, the first payment from the smart account was charged a fee of 0.1 XLM and Stellar took 0.0896945, which left a credit of 0.0012160 test dollars. The first payment of a new wallet has no credit yet. With a smart account, a first payment also pays rent for storage on Stellar, and so does the next one after you removed access and allowed a new budget. That amount contains 10,000 stroops (0.001 XLM) for getting into a full ledger. In a quiet one, Stellar takes 100 of them. The network fee for one answer is never more than 0.1 XLM, which is 0.0118 test dollars. In the run above, the first payment was charged that much, less a credit of 0.0001745 from Layer 1. [DECISIONS.md](../DECISIONS.md#the-recipient-limit-fr-16) has more measurements.

## What is unfinished, mocked or manual

**Simulated or done by hand**
- **The demo model is fake.** It returns fixed text, calls no AI and has an invented price. The model list, its answers and the page call it simulated. Its payments are real testnet transactions.
- **DUSD is our own test dollar**, issued by `demo.py`. It is not Circle's USDC.
- **The customer in the demo is a script** with a throwaway wallet. For the smart account, it uses a software key in place of a passkey. The page uses a real passkey.
- **By hand,** we copy the prices of the models and of XLM into `config/prices.json`, and top up our accounts at the AI companies.

**Not tested**
- **A passkey on a real device**, such as a fingerprint reader or a phone. We checked the page with Chrome's simulated one.
- **Safari, Firefox and Edge**, and the **Varial** wallet extension.
- **Windows and macOS.** On Windows, only Layer 1 has run, as it was on 27 December. Nothing has run on macOS. Interruptions, a second start and the repair of `.venv` were tried on Linux only.
- **A smart account with a real AI model or with Circle's USDC.**
- **The OpenAI model.** Its adapter is tested only against sample replies written from OpenAI's documented format. Of the real models, only Claude Haiku 5.5 has answered: three questions, and each charge was checked against Anthropic's own token counts.

**Limits**
- **You trust us for two things that Stellar cannot check:** the token counts, and an honest page. A changed page could ask your passkey to approve something else.
- **We trust each wallet for one answer.** Someone who cancels before we collect gets that answer free, and can do it again with a new wallet, because wallets are free to make.
- **Unused credit is not paid back.** See [what a request costs](#what-a-request-costs).
- **The owner of a smart account can take the recipient limit off the rule after linking.** Neither the gateway nor the page notices. [DECISIONS.md](../DECISIONS.md#layer-2) has this and other limits of Layer 2, and [those of the page](../DECISIONS.md#layer-2-the-page).
- **A smart account can be managed only in the browser that made it**, and the page cannot move money back out of it.
- **The receiving account's key is on the same computer as the gateway**, in `data/receiver.json`. The gateway never opens it, but someone who takes over the computer could. In real use, it must be kept elsewhere.
- **It is for one computer, not for the open internet.** There are no rate limits. Only one gateway runs in a folder, and it sends one payment after another, about one every five seconds.
- **Testnet can be busy.** A step can then take over a minute. One that is "not confirmed" may still go through, so wait three minutes and look at the numbers first.
- **Testnet is reset two to four times a year** ([Stellar's page](https://developers.stellar.org/docs/networks) on 28 December: none left in 2026, no dates yet for 2027). After a reset the links here stop working, and the shared contracts are gone until their owners deploy them again.
- **Open faults and corrections that no tester has repeated yet:** [STATUS.md](../STATUS.md#open-faults) lists them. Some are known limits of the page: a sentence can be out of date after a change in another tab or browser, and each new budget starts its own 24 hours.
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
| `tests/` | Automated tests. `browser/` drives the page in Chrome |
