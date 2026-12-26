# Pay-as-you-go AI gateway on Stellar

One address for several AI models, paid from your own Stellar wallet. There is no deposit and no card. You allow the gateway to take up to an amount you choose, and after each answer it takes what that answer cost plus the Stellar network fee. Stellar enforces the limit, and you can cancel it without asking the gateway.

It runs on **Stellar testnet only**. Nothing in it has real value.

## Who it is for

Independent developers who want models from more than one AI company without an account, a card and a prepaid balance at each one.

## How it works

1. **Sign in.** You sign one message with your wallet and get a gateway token. There is no password, and the gateway never sees your key.
2. **Allow.** Your wallet calls `approve` on the token contract: this gateway may take up to 0.10, for seven days.
3. **Ask.** Your app calls `POST /v1/chat/completions` with any OpenAI library. Before a model is called, the gateway reads your balance and remaining cap from Stellar and refuses if they could not cover the highest possible cost.
4. **Pay.** You get the answer, and then the gateway calls `transfer_from` for the exact amount. Each answer has its own transaction.
5. **Cancel.** Your wallet calls `approve` with 0. This goes straight to Stellar.

If a payment fails after an answer was given, that wallet gets no more answers until the amount is paid. One answer is never charged twice, including after a crash: the transaction's hash is saved before it is sent, and a new payment is made only when the old one can no longer happen.

```mermaid
flowchart LR
  App["Your app"] -->|"question and token"| GW["Gateway (Python)"]
  GW -->|"answer"| App
  GW --> AI["OpenAI, Anthropic or the demo model"]
  GW -->|"read cap, then transfer_from"| ST["Stellar testnet"]
  Wallet["Your wallet"] -->|"approve or cancel"| ST
```

## How to run

**You need** Python 3.11 or later, Node.js 22.12 or later, Git and an internet connection. You do not need a wallet, an AI key or an account.

```
git clone https://github.com/yazanmuhsen/stellar-ai-gateway.git
cd stellar-ai-gateway
python3 demo.py
```

On Windows, use `py demo.py`. The first run takes a few minutes at most. It installs packages into `.venv`, builds the page, creates and funds testnet accounts, starts the gateway, and runs a simulated customer who signs in, allows 0.10, asks two questions, cancels, and is refused. It prints a link for every transaction and keeps serving the page at <http://localhost:8000>. Press Ctrl+C to stop.

On the page, choose **Use a throwaway test wallet** to try it without a wallet extension.

| Command | What it does |
|---|---|
| `python3 demo.py --serve` | Starts the gateway and page without the simulated customer |
| `python3 demo.py --keep-grant` | Runs the customer but leaves the permission open, and prints its token |
| `python3 demo.py --cancel` | Cancels the simulated customer's permission. Works with the gateway off |
| `python3 demo.py --prove-cap` | Sends a payment one unit above the cap, to show Stellar refusing it. Run `--keep-grant` first |
| `python3 demo.py --prove-cancelled` | After a cancel, tries an ordinary payment, to show Stellar refusing it |
| `python3 demo.py --test` | Runs the automated tests. Works offline once installed |

### Settings

`demo.py` creates `.env` from `.env.example` and fills in new testnet keys. You can change:

| Name | Example | Meaning |
|---|---|---|
| `OPENAI_API_KEY` | `your-openai-key` | Optional. Adds `gpt-6-luna` |
| `ANTHROPIC_API_KEY` | `your-anthropic-key` | Optional. Adds `claude-haiku-5-5` |
| `DEMO_MODE` | `true` | `true` pays in DUSD, our test dollar. `false` pays in Circle's testnet USDC |
| `DEMO_DELAY_SECONDS` | `0` | Testing only. The demo model waits this long, 0 to 45 seconds |
| `PORT` | `8000` | Port on this computer |

`.env` also holds the gateway's own testnet key. It is never committed.

### Switch to real models and Circle's USDC

By default, `DEMO_MODE=true` and no AI key is set. In that state the answers come from a **simulated model** that calls no AI, and payments use **DUSD, our own test token**. The two switches are independent. After changing `.env`, stop the gateway with Ctrl+C and start it again.

- **Real models:** put your own key after `OPENAI_API_KEY=` or `ANTHROPIC_API_KEY=` in `.env`. One is enough. Each key adds that company's model to the list, and the company bills you for its use. The demo model stays in the list, labelled as simulated.
- **Circle's testnet USDC:** set `DEMO_MODE=false` and run `python3 demo.py --serve`. The simulated customer and the throwaway wallet are not available in this mode. You need a testnet wallet that has a trustline for USDC and funds from [Circle's faucet](https://faucet.circle.com), which is a web page. [WALLET_TEST.md](WALLET_TEST.md) has the steps.

### Use it from your code

Copy your gateway token from the page, then:

```
GATEWAY_TOKEN=your-gateway-token .venv/bin/python examples/chat.py
```

In PowerShell on Windows: `$env:GATEWAY_TOKEN="your-gateway-token"; .venv\Scripts\python examples\chat.py`

[examples/chat.py](examples/chat.py) is ordinary code for OpenAI's Python library. Only the address and the key differ. Streaming, images and tools are not supported, and unknown fields such as `temperature` are refused rather than ignored.

### Cancel without any of our code

With the [Stellar CLI](https://developers.stellar.org/docs/tools/cli) and your wallet added to it as `mywallet`. The contract and gateway addresses are shown at <http://localhost:8000/config>.

```
stellar contract invoke --id TOKEN_CONTRACT --source-account mywallet --network testnet -- \
  approve --from YOUR_ADDRESS --spender GATEWAY_ADDRESS --amount 0 --live_until_ledger 0
```

## What a request costs

`AI cost + network fee`, each rounded up to 0.0000001. The AI cost is the token counts the provider reports, at the provider's list price in [config/prices.json](config/prices.json), with no markup.

The network fee is estimated before the payment, because the amount has to be fixed first. If the real fee is lower, the difference comes off your next charge. You never pay more than 0.1 XLM of fee for one answer. On short answers the fee can be larger than the AI cost, and the page shows both.

## What is unfinished, mocked or manual

- **The demo model is fake.** It returns fixed text, calls no AI and has an invented price. It is labelled as simulated in the model list, in its answers and on the page. The payments for it are real testnet transactions.
- **DUSD is our own test dollar**, issued by `demo.py`. It is not Circle's USDC.
- **The OpenAI model has never been run.** Its adapter is tested only against sample replies written from OpenAI's documented format. Claude Haiku 5.5 has answered three real questions, and each charge was checked against Anthropic's own token counts.
- **Not yet tried:** the Varial wallet extension. Paying in Circle's testnet USDC has been checked with a test script and Claude Haiku 5.5, not through the page.
- **Fixed prices.** Model prices are copied by hand, with the date. The XLM price used to convert the network fee is a fixed number in the same file.
- **A leaked gateway key could take what each user has left under their cap** and send it anywhere, because a plain allowance limits the amount but not the destination. Payments normally go to a separate receiving account whose key the gateway does not have.
- **You trust the gateway for token counts.** Stellar cannot check them.
- **One payment at a time.** The gateway sends one transaction after another, roughly one every five seconds, which suits a demo and not a busy service.
- **Reselling model access** may need permission from the AI companies. That would have to be settled before any commercial use.
- **Not built:** a smart account with a daily budget, and payment in EURC or XLM.

## Code

| Path | What is in it |
|---|---|
| `gateway/` | The server. `chat.py` runs a request, `billing.py` does prices and charge states, `payments/base.py` is the payment interface and `payments/allowance.py` its implementation |
| `web/` | The page, in plain JavaScript. Granting and cancelling are in `src/permission/` |
| `customer/` | The simulated customer. The gateway never imports it |
| `tools/` | Testnet setup, and the checks that Stellar enforces the limits |
| `tests/` | Automated tests, with an in-memory payment and fake providers |

[STATUS.md](STATUS.md) has test results and testnet transactions. [VERIFICATION.md](VERIFICATION.md) has the checks repeated on a second computer. [DECISIONS.md](DECISIONS.md) has the reasons behind the choices. The design is in [requirements/ARCHITECTURE.md](requirements/ARCHITECTURE.md).

The token contract is Stellar's built-in one. We wrote no smart contract. Licensed under [MIT](LICENSE).
