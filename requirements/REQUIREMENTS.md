# Requirements: pay-as-you-go AI gateway on Stellar

Version 1, 26 December 2026. Companion document: `DEVELOPER_REQUIREMENTS.md`, which says how each item here is met. Layers 1 and 2 are built. On 28 December 2026, the text on them was brought into line with the code. Layer 3 is built, for the allowance only, and on `main` since 29 December 2026. A tester who wrote none of the code tested it at `4952b6e` on 28 and 29 December (TEST_CASES.md, sixth round). Three decisions of the lead of 29 December are built in `a3eea5b`, `971e26f` and `7890e10` and tested by the engineer, and again by an independent tester at `489404d` on 29 December (TEST_CASES.md, seventh round: 20 of 20 rows passed, without a payment in EURC).

**How to read this.** "Must" means the layer is not finished without it. "Should" means we try, and drop it at the cut line. "Decision:" marks a choice the engineer made that the founders did not; overrule any of them. Times are given in UTC and in Amman time (UTC+3), which we assume is the founders' time zone.

## 1. Problem and target user

Independent developers who want to use models from several AI companies today need an account, a card and often a prepaid balance with each one. Prepaid gateways remove some of those accounts but still ask the developer to deposit money first. Our gateway gives them one address for several models and takes payment from their own Stellar wallet, for what each answer cost, after the answer arrives. They set a spending cap that the Stellar network enforces, and can cancel it whenever they like. The first customer is the independent developer; AI agents with a budget come second.

## 2. Goals and success criteria

| Goal | We have succeeded when |
|---|---|
| A stranger can run it | From a fresh clone, one command shows a chat answer and a real testnet payment, with no AI provider key |
| Payment follows use | Every paid answer has a testnet transaction for that answer's cost plus the network fee |
| The user stays in control | A charge above the cap is refused by Stellar itself, and cancelling works even if our gateway is off |
| It stands out | Layer 2 works: a daily budget held in the user's own smart account, not in our database |
| We submit safely | The project is submitted by 29 Dec 17:00 UTC (20:00 Amman), three hours before the deadline |

## 3. User stories

**Developer paying for AI**
- I change one address and one key in my existing code and can call models from two companies.
- I sign in with my wallet once, without a password or a profile.
- I set the most you may take, and until when.
- I see what each answer cost, what the network fee was, and how much of my cap is left.
- I cancel, and you can take nothing more.

**Gateway operators (us)**
- We refuse a request before paying the AI provider if the user could not cover it.
- We can match each payment to the answer it paid for.
- If one payment fails, that wallet gets no more answers until it is settled.
- We never hold anything that lets us spend beyond what the user granted.

## 4. Functional requirements

Each acceptance check can be done by running the project.

### Layer 1: gateway with a simple token allowance

| ID | Priority | Requirement | Acceptance check |
|---|---|---|---|
| FR-1 | Must | One chat address that works with standard OpenAI client software. | The sample script uses the official OpenAI library, changes only the address and key, and gets an answer. |
| FR-2 | Must | At least two real models from two companies (OpenAI and Anthropic), plus one demo model that needs no provider key and is labelled as fake everywhere it appears. | The model list shows all three when provider keys are set, and only the demo model when they are not. The demo model's answers say they are simulated. |
| FR-3 | Must | The user signs one message with their wallet and receives a gateway token to use as their key. | A request with no token, a wrong token or an expired token is refused. A sign-in message cannot be used twice. |
| FR-4 | Must | The user grants a USDC spending permission with a maximum amount and an expiry, from their own wallet. | After granting 0.10, the page shows 0.10 remaining, and the grant's transaction opens in a Stellar explorer. |
| FR-5 | Must | After each answer, the gateway takes that answer's cost, calculated from the tokens the provider reports at its list price, with no markup. | For any answer, tokens multiplied by the published prices equals the recorded AI cost (rounded up to USDC's smallest unit, 0.0000001), and the amount in the linked transaction equals the recorded total. |
| FR-6 | Must | A request is refused before any model is called if the user's balance or remaining cap could not cover its highest possible cost. | With a cap of nearly zero, the request is refused with a clear message, and no model call or payment is recorded. |
| FR-7 | Must | If a charge fails after an answer was given, that wallet is blocked until the amount is paid. At most one answer per wallet can be unpaid. With FR-22 switched on, at most `ANSWERS_PER_PAYMENT` answers in each asset. | Cancel the permission while an answer is being generated: the next request is refused and names the unpaid amount. Granting again settles it, and service resumes. |
| FR-8 | Must | The user can cancel at any time without our cooperation. | Stop the gateway and cancel using the documented command. Restart: the remaining cap is zero and a new request is refused. |
| FR-9 | Must | One page shows wallet balance, cap remaining, and usage by answer. | After a chat, the page shows the new balance, the cap remaining, and a row with model, tokens, cost, fee and transaction link. |
| FR-10 | Must | The network fee is added to each charge and shown on its own line. | Each usage row lists AI cost, network fee (after any FR-11 credit) and total separately, and the two parts add up to the total. |
| FR-11 | Should | The fee must be estimated before the payment is sent. If the real fee is lower, the difference is credited on the next charge. | The second charge shows a credit equal to the first charge's fee estimate minus its actual fee. |
| FR-12 | Must | One command runs a complete demonstration with a simulated customer: sign in, grant, ask, pay, cancel, and be refused. | The command prints a testnet transaction link for the grant, each payment and the cancellation. |
| FR-13 | Should | A visitor without a wallet extension can use the page with a throwaway test wallet kept in their browser. | In a clean browser, "Use a throwaway test wallet" leads to a paid answer. |

### Layer 2: smart account with a daily budget

Layer 2 is a different way of paying, not an addition to the allowance. The user holds funds in a smart account (a wallet that is itself a program with rules) and adds our gateway as a limited signer. Our signature works only within the limits the user set.

| ID | Priority | Requirement | Acceptance check |
|---|---|---|---|
| FR-14 | Must | The user creates a smart account with a passkey (fingerprint, face or device PIN) and adds the gateway as a limited signer. | The page completes both steps and shows the account address. A chat is then paid from that account. |
| FR-15 | Must | The smart account enforces a daily budget over a rolling period of about 24 hours. | The provided check sends a charge above the budget directly to Stellar, bypassing our own checks, and the network refuses it. |
| FR-16 | Should | Our receiving address is the only place the gateway can send the user's money. The gateway never opens the file with its key. | The provided check attempts a payment to a different address, and the network refuses it. |
| FR-17 | Must | The user can remove the gateway's access from the smart account at any time. | After removal, the next request is refused and a direct charge attempt fails on the network. |
| FR-18 | Must | Chat, token counting, pricing and the usage display behave the same under either payment method. | Switching one setting changes the payment method. The same sample script works, and usage rows look the same. |

### Layer 3: paying in EURC and XLM

**Decision:** Layer 3 is optional and starts only if Layer 2 meets its cut line (section 11, item 2). These priorities apply only if it is started.

| ID | Priority | Requirement | Acceptance check |
|---|---|---|---|
| FR-19 | Must | The user can pay in USDC, EURC or XLM. We keep what we receive and convert nothing. | One answer is paid in each asset. Each usage row shows the asset, the exchange rate used and when that rate was published. |
| FR-20 | Must | The price is read at charge time and refused if it is too old. | With the maximum age set to one second, EURC and XLM requests are refused with a clear message, and USDC still works. |
| FR-21 | Should | The XLM price is compared with a second source and refused if they disagree by more than 2%. | A test with two disagreeing prices results in a refusal. |

In Layer 3 each asset has its own permission and its own cap. A single combined budget across assets is not offered.

**As built on 28 December.** EURC and XLM can be paid only from an allowance (Layer 1). With a smart account only the dollar can be used: a budget per asset is not built. FR-20: the price is fixed when the request is accepted, read again at the charge, and the earlier one is used if the feed fails then. The dollar never waits for a price. If no feed answers when the gateway starts, it offers only the dollar until the next start. In demo mode the dollar is DUSD, not USDC.

**Decided by the lead on 29 December, 00:15 UTC, and built** in `a3eea5b`, `971e26f` and `7890e10` (tested by the engineer, and again by an independent tester at `489404d` on 29 December (TEST_CASES.md, seventh round: 20 of 20 rows passed, without a payment in EURC); merged into `main` on 29 December, 01:02 UTC). Dollars always use the fixed XLM price of `config/prices.json` for the network fee, as before Layer 3, and ask no feed. Every XLM price that is used is compared with RedStone (FR-21), also when it only converts the fee of a EURC payment. At the charge the new price is used only if neither the asset's price nor the XLM price is more than 5% away from the one saved when the request was accepted; otherwise the saved price is used, as when the feed fails. 5% is counted as a part of the lower of the two prices. A debt collected later uses its saved price if the market moved more. [DECISIONS.md](../docs/project/DECISIONS.md#layer-3-three-decisions-after-the-independent-test) has the reasons.

**Known limits of Layer 3.** After a start without prices, EURC and XLM stay off until the next start, and the gateway then does not show a wallet its open XLM permission (`python3 demo.py --cancel` and the page of a gateway with prices still close it). EURC has a single price source. A row in dollars shows no price on the page, although FR-19 asks for it (the API returns it). The header `X-Payment-Asset` sent twice is read as its first value. FR-19c is not done: no public price site can be opened from our machine.

### One payment for several answers

The lead decided this on 29 December 2026 ([DECISIONS.md](../docs/project/DECISIONS.md#one-payment-for-several-answers)). Until then it was an argued non-goal (section 6).

| ID | Priority | Requirement | Acceptance check |
|---|---|---|---|
| FR-22 | Should | With the setting `ANSWERS_PER_PAYMENT` above 1 (at most 20), one payment covers that many answers of a wallet in one asset, so that the network fee is paid once for all of them. Fewer answers are paid together when the oldest has waited `PAY_AFTER_SECONDS` (60; from 5 to 3600). The default is 1: one payment per answer, as before. | With 5: five answers give one transaction, and its amount is the sum of the five AI costs and one network fee. One answer alone is paid after the waiting time. With 1: nothing differs from before. |

**As built on 29 December.** It works with the allowance and with the smart account, and in every asset. The answers of a wallet wait, and are paid together when `ANSWERS_PER_PAYMENT` of them wait in one asset, when the oldest has waited `PAY_AFTER_SECONDS`, when the gateway starts, or before a request that the cap or the balance does not cover together with them. After that last payment the gateway checks the request again: in dollars it is refused then, and the refusal does not mention the payment; in XLM and EURC it can go through. Each usage row keeps its own AI cost. The rows of one payment share its transaction hash, and the network fee and the fee credit stand on the newest row. `GET /v1/usage` names what waits in the chosen asset. A wallet can then take up to `ANSWERS_PER_PAYMENT` answers in each asset it has a permission for without paying, where FR-7 said one: an independent tester took 8 with 5 per payment in two assets. That is why the default is 1 and why the setting is the operator's risk, with a small number recommended. The timer pays one wallet after another, about 5 seconds each, and does not try a failed payment again: it is collected before the wallet's next request and at the next start. A refusal names the debt in the asked asset only. `waiting` and `unpaid` in `/v1/usage` are AI costs without the fee. The fee credit belongs to the wallet, also across smart accounts. NFR-5 holds: the hash is saved on all rows of a payment before it is sent. Who ran which test is in TEST_CASES.md, sections 9 and 12.

## 5. Non-functional requirements

| ID | Area | Requirement | How to confirm |
|---|---|---|---|
| NFR-1 | Security | We never receive, store or ask for a user's private key or passkey. | The interface has no field for one, and every grant is signed in the user's wallet, browser, or simulated-customer program. |
| NFR-2 | Security | Caps are enforced by Stellar, not only by our software. | The over-cap check for each layer is refused by the network. |
| NFR-3 | Security | No secret appears in the repository, its history or the logs. | A secret scan of the history is clean, and logs from a full demo contain no key or token. |
| NFR-4 | Security | Request size and answer length are limited. | An oversized request is refused before a model is called. |
| NFR-5 | Reliability | One answer is never charged twice, including after a restart. | Stop the gateway during a payment and restart it: exactly one payment exists for that answer. |
| NFR-6 | Usability | Every refusal says what happened and what to do next, in plain words. | Trigger each refusal listed in section 4 and read the message. |
| NFR-7 | Fresh clone | On a computer with only the listed prerequisites and internet access, cloning and running one command leads to the full FR-12 demonstration. No file needs editing, and no account, card or wallet is needed. Target: under ten minutes on the first run. | Someone does it on a computer that has never held the project. |
| NFR-8 | Code quality | One command runs all automated tests, offline once installed. Billing arithmetic is fully covered. Payment sits behind one interface. | Run the test command. |
| NFR-9 | Honesty | The README states only what works, lists what is mocked, credits contracts we did not write, and contains no text aimed at influencing evaluation. | Read the README against section 10. |
| NFR-10 | Safety | The project runs on Stellar testnet only and refuses to start on any other network. | Change the network setting: it refuses to start. |

## 6. Non-goals

- User accounts, passwords, admin panel, database server, or any billing screen beyond the one page.
- Mainnet, real money, card payments, swapping between currencies, or a DEX.
- Letting AI providers register themselves, or topping up our provider balances automatically.
- Payment channels, mobile app, microservices, Kubernetes, or a CI pipeline beyond the test command. The workflow `.github/workflows/tests.yml` runs the test command and two lint commands, and nothing else: we read this non-goal as allowing that ([DECISIONS.md](../docs/project/DECISIONS.md#choices-made-while-building)).
- More than three models or three payment assets.
- A smart contract we wrote ourselves. FR-16 uses OpenZeppelin's published source unchanged.
- **Decision:** answers that stream word by word, images, files and tool calling are left out of every layer. You excluded streaming from Layer 1; I extended that because each adds billing cases without helping the demo.

### Out of scope, argued for

- **Collecting several small charges in one payment.** The network fee is larger than the cost of a typical short answer (section 8, risk 1), so a real product would need this. The decision was to keep one payment per answer (section 11, item 1). **Lifted by the lead on 29 December 2026:** it is built as FR-22, and one payment per answer stays the default ([DECISIONS.md](../docs/project/DECISIONS.md#one-payment-for-several-answers)).

## 7. Assumptions and open questions

**Assumptions**
- Both founders work 6 to 8 hours a day on Amman time.
- You have working OpenAI and Anthropic keys with credit.
- One USDC is treated as one US dollar.
- Hackathon facts come from your digest of the official pages, not from the pages themselves.

**Open questions**
- Do both of you meet every eligibility rule? Besides age, the digest lists residence, sanctions, and whether receiving cryptocurrency is legal where you live. I have not checked your country's law.
- Do OpenAI's and Anthropic's terms allow even a free public demonstration? I could not confirm this, and it is not legal advice.
- What will a pull really cost? Answered on 28 December: about 0.0009 XLM in Layer 1, and in Layer 2 0.007 XLM, or up to 0.09 for a first payment ([DECISIONS.md](../docs/project/DECISIONS.md#the-recipient-limit-fr-16)). Section 8 still has other projects' measurements.
- Are the testnet price feeds updating reliably? I confirmed their published addresses, not their live behaviour. This matters only for Layer 3.

## 8. Risks, fallbacks and cut lines

| # | Risk | What it means | Fallback |
|---|---|---|---|
| 1 | **Network fees exceed the AI cost.** | An answer with 500 tokens in and 300 out costs about $0.0002 on either chosen model. Measured testnet fees were about $0.0003 for a plain transfer, $0.0006 to $0.0010 for a smart-account payment, and $0.004 to $0.006 when stored data also needed renewing. [Plain transfer](https://github.com/x402-foundation/x402/issues/3515), [smart account](https://github.com/JoseCToscano/stellar-x402-policies), at [XLM ≈ $0.118](https://coinmarketcap.com/currencies/stellar/). | Show the fee openly, and name combined payments as the next step. Since 29 December they are built (FR-22), and switched off by default. |
| 2 | **Provider terms.** [Anthropic](https://www.anthropic.com/legal/commercial-terms?facet2=pdf) bars reselling without approval; [OpenAI](https://openai.com/policies/business-terms) bars reselling access to an account. | A real business may need permission or different suppliers. | Testnet demo with no revenue, risk stated in the README, demo model by default, and no public site running on your keys. |
| 3 | **Similar projects exist.** For example, an [x402 AI gateway on Stellar](https://github.com/mallonepay/pay-per-token-llm-gateway) also takes USDC payments. The digest says paywalls of this kind have been built many times this year. | Layer 1 alone is weak on innovation. | Make Layer 2 the priority after Layer 1. Our difference is no deposit, payment after the answer, and a budget enforced by the user's own account. |
| 4 | **Layer 2 is new to both of you.** | It could use up the time needed for polish. | Ship Layer 1, which stays working behind the same interface. |
| 5 | **The recipient limit is unaudited and unreleased.** Its [author says so](https://github.com/OpenZeppelin/stellar-contracts/pull/1008). | A fault in it could let a payment go elsewhere. | Not needed: it works with the deployed smart account. The README says that it is unaudited. |
| 6 | **Test funds are hard to get.** Circle's [faucet](https://faucet.circle.com/) is a manual website. | A fresh clone could stall. | Use our own labelled test dollar in the one-command demo. |
| 7 | **Testnet or a wallet is down on the day.** | The live demo fails. | Keep transaction links from earlier runs in the README, dated and labelled. |
| 8 | **A user cancels before we collect.** | We lose the cost of one answer. | Accepted by you. FR-6 and FR-7 limit it to one answer per wallet, or with FR-22 switched on to `ANSWERS_PER_PAYMENT` answers per wallet and asset. |

### Cut lines

These are the cut lines of 26 December. Layers 1 and 2 are built, with FR-16. [PLAN.md](../docs/project/PLAN.md) has the later times that replaced those of Layer 2 and Layer 3.

| Layer | Must work by | If not |
|---|---|---|
| Layer 1 | 27 Dec 20:00 UTC (23:00 Amman) | Drop the "should" items and keep going. Layer 2 does not start until Layer 1 works. |
| Layer 2, recipient limit (FR-16) | 28 Dec 15:00 UTC (18:00 Amman) | Drop FR-16 and keep the daily budget. |
| Layer 2 | 28 Dec 19:00 UTC (22:00 Amman) | Ship Layer 1. |
| Layer 3 | 29 Dec 11:00 UTC (14:00 Amman); start only if Layer 2 met its cut line | Ship Layer 2. |
| No more features | 29 Dec 12:00 UTC (15:00 Amman) | Only fixes, the fresh-clone test and the README after this. |
| Submit | 29 Dec 17:00 UTC (20:00 Amman) | The official deadline is 20:00 UTC (23:00 Amman), with no late entries. |

**My honest expectation** on 26 December: Layer 1 is realistic. Layer 2 is achievable but tight. Layer 3 is unlikely, and the time would probably be better spent making Layer 2 solid.

## 9. How this maps to the judging criteria

| Criterion | Points | Requirements that support it |
|---|---|---|
| Working product | 30 | FR-1 to FR-10, FR-12, FR-14, FR-15, NFR-5, NFR-7 |
| Innovation | 25 | FR-5, FR-8, FR-14 to FR-17, NFR-2 |
| Market fit | 25 | FR-1, FR-2, FR-3, FR-9, FR-10, FR-13, FR-19, NFR-6 |
| Code quality | 20 | FR-18, NFR-3, NFR-4, NFR-8, NFR-9 |

## 10. What is mocked or manual

Wording for the README, to be trimmed to match what ships:

- The demo model is fake. It returns fixed text and has an invented price. Payments for it are real testnet transactions.
- The one-command demo uses DUSD, a test dollar we issue ourselves on testnet. It is not Circle's USDC and has no value. The project can also be set to use Circle's testnet USDC.
- The simulated customer in the demo is a script with its own throwaway key. The gateway never sees that key.
- Prices for AI models are copied by hand from the providers' pages, with the date shown.
- The XLM price used to convert the network fee is a fixed number in a settings file for every payment in dollars, since `a3eea5b`: as tested at `4952b6e`, an allowance in dollars used the feed's price when it was fresh. For EURC and XLM, Layer 3 reads it from the feed.
- We top up our AI provider accounts by hand.
- The smart account and daily-budget contracts were written by OpenZeppelin and deployed by the Smart Account Kit team, not by us. These kits have not been publicly audited.
- Testnet only. AI provider terms on resale would have to be settled before any commercial use.

## 11. Decisions for you to confirm or overrule

The documents already follow these choices. If you say nothing, they stand.

1. **Decision: one Stellar payment per answer.** Reason: it is what you asked for, it is the simplest to build, and each answer can be matched to its own transaction. Cost: the network fee is larger than the AI cost of a short answer (risk 1). Alternative: combine small charges into one payment, which lowers fees but lets several answers go unpaid at once and adds billing code. **Overruled on 29 December 2026:** the alternative is built as FR-22. One payment per answer is still the default ([DECISIONS.md](../docs/project/DECISIONS.md#one-payment-for-several-answers)).
2. **Decision: Layer 3 is optional and starts only after Layer 2 meets its cut line.** Reason: Layer 2 is what sets us apart, and its schedule is already tight. Alternatives: drop Layer 3 now and list it as future work, or keep it as a firm goal, which needs an earlier Layer 2 cut line and raises the risk of shipping only Layer 1.
3. **Decision: the one-command demo uses DUSD, our own test dollar.** Reason: a fresh clone then needs no website visit. We should also record real transactions with Circle's testnet USDC. Alternative: Circle's testnet USDC only, with a manual faucet step for everyone who runs the project.
4. **Decision: the models are GPT-6 Luna, Claude Haiku 5.5 and the demo model.** Reason: two companies, low cost, three in total. Alternative: a larger model from either company, at a higher price per answer.
5. **Decision: build the recipient limit (FR-16) from a fixed version of OpenZeppelin's main code.** Reason: you approved it as a "should", and the policy is not in their latest full release. Alternative: leave FR-16 out and rely on the daily budget alone.
