# Manual test: a passkey on a real device

Nobody has done this test yet. It takes about 15 minutes. Everything is on Stellar testnet and has no real value.

We checked these steps with Chrome's simulated passkey device, on Linux. Only a person can check a real fingerprint reader, face camera, device PIN or phone.

The words of our page and terminal are quoted exactly. Your browser and Windows use their own words, and may first ask where to save the passkey.

**Before you start:** never put a secret key, a device PIN or a gateway token into a document or a chat.

## Prepare

1. In the project folder, stop any running gateway with Ctrl+C. Then run `git pull`.
   **You should see** a list of changed files, or `Already up to date.`
2. Open `.env` and check that it says `DEMO_MODE=true`. The test money exists only in that mode.
3. Start the gateway.
   Windows: `py demo.py --serve --smart-account`
   macOS, Linux: `python3 demo.py --serve --smart-account`
   **You should see** `The page is at http://localhost:8000`. If it says `unrecognized arguments: --smart-account`, run `git checkout layer2` and start it again.
4. Open <http://localhost:8000>.
   **You should see** the buttons **Connect Varial** and **Use a throwaway test wallet**.

## Test

**Testnet can be busy.** Then a step takes longer, up to about a minute. If Stellar has still not confirmed it, the page says `Stellar testnet is busy. This step is not confirmed, and it may still go through. Wait three minutes, look at the numbers on this page, and then try again.` Adding test money has other words for the same: `The test money could not be sent, because Stellar testnet did not answer as expected. Try again in a minute.` Do what the message says. It is not a fault of your device. If it happens in step 6, the second try makes a second passkey and a second account. Use that one: the first stays empty.

5. Press **Use a throwaway test wallet**.
   **You should see** `Signed in with a test wallet that lives in this browser. Next, create a smart account.` The balance and the daily budget are both `0.00`.
   *This wallet only signs you in. It never holds the money.*
6. Press **Create smart account**, and confirm with your fingerprint, face, PIN or phone.
   **You should see** first `The passkey is ready. Waiting for Stellar to create the account.`, then `Your smart account is ready. Next, add money to it.` and an address that starts with `C`. **Save the link.**
   *Your passkey made an account on Stellar.*
7. Press **Add 5 test dollars**.
   **You should see** `Added 5 test dollars. Next, set a daily budget.` and a balance of `5.00`. No passkey is asked for.
8. Under **Ask**, choose the model that starts with `demo-model (simulated)`, keep the question and press **Send**.
   **You should see** a refusal that starts with `Your remaining cap is 0.0000000`. **Usage** still says `No answers yet.`
   *Without a budget there is no answer and no payment.*
9. Under **Daily budget**, keep `0.10` and `7` days and press **Allow**. This time, cancel the passkey request.
   **You should see** `Nothing was granted. The passkey request was cancelled or timed out. Try again when you are ready.` The daily budget is still `0.00`.
   *Without your passkey nothing changes.*
10. Press **Allow** again and confirm.
    **You should see** `Allowed up to 0.10 in any 24 hours.` and a daily budget of `0.10`. **Save the link.**
11. Under **Ask**, press **Send**.
    **You should see** first `Waiting for the answer.`, for a moment only. Then an answer that starts with `[Simulated answer]`, and a new row under **Usage** that says `paying…`, then `paid` within about 15 seconds. No passkey is asked for. **Save the link behind** `paid`**.**
    *The gateway takes this payment with its own key, inside your budget.*
12. Open that link, and <http://localhost:8000/config> beside it.
    **You should see** a successful `transfer`, from the `C` address of step 6 to the `receiver_address` in `/config`. The amount equals **Total** in the row.
    *The money left your smart account and went to the one allowed address.*
13. Wait five seconds, then compare the numbers at the top of the page.
    **You should see** that the balance and the daily budget both went down by exactly **Total**.
14. Press **Remove access** and confirm.
    **You should see** `Cancelled. The gateway can take nothing more from this smart account.` and a daily budget of `0.00`. **Save the link.**
15. Press **Send** again.
    **You should see** the refusal of step 8, and no new row.
    *The gateway's key no longer works on your account.*

## Remove access while the gateway is off

16. Press **Allow** and confirm.
    **You should see** a daily budget of `0.10` again.
17. Stop the gateway with Ctrl+C. In the same folder, start a plain file server for the page.
    Windows: `py -m http.server 8000 --bind 127.0.0.1 --directory web/dist`
    macOS, Linux: `python3 -m http.server 8000 --bind 127.0.0.1 --directory web/dist`
    **You should see** a line that starts with `Serving HTTP on 127.0.0.1 port 8000`.
18. Open <http://localhost:8000> again in the same browser.
    **You should see** `The gateway is not running. You do not need it for this: your passkey tells Stellar directly.` and your smart account in the list.
19. Press **Remove access** and confirm.
    **You should see** `Cancelled. The gateway can take nothing more from this smart account.` **Save the link.**
    *You can take the key away without us.*
20. Stop the file server with Ctrl+C, start the gateway as in step 3, and reload the page. Press **Send**.
    **You should see** a daily budget of `0.00` and the refusal of step 8.
21. Open <http://127.0.0.1:8000>.
    **You should see** `Passkeys need an address with a name, not a number. Open this page here instead: http://localhost:8000`
    *A passkey belongs to a name. The same page at another address cannot use it.*

## Optional: a real model

A smart account has never paid for a real model's answer. This step costs a fraction of a cent, which Anthropic bills to the owner of the key.

22. This needs a key after `ANTHROPIC_API_KEY=` in `.env`. If you add it now, stop the gateway and start it again as in step 3. Go back to <http://localhost:8000>. Press **Allow** and confirm. Under **Ask**, choose the model that starts with `claude-haiku-5-5`, type one short question and press **Send**.
    **You should see** a real answer, and a new row that becomes `paid`. Open its link: the amount equals **Total** in the row. **Save the link**, and press **Remove access** again.

## Afterwards

23. Write down the date, the device and its operating system, the browser and its version, and how you confirmed (fingerprint, face, PIN or phone). Add which steps passed, and the links from steps 6, 10, 11, 14, 19 and 22. For a step that failed, note its number and the message, but never a key, PIN or token.
24. Put this in `docs/project/STATUS.md`. Then correct "Not tested" in `README.md`.
