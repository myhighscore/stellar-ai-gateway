# Working on this project

For anyone who changes the code, with or without a coding agent. [README.md](README.md) says what the project does.

## Set up, run and test

You need Python 3.11 or later, Node.js 22.12 or later and an internet connection. On Windows, write `py` in place of `python3`.

| Command | What it does |
|---|---|
| `python3 demo.py` | The first run installs everything, creates testnet accounts and writes `.env`. Every run starts the gateway and a simulated customer who pays from an allowance |
| `python3 demo.py --smart-account` | The same, paid from a smart account |
| `python3 demo.py --serve` | The gateway and the page at <http://localhost:8000>, without the customer. Add `--smart-account` for the page with a passkey |
| `python3 demo.py --test` | The automated tests, in about 20 seconds. They need no network after the first run |

`tests/browser` checks the page in Google Chrome against testnet. The first lines of `page.mjs` say how to run it.

## Where things are

- `demo.py` sets up, starts and stops everything.
- `gateway/chat.py` runs one question from start to finish. `gateway/billing.py` has prices and charges.
- `gateway/payments/` has one class for each layer. Both follow the interface in `base.py` and send a payment again while testnet is busy. `gateway/sending.py` does the same for every transaction that does not pay for an answer.
- `web/src/` is the page. `web/src/permission/` has one file for each layer.
- `customer/` has the simulated customers. `tools/` creates the testnet accounts and checks that Stellar enforces the limits.
- `docs/DETAILS.md` has what README.md leaves out: more commands, proofs, costs and every known limit.
- `requirements/` says what to build and how to test it. `DECISIONS.md` has the choices we made and why. Add yours.

## Rules

1. Stellar testnet only. The gateway refuses to start on another network.
2. Money is an `int` in units of 0.0000001, or a `Decimal`. Never a float.
3. Secrets stay in `.env` and `data/`, which Git ignores. Never print, log or commit one.
4. The gateway never opens `data/receiver.json`, and never imports `customer/`.
5. Only `gateway/main.py` names a payment class. `tests/test_structure.py` checks rule 1, this rule and the file in rule 4.
6. Use `demo-model` in tests. The other models cost real money.
7. Every command must work on Windows, macOS and Linux.
8. Format Python with ruff, which the project does not install: `ruff format --line-length 100 demo.py customer examples gateway tests tools`
