# Submission

A first draft, written on 28 December 2026 at 23:25 UTC, for `main` as it was at 23:10 UTC: Layers 1 and 2. Nothing has been submitted. The two founders fill in the form on DoraHacks themselves. Nobody else touches it.

A line that says `TODO(Layer 3)` marks a place that changes if Layer 3 is merged.

## Project name

Pay-as-you-go AI gateway on Stellar

This is the title of [README.md](README.md) and of the three requirements documents. None of our documents uses another name. We have not seen what DoraHacks shows, so [step 9](#what-the-founders-do-by-hand) compares the two.

## One-line summary

One address for several AI models, with each answer paid from the user's own Stellar account after it arrives, within a limit that Stellar enforces.

TODO(Layer 3)
If Layer 3 is merged, the summary can name the assets: USDC, EURC or XLM.

## Description

An AI bill is paid per answer on Stellar, from the user's own wallet, for the tokens it used. The user sets a limit once. After that, no answer needs another signature, and Stellar itself refuses any payment above the limit. There is no deposit to open or top up. The nearest thing to one is a small fee credit.

The gateway is one address for models of several AI companies. It is for independent developers who want no account, card and prepaid balance at each. In Layer 1, the wallet approves a total on the token contract, and the gateway pulls the cost of each answer. In Layer 2, the money is in a smart account that the user controls with a passkey. The gateway's key may do one thing there: transfer one token, up to a daily budget, only to the receiving address, until a date. The user cancels directly on Stellar.

It runs on Stellar testnet only. One command runs each layer with a demo model and a test dollar. We wrote no smart contract: the smart account, its policies and its verifiers are OpenZeppelin's, and they are unaudited. The network fee can exceed the AI cost of a short answer. No passkey on a real device and no real Varial wallet has been tried.

TODO(Layer 3)
The description says nothing about payment in EURC or XLM, or about price feeds. If Layer 3 is merged, one sentence on it belongs in the second paragraph, and its limits in the third.

## Repository

<https://github.com/yazanmuhsen/stellar-ai-gateway>, branch `main`, MIT licence.

## Contracts and key transactions

All on Stellar testnet, on 28 December 2026. They are the ones in [README.md](README.md#what-each-layer-does).

| Contract | Address |
|---|---|
| Recipient policy | [`CDG4KCV4A7WEV4RKGJMYCCBCGX7WMQN3H5VOT5UV4IMYJBPYYQE2SKIS`](https://stellar.expert/explorer/testnet/contract/CDG4KCV4A7WEV4RKGJMYCCBCGX7WMQN3H5VOT5UV4IMYJBPYYQE2SKIS) |
| Daily budget policy | [`CC3CEYQAP6NPNFIYSWL5MVZRCPJZGWX4XO7WDEJOUVGO2FZX5OONYPA5`](https://stellar.expert/explorer/testnet/contract/CC3CEYQAP6NPNFIYSWL5MVZRCPJZGWX4XO7WDEJOUVGO2FZX5OONYPA5) |
| Passkey verifier | [`CC7EKIHQP3TN4CARQDND6CEOY2UXLWWC2X5GHTD5NLAT7BG5GPZIOM3F`](https://stellar.expert/explorer/testnet/contract/CC7EKIHQP3TN4CARQDND6CEOY2UXLWWC2X5GHTD5NLAT7BG5GPZIOM3F) |
| Gateway key verifier | [`CAAVTMCBXEIBPR64EAASKFXERVPYFZA2JYP5A3BG6PESWEFUJX5IHKN4`](https://stellar.expert/explorer/testnet/contract/CAAVTMCBXEIBPR64EAASKFXERVPYFZA2JYP5A3BG6PESWEFUJX5IHKN4) |

OpenZeppelin wrote these four programs. The Smart Account Kit team deployed all but the recipient policy, which we deployed unchanged.

| What | Transaction | On Stellar, 28 December, UTC |
|---|---|---|
| Layer 1: payment for one answer, 0.0003075 test dollars | [3e89a184…](https://stellar.expert/explorer/testnet/tx/3e89a184b04e661d2768bb6adf5dbe6e188d6bdee066aa70deb1599a56647d5a) | Succeeded, 18:43:11 |
| Layer 1: payment above the limit | [670ad8dd…](https://stellar.expert/explorer/testnet/tx/670ad8dd48fdf57cbc38f91b00631d9135fc702755a5883c35e75efd7ad0d5a9) | Failed as intended, error 9, 18:44:21 |
| Layer 2: payment for one answer, 0.0116482 | [e87fbf22…](https://stellar.expert/explorer/testnet/tx/e87fbf2217f2ad0cefcb777296970e33c8bffd6535e5e5c4770f78e2830bca4d) | Succeeded, 18:45:06 |
| Layer 2: payment above the daily budget | [5f795214…](https://stellar.expert/explorer/testnet/tx/5f795214fd423206bebf0ace13a9372157744016320276b5e1a110519c58cee5) | Failed as intended, error 3221, 18:45:21 |
| Layer 2: payment to another address | [78bf961b…](https://stellar.expert/explorer/testnet/tx/78bf961be1e9ddb5307050a221667c5f8ee7b5793aa95deba917a30561af01f5) | Failed as intended, error 3245, 18:45:31 |
| Layer 2: access removed | [36d8df29…](https://stellar.expert/explorer/testnet/tx/36d8df2936ea34bc347ec0b53897d356814a03fcf1579244c8509f2372508590) | Succeeded, 18:45:36 |
| Layer 2: the payment in the README's picture, 0.0116656 | [081be1d5…](https://stellar.expert/explorer/testnet/tx/081be1d570e2af17a43c0f3ac454ef3994d131ca096c107d50b1f12820caa6c0) | Succeeded, 22:37:11 |

**How these were checked.** On 28 December at 23:21 UTC, each of the seven transactions was read from Stellar's RPC server with `getTransaction`, and each of the four contracts with `getLedgerEntries`. The last column is what the server answered, and all four contracts exist. The server keeps transactions for about seven days. The links themselves were not opened: the computer that wrote this file cannot reach stellar.expert.

TODO(Layer 3)
If Layer 3 is merged, add the addresses of the price feeds and of the EURC and XLM token contracts, and one payment in each asset, after each was looked up.

## What the founders do by hand

Do them in this order. Steps 1 to 8 can start as soon as the lead names the last commit.

1. **Update your computer.** In the project's folder: `git checkout main`, then `git pull`. `git log -1` must show the commit that the lead names as the last one.
2. **Run it from a fresh clone on Windows.** The three lines under "How to run" in the README, with `py demo.py`, then `py demo.py --smart-account`, then `py demo.py --test`. Layer 2 has never run on Windows. Write down what failed, word for word.
3. **Test a passkey on a real device:** [L2_PASSKEY_TEST.md](L2_PASSKEY_TEST.md), about 15 minutes. Nobody has done it. So far only a software key and Chrome's simulated device were used.
4. **Test the Varial wallet** with Circle's testnet USDC: [WALLET_TEST.md](WALLET_TEST.md), about 15 minutes. Nobody has done it either.
5. **Open every explorer link in a browser:** the four contracts and seven transactions above, which are the ones in the README. Each must open and show the result in the table. Our computer could look them up only on Stellar's own server.
6. **Open the two links to the AI companies' terms** in the README, under "Costs and trust". The page of OpenAI could not be opened from our computer. Check that each page still says what our sentence says.
7. **Open the repository in a private browser window:** <https://github.com/yazanmuhsen/stellar-ai-gateway>. It must open without signing in, and show the README with its picture and the MIT licence.
8. **Decide on a video.** The rules say that a demo video is optional. If you make one, show one of the two commands and the page, and keep `.env`, the folder `data/` and any token that starts with `sgw_` off the screen.
9. **Fill in the DoraHacks form.** Paste the name, the summary, the description and the repository address from this file. Compare the project name that DoraHacks shows with the README's title. If they differ, tell the lead which one stays before you submit.
10. **Submit before 29 December, 20:00 UTC,** which is 23:00 in Amman. The countdown on DoraHacks is the official clock, and late submissions are not taken. Our own test plan (SUB-8) sets 20:00 Amman time, three hours earlier, as the target.
11. **Open the submission and click every link in it.** Then tell the lead, who records it as SUB-8.
12. **Push nothing after the deadline.** The repository is judged as it stands then.

If steps 3 or 4 were not done, the README's sentence stays as it is: no real passkey and no real Varial wallet was tried.

TODO(Layer 3)
If Layer 3 is merged: step 1 gets the new last commit, step 2 gets the command for a payment in EURC or XLM, and step 5 gets the new links.
