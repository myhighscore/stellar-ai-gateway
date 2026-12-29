# Manual test: Varial with Circle's testnet USDC

Nobody has done this test yet. It takes about 15 minutes. Everything is on Stellar testnet and has no real value.

The exact names of Varial's own menus may differ from what is written here. The names on our page are exact.

**Before you start:** never paste a secret key or recovery phrase into the page, the terminal or a chat. Use a new wallet made only for testing.

## Prepare

1. Install the Varial extension from <https://varialwallet.com>. Create a new wallet and keep its recovery phrase offline.
   **You should see** an account whose address starts with `G`.
2. In Varial, open the settings, then Network, and choose **Test Net**.
   **You should see** Varial say that this account does not exist on Test Net, with an offer to fund it with Friendbot.
3. Press the Friendbot button.
   **You should see** a balance of 10,000 XLM.
4. In Varial, add an asset by its issuer. The code is `USDC` and the issuer is
   `GBBD47IF6LWK7P7MDEVSCWR7DPUWV3NY3DTQEVFL4NAT4AQH3ZLLFLA5`. Confirm the transaction.
   **You should see** USDC in the asset list with a balance of 0. Compare the whole issuer address, because anyone can create another asset called USDC.
5. Open <https://faucet.circle.com>, choose **USDC** and **Stellar Testnet**, paste your `G...` address and send.
   **You should see** 20 USDC in Varial within about a minute. The faucet allows one request every two hours for each address.

## Start the gateway with Circle's USDC

6. In `.env`, change `DEMO_MODE=true` to `DEMO_MODE=false`. Leave everything else.
7. If a gateway is already running, stop it with Ctrl+C. Then run `python3 demo.py --serve`, or `py demo.py --serve` on Windows.
   **You should see** `The page is at http://localhost:8000`.
8. Open <http://localhost:8000> in the browser that has Varial.
   **You should see** only **Connect Varial**. The throwaway wallet button is gone, because it works only in demo mode.

## Test

If testnet is busy, a step takes longer, up to about a minute. If the page then says that a step `is not confirmed`, wait three minutes and look at the numbers at the top of the page before you try again.

9. Press **Connect Varial**. Allow the site, then sign the message.
   **You should see** a readable message that names your address and testnet, with no transaction and no fee. The page then shows `Signed in.`, your address, a balance of `20.00 USDC` and a cap of `0.00 USDC`.
10. Under **Ask**, press **Send** before allowing anything.
    **You should see** a refusal that starts with `Your remaining cap is 0.0000000`. Nothing is charged.
11. Under **Permission**, keep `0.10` and `7` days, and press **Allow**. Confirm in Varial within three minutes.
    **You should see** Varial show a contract call named `approve`, then `Allowed up to 0.10.` with a link. The cap becomes `0.10 USDC`. **Save this link.**
12. Choose a model, type a short question and press **Send**.
    **You should see** first `Waiting for the answer.`, then an answer and a new row under **Usage** that says `paying…`, then `paid` within about 15 seconds. Varial does not ask you to sign, because you already gave permission. **Save the payment link.**
13. Open the payment link.
    **You should see** a successful `transfer_from`. The amount equals **Total** in the row, the asset is USDC with the issuer from step 4, and it goes from your address to `receiver_address` at <http://localhost:8000/config>.
14. Compare the numbers.
    **You should see** that the balance and the cap both went down by exactly **Total**.
15. Press **Cancel permission** and confirm in Varial.
    **You should see** `Cancelled. The gateway can take nothing more from this wallet.` with a link, and a cap of `0.00 USDC`. **Save this link.**
16. Ask one more question.
    **You should see** the same refusal as in step 10, and no payment.

## Two refusals worth trying

17. Press **Allow**, then reject it in Varial.
    **You should see** a message that starts with `Nothing was granted.` The page still works.
18. Switch Varial to the main network, press **Sign out**, then **Connect Varial**.
    **You should see** `Switch Varial to Test Net and try again.`

## Afterwards

19. Change `.env` back to `DEMO_MODE=true`.
20. Write down which steps passed. Add the links from steps 11, 12 and 15 to `docs/project/STATUS.md`. For a step that failed, note the step number and the message, but never a key or token.
