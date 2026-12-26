# Stellar Hacks: Full Orbit — digest of the official pages

Read from the DoraHacks pages on 26 December 2026 (Amman time). This is a summary in my own words, not the
original text. Where exact wording matters (the Rules), check the source page.

Sources:
- Details: https://dorahacks.io/hackathon/stellar-hacks-full-orbit/detail
- Ideas: https://dorahacks.io/hackathon/stellar-hacks-full-orbit/ideas
- Resources: https://dorahacks.io/hackathon/stellar-hacks-full-orbit/resources
- Rules (last updated 9 December 2026): https://dorahacks.io/hackathon/stellar-hacks-full-orbit/rules

---

## 1. Details page

**Framing.** The last Stellar Hacks of 2026, a "year in review" event. No required theme and no required
technology: build anything on Stellar using what shipped in 2026. At the time of reading: 1,138 builds,
2,030 hackers.

**Dates (UTC).** Pre-registration 10 Dec 16:00. Submissions open 14 Dec 16:00. Deadline 29 Dec 20:00.

**What shipped in 2026 (the "mixtape").**
- Six protocol upgrades: ZK-friendly cryptography, delegated auth for smart accounts, faster ledgers,
  post-quantum signature verification.
- Tokenized real-world assets passed $5 billion.
- New stablecoins: USDT0, USDe, MGUSD, YLDS, alongside USDC, EURC, PYUSD.
- Cross-chain: Axelar, Circle CCTP, LayerZero.
- Agent payments: x402 and MPP live on mainnet; Stellar CLI commands for AI agents.
- Privacy: audited Confidential Tokens library, Private Payments preview, Noir and RISC Zero verifiers.
- Oracles: RedStone, Pyth, Chainlink joined Reflector.
- DeFi: Curve, Sushi, AXIS, Zenex, Templar; Blend v2.1.
- Tooling: Smart Account Kit, OpenZeppelin Contracts v0.8, Stellar Registry, Scaffold Stellar,
  Stellar Skills, Raven MCP server.
- Wallets: Freighter renamed Varial; MetaMask added Stellar as a default network.

**What to build.** Anything on Stellar; projects that connect two items from the list are invited.

**Submission requirements.**
1. Public repo (GitHub, GitLab or Bitbucket) with full source and a clear README: what it does, who it
   is for, how to run it. Unfinished or mocked parts must be stated.
2. Something running on Stellar testnet or mainnet, with contract IDs or a few transaction hashes.
3. Run instructions: setup steps, environment variables (no secrets) and the one command that starts
   the demo, in a "How to run" README section or an AGENTS.md file. A live link also works.
A demo video is optional.

**Judging (100 points).** What runs counts for more than what is claimed. Only work done during the
hackathon is scored.
- Working product, 30: does it build, run and do what the README says?
- Innovation, 25: new for Stellar, or a real twist on a known idea?
- Market fit, 25: who is it for, and would they use it?
- Code quality, 20: would another developer trust it and build on it?
Unconfirmable claims count as not done. Ties go to the higher working-product score. Gaming the judging
disqualifies.

**Prizes (paid in XLM).** 1st $3,000; 2nd $2,000; 3rd $1,250; 4th $1,000; 5th $750; 6th–10th $400 each.

**Support.** Telegram: https://t.me/+xbR70co9lYU1YmQx · Discord: https://discord.gg/stellardev

---

## 2. Ideas page

Prompts, not requirements. The page says a sharp, working "mild" project beats an unfinished moonshot.

**Mild**
- Price guard: contract reading 2–3 oracles, taking the median, rejecting stale or divergent prices.
- Deposit from any chain: add a Circle CCTP flow so USDC arrives from another chain in one step.
- No seed phrase, no fees: passkey sign-up, smart account, sponsored transactions, in an existing app.
- Paid API in your choice of dollar: an x402 endpoint settled in EURC or USDT0 instead of USDC.
- Name it and prove it: publish a contract to Stellar Registry with a reproducible build and a badge.

**Medium**
- Agent wallet with real limits: smart account that lets an agent pay over x402 or MPP within a daily
  budget and only to approved merchants.
- Checkout for the CLI: Stellar CLI plugin that pays x402 and MPP endpoints.
- Put tokenized assets to work: borrow against or exit a tokenized fund using Blend, Templar, Curve, AXIS.
- Agent payments dashboard: index and display x402 and MPP payments on Stellar.
- Yield router: move a balance between vaults and lending pools by live rate, with risk labels.

**Spicy**
- Quantum-safe account: smart account verifying ML-DSA signatures (Protocol 30).
- Confidential token wallet: client for the Confidential Tokens library with an auditor view key.
- One update, whole fleet: contract factory using Protocol 28 shared executables.
- One contract, a million deposit addresses: muxed contract addresses per user.

**Wild**
- A market Stellar lacks: prediction market, options venue or collateral-backed stablecoin.
- Pay per token: streaming micropayments for AI inference over MPP payment channels.
- Cross-chain treasury agent: moves funds over CCTP, LayerZero and Axelar under a human-set policy.

**Already built many times this year** (can still win, but originality is judged against them):
shielded pools and mixers, x402 paywalls, agent registries and marketplaces, ZK KYC gates,
proof-of-reserves demos, Battleship or poker clones.

---

## 3. Resources page

**Versions.** Mainnet and testnet run Protocol 30 "Bell". Use Stellar CLI 30.0.1, Soroban Rust SDK 30.0.0,
JavaScript SDK 17.4.0 (Node 22.12+). Current list:
https://developers.stellar.org/docs/networks/software-versions

**Protocol upgrades**
- P25 X-Ray (Jan): BN254 and Poseidon host functions. https://stellar.org/blog/developers/stellar-x-ray-protocol-25-upgrade-guide
- P26 Yardstick (May): contracts create trustlines and accounts, TTL control. https://stellar.org/blog/foundation-news/stellar-yardstick-protocol-26-upgrade-guide
- P27 Zipper (Jul): delegated authentication for smart accounts. https://stellar.org/blog/foundation-news/stellar-zipper-protocol-27-upgrade-guide · example: https://developers.stellar.org/docs/build/smart-contracts/example-contracts/delegate-auth
- P28 Adapter (Sep): faster ledgers, fleet upgrades, sparse maps. https://stellar.org/blog/developers/adapter-protocol-28-upgrade-guide
- P30 Bell (Nov): muxed contract addresses, ML-DSA verification, millisecond timestamps. https://stellar.org/blog/developers/bell-protocol-30-upgrade-guide
- All upgrades: https://stellar.org/protocol-upgrades · Network limits: https://lab.stellar.org/network-limits

**Smart accounts and passkeys** (kits not yet publicly audited: testnet or small value only)
- Smart wallets guide: https://developers.stellar.org/docs/build/guides/contract-accounts/smart-wallets
- Smart Account Kit (TypeScript; passkeys, multiple signers, spending-limit policies): https://github.com/stellar/smart-account-kit
- OpenZeppelin Relayer (sponsored fees): https://developers.stellar.org/docs/tools/openzeppelin-relayer
- Passkey Guestbook tutorial: https://developers.stellar.org/docs/build/apps/guestbook

**Agent payments**
- x402: https://developers.stellar.org/docs/build/agentic-payments/x402 · facilitator: https://developers.stellar.org/docs/build/agentic-payments/x402/built-on-stellar
- MPP (charges and streaming sessions): https://developers.stellar.org/docs/build/agentic-payments/mpp
- Stellar CLI for agents: https://developers.stellar.org/docs/tools/cli/agent-cli
- Pay for APIs with x402 from the CLI: https://developers.stellar.org/docs/tools/cli/agent-cli/guides/pay-for-apis-x402
- CLI plugins: https://developers.stellar.org/docs/tools/cli/plugins-list

**Stablecoins and cross-chain** (some assets are allowlisted or have clawback; check flags and issuer)
- USDT0: https://developers.stellar.org/launch/usdt0 · via LayerZero (mainnet only): https://developers.stellar.org/docs/tokens/usdt0-layerzero
- Circle CCTP (works on testnet): https://developers.stellar.org/docs/tokens/cross-chain-transfers · addresses: https://developers.circle.com/cctp/references/stellar-contracts
- LayerZero: https://docs.layerzero.network/v2/developers/stellar/overview
- Axelar: https://docs.axelar.dev/dev/send-tokens/stellar/intro/
- Asset issuance stack: https://developers.stellar.org/docs/tokens/asset-issuance-stack

**Oracles** (never rely on one feed for anything that moves money; check freshness)
- Providers with mainnet and testnet addresses (Reflector, RedStone, Chainlink, Pyth): https://developers.stellar.org/docs/data/oracles/oracle-providers

**Privacy and ZK** (mostly testnet previews)
- https://developers.stellar.org/docs/build/apps/zk · https://developers.stellar.org/docs/build/apps/privacy
- Confidential Tokens: https://docs.openzeppelin.com/stellar-contracts/tokens/confidential/confidential
- Private Payments preview: https://stellar.org/blog/developers/developer-preview-stellar-private-payments
- RISC Zero verifier: https://stellar.org/blog/developers/risc-zero-verifier
- Noir / UltraHonk verifier: https://github.com/NethermindEth/rs-soroban-ultrahonk
- Groth16 example: https://github.com/stellar/soroban-examples/tree/main/groth16_verifier

**DeFi**
- Blend: https://docs.blend.capital/mainnet-deployments · Soroswap: https://soroswap.finance · DeFindex: https://defindex.io · Aquarius: https://aqua.network
- Curve: https://news.curve.finance/curve-is-live-on-stellar · AXIS: https://axis.markets/docs/developers/overview/
- Zenex: https://zenex-docs.pages.dev/deployments/contract-addresses · Templar: https://www.templarfi.org/blog/precept
- XOXNO: https://xoxno.com/docs/stellar-lending/overview
- DeFi security practices: https://stellar.org/blog/ecosystem/stellar-defi-security-standards-and-best-practices

**Developer tooling**
- Stellar CLI: https://developers.stellar.org/docs/tools/cli
- Scaffold Stellar: https://developers.stellar.org/docs/tools/scaffold-stellar
- OpenZeppelin Contracts for Stellar: https://developers.stellar.org/docs/tools/openzeppelin-contracts
- Stellar Registry: https://developers.stellar.org/meetings/2026/11/12
- RPC queryEvents (beta): https://developers.stellar.org/docs/data/apis/rpc/api-reference/methods/queryEvents · providers: https://developers.stellar.org/docs/data/apis/rpc/providers
- Fuzzing: https://developers.stellar.org/docs/build/guides/testing/fuzzing

**AI development assistance**
- Raven MCP (docs plus live ecosystem data): https://raven.stellar.org · endpoint https://raven.stellar.org/mcp · source: https://github.com/stellar-experimental/stellar-raven
- Building with AI (how to connect Raven, Docs MCP, Skills): https://developers.stellar.org/docs/build/building-with-ai
- Stellar Skills: https://skills.stellar.org/
- Stellar Dev Skill repo: https://github.com/stellar/stellar-dev-skill
- llms.txt: https://developers.stellar.org/llms.txt

**Wallets**
- Stellar Wallets Kit: https://stellarwalletskit.dev · https://github.com/Creit-Tech/Stellar-Wallets-Kit
- Varial (formerly Freighter): https://stellar.org/blog/foundation-news/freighter-is-now-varial
- Six ways to connect a wallet: https://developers.stellar.org/meetings/2026/08/20

**Core tools and community**
- Docs: https://developers.stellar.org/ · Lab: https://lab.stellar.org · SDKs: https://developers.stellar.org/docs/tools/sdks
- Ecosystem resources: https://github.com/stellar/ecosystem-resources/
- Hackathon FAQ: https://github.com/briwylde08/stellar-hackathon-faq
- Ecosystem DB (find existing work first): https://github.com/lumenloop/stellar-ecosystem-db

---

## 4. Rules page (summary; the source page is authoritative)

**Parties.** Sponsor: Stellar Development Foundation (funds the prizes). Organizer: the Stellar Hacks team.
Platform: DoraHacks (host only).

**Who can enter** (solo or team; must hold both at entry and when a prize is paid)
- At least 18 and of legal age where you live. CONFIRMED.
- Not a citizen of, located in, or resident in Cuba, Iran, North Korea, Syria, Russian-controlled
  regions of Ukraine, or any other region under comprehensive US sanctions.
- Not on, or controlled by anyone on, US, UN, EU or UK sanctions lists.
- Not living where receiving or holding cryptocurrency is illegal or needs a licence you lack.
- Not an SDF employee, Stellar Hacks team member, judge, or their close family or household.
- Taking part does not breach an agreement with an employer or anyone else.
The Organizer may ask any participant for proof of eligibility at any time.

**How to enter**
- Register on DoraHacks and submit before the deadline. The DoraHacks countdown is the official clock.
  No late submissions.
- Meet the Details-page submission requirements.
- Only work done in the submission period is scored; the repo as it stands at the deadline is judged.
- Work must be original, or use third-party code, assets and services you have the right to use under
  their licences. No infringement, malware, exposed secrets or private keys, or anything built to break
  the law or harm users.
- One prize per project.
- Nothing in the rules prohibits AI-written code.

**Judging.** Judges clone, build and run submissions and check on-chain references. Same four criteria
and weights as above. Disqualifying manipulation includes hidden or misleading content meant to
influence evaluation, fake or borrowed on-chain evidence, and multiple accounts. Decisions are final.

**Prizes and payment**
- Valued in USD, paid in XLM at a public market rate on the day sent.
- Awarded per project to one payee; the team shares it among themselves.
- Sent only to a Stellar account the verified payee controls (correct memo needed for exchange addresses).
- Normally within 30 days of the announcement, after verification and tax forms.

**Winner verification.** CONFIRMED: there is an ID check.
- Each winning project names one team member as payee.
- The payee passes identity verification through Didit: government photo ID, live selfie matched to it,
  sanctions and watchlist screening, possibly device and location checks.
- The payee confirms every team member is eligible; the Organizer may require any member to verify too.
- The payee supplies a Stellar address and tax forms (W-8BEN for non-US persons).
- All of this within 14 days of notice, or the prize is forfeited.

**Other.** Winners pay their own taxes. You keep ownership of your project; SDF and the Organizer may
show and link to it for promotion. Submissions are public. Follow the DoraHacks Code of Conduct.
The Organizer may change or cancel the event. You build and deploy at your own risk.
Questions go to the Telegram group or the team via the DoraHacks page.
