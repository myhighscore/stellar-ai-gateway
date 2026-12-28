# Decisions

Made while building Layer 1, 26 December 2026. ARCH is `ARCHITECTURE.md`, DEV is `DEVELOPER_REQUIREMENTS.md`.

## Where the documents disagree

ARCH won each time.

| Topic | Other document | What we built, from ARCH |
|---|---|---|
| Who receives payments | DEV 6.2 and 9: the gateway's own address, one key for everything | A separate address. Its secret is in `data/receiver.json`, which gateway code never opens |
| Highest network fee | DEV leaves the number open | 0.1 XLM. We absorb the rest |
| Where price code lives | DEV 13: `payments/prices.py` | `gateway/rates.py`, beside billing |
| Payment interface | DEV 3 has no way to say "this would fail" | `PaymentRefused` added |
| `/config` | DEV 4.3 has no receiving address | `receiver_address` added |
| Known "no permission" errors (6 and 13) | DEV: only says `status` returns zeros | Read as zero. Any other error means "cannot read", so the request is refused |
| Archived contract data | DEV does not say | No separate repair transaction. Stellar does it inside the payment |

DEV 6.2 also says the gateway account needs a trustline. A testnet run showed it does not, because it only moves money between two others. Only the user and the receiving account get one.

## Choices made while building

| Decision | Reason |
|---|---|
| After a payment is signed, only the ledger or its expiry decides the outcome. The reply to "send" is ignored | A lost reply, or an error on a repeated send, can hide a payment that worked. The cost is that a payment that really was rejected blocks the wallet for about a minute before it is retried |
| "Not found" does not count as expired if Stellar's server no longer keeps ledgers from that time (about seven days) | Otherwise, a gateway switched off for over a week could charge twice. That wallet stays blocked until someone checks by hand |
| The payment runs in its own thread, started as the answer is returned | It happens even if the app disconnects. It may begin a few milliseconds before the app has the whole answer |
| Requests per wallet run one at a time, and the wallet stays locked until its payment finishes | This is what limits unpaid answers to one |
| The payment offers up to 1,000 stroops to enter a ledger, on top of the resource fee | The minimum of 100 risks waiting when testnet is busy. What is not used comes back as credit (FR-11) |
| The page asks for a signature once per browser tab, and keeps the token in that tab's session storage | A reload does not need another signature. Closing the tab forgets the token |
| The last message must have the role `user` | Claude Haiku 5.5 rejects anything else. A clear 400 is better than a failed model call |
| Real model calls are never retried automatically | A retry could cost us twice for one answer |
| `/config` also gives the Friendbot address | The page needs it to fund a throwaway wallet |
| Sign-in refusals use the code `invalid_token` | DEV 4.5 lists no other code for it |
| `.env` is the only source of settings; shell variables are ignored | A key exported in someone's shell cannot switch on a paid model by surprise |
| `expires_ledger` is always null in Layer 1 | The token interface has no call that returns it |
| `requirements.txt` pins indirect packages too | A fresh clone gets exactly what we tested |
| Python code is formatted with ruff at 100 columns. Ruff is not a project dependency | Consistent style without another package |

No Stellar skill or MCP server was connected to the build session. Contract calls were checked against the Markdown pages of [developers.stellar.org](https://developers.stellar.org/docs/tokens/token-interface), the installed SDK source, and a throwaway testnet script.

## Layer 2

Made on 28 December 2026. "The account" is the user's smart account.

| Decision | Reason |
|---|---|
| `SmartAccountPayment` extends `AllowancePayment` and replaces two steps: reading the permission and preparing the transaction | Sending, waiting and the crash rules are the same code in both layers, and no Layer 1 file changed |
| A payment is simulated twice, without and with the account's signature | The first simulation does not run the account's checks. It accepts a payment over the budget, and reports a much lower fee |
| The gateway does not look at why the account refused a payment | The number (such as 3221) is only in the diagnostic details. The next request reads the cap again and explains it |
| A wallet with no linked account has balance 0 and cap 0 | The user gets a 402 that says what to do, not a server error |
| The program hash is checked before anything else when linking | Another program could give any answer to the other questions |
| A rule with any policy besides the ones we name is refused | We cannot know when an unknown policy would block a payment we already earned |
| The code in the rule's name is used up in the same database step that saves the link | It can only work once. Linking again replaces the earlier link, so a user can recover after removing a rule |
| Refused links use the code `invalid_request`, and the message names the field | DEV 4.5 lists no other code for it |
| `demo.py --smart-account` starts the gateway with `--payment-method smart_account` | `.env` stays the source of settings, and the demonstration does not rewrite it |
| The scripted demonstration signs as the account's owner with a software key in place of a passkey | A script cannot press a fingerprint reader. The page uses a real passkey. DEV 10.4 planned no Layer 2 script; the founders changed that |
| The demonstration makes a new smart account each time | Every run starts from the same state and shows every step |
| `--prove-cap` borrows the resource settings and the approval's one-time number from an allowed payment | A payment over the budget would stop at simulation. This way it reaches the network and fails there, where anyone can look it up |
| `--prove-cancelled` accepts only "no such rule" and "expired" as proof | A used-up budget also refuses payments, but access would still be open |

**Known limit.** The program hash is checked only when linking. The owner can replace the account's program later. Stellar still protects the owner's money, but such a program could make payments fail or cost the gateway more in network fees.

## Layer 2, the page

Made on 28 December 2026. "The kit" is smart-account-kit 0.11.1.

| Decision | Reason |
|---|---|
| The smart account code is a separate file, loaded only with `PAYMENT_METHOD=smart_account` or when the gateway does not answer | The kit adds 202 KB. The Layer 1 page grew by 3 KB |
| `index.html` holds the words for both methods, marked with `data-method`. The script shows one set | The two texts sit side by side, and `main.js` does not have to build sentences |
| A new budget is added and linked first. Then the earlier rules are removed, with one more passkey approval | Declining the first approval changes nothing. For a few seconds both budgets are open |
| The page finds the gateway's rules by reading the account on Stellar, not from the rule number it saved | It also finds a rule whose confirmation the browser never saw, so no forgotten budget stays open |
| The kit's online index is switched off | We know our own accounts, so removing access does not depend on another company |
| Until an account is linked, the page reads its balance from Stellar | The gateway does not know the account yet and would show 0 after money was added |
| With a smart account, the throwaway wallet gets no money | It only signs in. The money goes to the smart account |
| While the gateway is stopped, "cannot be reached" is shown once, not every five seconds | It would cover the message that access was removed, which works without the gateway |
| `tests/browser` drives a real Chrome with Chrome's own simulated passkey device | It signs like a real one, and Stellar checks the signature. "Declining" means the device reports that it did not recognise its user |

**Known limits.**
- An account can be managed only in the browser that made it. Any other browser shows its address and says so.
- Before each change, the kit looks up the transaction that created the account. Stellar's RPC server keeps it for about seven days. After that the kit asks Stellar's Horizon server. We tested that only with a simulated answer.
- The page cannot move money back out of the smart account. The documents do not ask for it.

## Proposed, not built

- **Refuse the `X-Payment-Asset` header until Layer 3.** Layer 1 ignores it, so a user who sends `XLM` is still charged in the default asset.
- **Combine several small charges into one payment.** On short answers the network fee is larger than the AI cost.
- **A limit on `/demo/fund` and on sign-in attempts.** Needed before the gateway is reachable from outside this computer.
- **Show when the permission expires on the page.** It needs a direct read of the contract's stored data.
- **A command that lists wallets stuck because of the seven-day rule above.**
