# Pay-as-you-go AI gateway on Stellar

One address for several AI models, each answer paid from your own Stellar account. **Stellar testnet only:** nothing in it has real value.

**Who it is for**
- Builders of apps or agents that call AI models, who want to give the app a spending limit that the network enforces, not one that a company's dashboard promises.
- Developers who want one address for several models, paid from their own wallet, with no account, card or prepaid balance at each company.

**What happens**
1. Sign in with a wallet.
2. Set a limit once: an allowance, or a daily budget in your own smart account under your passkey.
3. Every answer is charged for the tokens it used, after it arrives, without another signature.
4. Stellar refuses a payment above the limit, or from the smart account to another address.
5. Cancel on Stellar, [without us](docs/DETAILS.md#cancel-without-the-gateway).

**What is new here for Stellar**
- **Metered billing after the answer** ([payment](https://stellar.expert/explorer/testnet/tx/3e89a184b04e661d2768bb6adf5dbe6e188d6bdee066aa70deb1599a56647d5a), [`gateway/chat.py`](gateway/chat.py)), with no deposit, only a small [fee credit](#what-is-unfinished-mocked-or-untested). [x402 on Stellar](https://developers.stellar.org/docs/build/agentic-payments/x402) signs a fixed amount before the answer. [MPP](https://developers.stellar.org/docs/build/agentic-payments/mpp/charge-guide) sends one transfer per request, or needs a deposit for a [session](https://developers.stellar.org/docs/build/agentic-payments/mpp/channel-guide). Both are open protocols, which ours is not: [comparison and sources](docs/DETAILS.md#other-ways-to-pay).
- **The gateway as a limited signer on OpenZeppelin's smart account,** with a spending-limit and a recipient policy ([`smart_account.py`](gateway/payments/smart_account.py)). Stellar refused a payment [above the budget](https://stellar.expert/explorer/testnet/tx/5f795214fd423206bebf0ace13a9372157744016320276b5e1a110519c58cee5) and one [to another address](https://stellar.expert/explorer/testnet/tx/78bf961be1e9ddb5307050a221667c5f8ee7b5793aa95deba917a30561af01f5).
- **The prices of XLM and EURC read from price feeds on Stellar at the charge** ([`gateway/rates.py`](gateway/rates.py), [payment in XLM](https://stellar.expert/explorer/testnet/tx/4cd101280c14f5d3af3c554d82e58d5c450a4740d4118b59a1e4e69e072c57d9)): Reflector's, and for XLM also RedStone's.
- **OpenAI's API for text questions,** so existing code changes only the address and the key ([`examples/chat.py`](examples/chat.py)).

## How to run

| | Layers 1 and 3: allowance | Layer 2: smart account | One payment, five answers |
|---|---|---|---|
| macOS, Linux | `python3 demo.py` | `python3 demo.py --smart-account` | `python3 demo.py --shared-payment` |
| Windows | `py demo.py` | `py demo.py --smart-account` | `py demo.py --shared-payment` |

**You need** Python 3.11 or later, Node.js 22.12 or later, Git and internet access. Debian and Ubuntu also need `python3-venv`. No wallet, AI key or account is needed.

```
git clone https://github.com/yazanmuhsen/stellar-ai-gateway.git
cd stellar-ai-gateway
python3 demo.py
```

The first run takes one to three minutes. A simulated customer signs in, sets a limit, asks two questions, pays for a third in XLM, cancels and is refused. The page stays at <http://localhost:8000> until Ctrl+C. Stop one demo before you start another.

![The page with two paid answers](docs/page.png)

*Testnet, 29 December 2026, 01:08 UTC. Simulated: the model's answer and DUSD, our test dollar. Real: the payments in [XLM](https://stellar.expert/explorer/testnet/tx/ed28ef978c890848d51d7efe5decc6017a8f6be289df1b77571382e57eb2b609) and [DUSD](https://stellar.expert/explorer/testnet/tx/7e1080745d2c91120c0ef16c9d949e8926701ed781d5b89c27ea9fe9e039bf59).*

`python3 demo.py --test` runs the 442 automated tests.

`demo.py` writes `.env` with new testnet keys. You can change:

| Variable | Example | Meaning |
|---|---|---|
| `PAYMENT_METHOD` | `allowance` | Or `smart_account` |
| `OPENAI_API_KEY` | `your-openai-key` | Optional, adds `gpt-6-luna` |
| `ANTHROPIC_API_KEY` | `your-anthropic-key` | Optional, adds `claude-haiku-5-5` |

[All settings](docs/DETAILS.md#settings).

**Limits of the API.** Text only: streaming, tools, images and options such as `temperature` are refused. At most 1,024 output tokens an answer, and 16 KB a request. One request of a wallet is answered at a time, and up to three wait.

## What each layer does

**Layer 1.** Your wallet approves a total until a date on the token contract, and the gateway pulls each cost with `transfer_from`.

**Layer 2.** The gateway's key may only `transfer` one token from your smart account to our receiving address, within a daily budget, until a date.

**Layer 3.** With the allowance you can pay in EURC or XLM: choose it under **Pay in**, or send `X-Payment-Asset`. The price comes from Reflector's feed ([`CCYOZJCO…`](https://stellar.expert/explorer/testnet/contract/CCYOZJCOPG34LLQQ7N24YXBM7LL62R7ONMZ3G6WZAAYPB5OYKOMJRN63)), and every XLM price used, also for EURC's fee, must be within 2% of RedStone's ([`CBIHT4HV…`](https://stellar.expert/explorer/testnet/contract/CBIHT4HVRIT5OMVLSXZ44J2ZAXYBDDGOSCN3LTN2DOC6SWHDS5IP6BK3)), which may be up to 25 hours old. Your limit must cover 5% more than the highest cost.

**A stranger cannot try EURC:** testnet has almost no EURC to buy. We paid answers in EURC on 28 December, [through the API](https://stellar.expert/explorer/testnet/tx/8971bcb123810a5b691e53770bdcc30edf4fcec5eb6575f2f7ed65e5433737ad) and [from the page](https://stellar.expert/explorer/testnet/tx/f47bb9d3b2f67ce8287efd5460445618681dfefaf209aa93baef5d9d1a06a0b7).

In all three, the gateway checks your limit before it calls a model.

| On testnet, 28 December 2026 | Layer 1 | Layer 2 |
|---|---|---|
| Payment | [3e89a184…](https://stellar.expert/explorer/testnet/tx/3e89a184b04e661d2768bb6adf5dbe6e188d6bdee066aa70deb1599a56647d5a) | [e87fbf22…](https://stellar.expert/explorer/testnet/tx/e87fbf2217f2ad0cefcb777296970e33c8bffd6535e5e5c4770f78e2830bca4d) |
| Above the limit, **refused by Stellar** | [670ad8dd…](https://stellar.expert/explorer/testnet/tx/670ad8dd48fdf57cbc38f91b00631d9135fc702755a5883c35e75efd7ad0d5a9) | [5f795214…](https://stellar.expert/explorer/testnet/tx/5f795214fd423206bebf0ace13a9372157744016320276b5e1a110519c58cee5) |
| To another address, **refused by Stellar** | no such limit | [78bf961b…](https://stellar.expert/explorer/testnet/tx/78bf961be1e9ddb5307050a221667c5f8ee7b5793aa95deba917a30561af01f5) |
| Access removed | [1f6db51e…](https://stellar.expert/explorer/testnet/tx/1f6db51e66c71b1b9daca8ea9c55b6950279e197d4fa90e8b9a77bd12e2a2433) | [36d8df29…](https://stellar.expert/explorer/testnet/tx/36d8df2936ea34bc347ec0b53897d356814a03fcf1579244c8509f2372508590) |

| Contract on testnet, 28 December 2026 | Address |
|---|---|
| Recipient policy | [`CDG4KCV4A7WEV4RKGJMYCCBCGX7WMQN3H5VOT5UV4IMYJBPYYQE2SKIS`](https://stellar.expert/explorer/testnet/contract/CDG4KCV4A7WEV4RKGJMYCCBCGX7WMQN3H5VOT5UV4IMYJBPYYQE2SKIS) |
| Daily budget policy | [`CC3CEYQAP6NPNFIYSWL5MVZRCPJZGWX4XO7WDEJOUVGO2FZX5OONYPA5`](https://stellar.expert/explorer/testnet/contract/CC3CEYQAP6NPNFIYSWL5MVZRCPJZGWX4XO7WDEJOUVGO2FZX5OONYPA5) |
| Passkey verifier | [`CC7EKIHQP3TN4CARQDND6CEOY2UXLWWC2X5GHTD5NLAT7BG5GPZIOM3F`](https://stellar.expert/explorer/testnet/contract/CC7EKIHQP3TN4CARQDND6CEOY2UXLWWC2X5GHTD5NLAT7BG5GPZIOM3F) |
| Gateway key verifier | [`CAAVTMCBXEIBPR64EAASKFXERVPYFZA2JYP5A3BG6PESWEFUJX5IHKN4`](https://stellar.expert/explorer/testnet/contract/CAAVTMCBXEIBPR64EAASKFXERVPYFZA2JYP5A3BG6PESWEFUJX5IHKN4) |

**We wrote no smart contract.** OpenZeppelin wrote [these programs](https://github.com/OpenZeppelin/stellar-contracts) and the smart account. The [Smart Account Kit](https://github.com/stellar/smart-account-kit) team deployed all but the recipient policy, which we deployed unchanged. [Versions and sources](docs/DETAILS.md#credits).

## What is unfinished, mocked or untested

**Costs and trust**

**The network fee is a large part of every bill.** Five short answers, 0.0001127 DUSD of AI together, on testnet on 29 December 2026:

| | Network fee, five payments | one payment | User paid, five payments | one payment |
|---|---|---|---|---|
| Layer 1 | 46,665 stroops ([first](https://stellar.expert/explorer/testnet/tx/6d312f4ad03d07a94bcdca4c8a1c779d9733fa9e00c638bac08816e766873599)) | 9,333 ([b3c33517…](https://stellar.expert/explorer/testnet/tx/b3c33517ff0b68c67d1a367586068849161d2d6fda01a5247362f2aaf65d8b1a)) | 0.0008387 DUSD | 0.0003975 |
| Layer 2, new account | 1,191,543 ([first](https://stellar.expert/explorer/testnet/tx/d0ab786a160f226b724b6b4400431ed6cafe46f71f55359ceabd0d132f854af7)) | 896,945 ([a135c7f8…](https://stellar.expert/explorer/testnet/tx/a135c7f84c32cdb22d760e37f5219ff4913f36c26e0fbb838ee259ab228f925c)) | 0.0144548 | 0.0119127 |
| Layer 2, account used before | 369,091 ([first](https://stellar.expert/explorer/testnet/tx/16b97d7f79e86f3fa23bc552302c4737f82fdb5290a33b04f158193a23bbd8f1)) | 73,591 ([f19c6544…](https://stellar.expert/explorer/testnet/tx/f19c6544d37726bffbd89a32b8da39cac437faebed1660affab839506d049912)) | 0.0044686 | 0.0001127 |

A new smart account's first payment costs about 0.09 XLM (896,945 stroops) whatever it carries. So one payment for five saves 25% of the network fee there, and four fifths on an account used before. In the last cell an earlier fee credit covered the fee. The default is one payment per answer (`ANSWERS_PER_PAYMENT=1`); with N, a wallet can take up to N answers in each asset without paying, so N is the operator's risk: keep it small. [Arithmetic](docs/DETAILS.md#what-a-request-costs).

- **We charge the highest possible fee, up to 0.1 XLM, and credit the difference to your next charge.** If you leave, you lose that credit: 0.0012 test dollars after a first Layer 2 payment. So "no deposit" is not wholly exact.
- **You trust us** for the token counts and an honest page. In Layer 1, whoever steals the gateway's key could send what is left of each allowance anywhere.
- **The contracts are [unaudited](https://github.com/stellar/smart-account-kit/blob/main/SECURITY.md)** in these versions.
- **Reselling model access** is forbidden without approval by [Anthropic](https://www.anthropic.com/legal/commercial-terms?facet2=pdf), and [OpenAI](https://openai.com/policies/business-terms) forbids reselling access to an account. A real service would need an agreement with each AI company, or serve models that it hosts itself. This project has neither.
- **With N answers per payment, a wallet can take up to N answers in each asset it has a permission for without paying:** N − 1 that wait, and the N-th if the payment then fails. An independent tester took 8 with N at 5 in two assets. That is why the default is 1. The timer pays one wallet after another, about 5 seconds each, and does not try a failed payment again: that one is collected before the wallet's next request and at the next start. A refusal names the debt in the asked asset only. [More](docs/DETAILS.md#one-payment-for-several-answers).
- **With the default, one answer per wallet can stay unpaid,** and wallets are free to make. When a user cancels between our check and the charge, the failed pull can still enter the ledger, and our account pays its network fee. The debt is collected first when the wallet returns.

**Mocked or manual**
- The demo model returns fixed text. Its payments are real testnet transactions.
- DUSD is our own test dollar. We copy by hand the model prices and the fixed XLM price: 0.118 dollars on 26 December. The feed said about 0.111 on 29 December, so the fee part of a dollar payment is converted about 6% too high until `config/prices.json` is updated.
- The scripted Layer 2 customer uses a software key in place of a passkey.

**Not tested or not built**
- No real passkey or Varial wallet was tried: the page's checks used Chrome's virtual authenticator.
- The OpenAI adapter has never run against the real service. Claude Haiku 5.5 answered three questions, in Layer 1.
- Layer 3 works with the allowance only, and EURC has one price source.
- One payment for several answers: an independent test at `9601b72` passed 38 of 42 rows. Two of its four faults are the limits above. One was repaired after it (the default demonstration, `167f005`). The fourth is accepted: before a request that your limit or balance does not cover together with what waits, the gateway pays what waits, and in dollars it refuses the request right after that payment without mentioning it ([why it stays](docs/project/DECISIONS.md#after-the-independent-test-of-the-shared-payment)). A second test at `178e718` passed 28 of 29 rows, with that repair and the page with answers that wait. Its one fault, a demo run that collected an owed answer without saying so, was repaired after it (`0915d53`) and not tested again. No tester ran a shared payment in EURC, with a real model or a real passkey, or on Windows or macOS.
- Layer 3: an independent test found one fault. A second passed its repair, without a payment in EURC. No public price site was compared with the feed (FR-19c).
- **Windows and macOS:** only the automated tests run there, on GitHub [for every push](.github/workflows/tests.yml), with Python 3.11 and 3.13. At `78c9589`, 398 passed; on Windows 390, where 8 are skipped. No demo, page or testnet on macOS; on Windows only Layer 1, on 27 December.

## Map

- **For developers:** [docs/DETAILS.md](docs/DETAILS.md) with [every limit](docs/DETAILS.md#what-is-unfinished-mocked-or-manual), [AGENTS.md](AGENTS.md), [requirements/ARCHITECTURE.md](requirements/ARCHITECTURE.md).
- **The record of the project:** [status and open faults](docs/project/STATUS.md#open-faults), [decisions](docs/project/DECISIONS.md), [the rest](docs/project/), [requirements/TEST_CASES.md](requirements/TEST_CASES.md).

[MIT licence](LICENSE)
