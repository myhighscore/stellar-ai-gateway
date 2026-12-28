// Layer 2 permission: the money is in a smart account, owned by a passkey. The gateway's key gets
// one rule on it: transfers of one token, up to a daily budget. Loaded only in this mode.
import {
  Address, Keypair, Operation, TransactionBuilder, nativeToScVal, scValToNative,
} from '@stellar/stellar-sdk';
import {
  IndexedDBStorage, SmartAccountKit, createCallContractContext, createEd25519Signer,
  createSpendingLimitParams, decodeContractError, signersEqual,
} from 'smart-account-kit';
import { GatewayUnreachable, call } from '../gateway.js';
import { PartlyDone, patient, patiently, plainError, shortAddress } from '../stellar.js';
import { keyWallet, savedKey } from '../wallets.js';

const LEDGERS_PER_DAY = 17_280; // one ledger takes about five seconds
const APPROVAL_LEDGERS = 36; // 180 seconds, like the transaction that carries the approval
const OWNER_RULE = 0; // the account's default rule. Only the passkey is on it, and that must stay so
const RULE_NOT_FOUND = 3000; // the account's error for a rule number that is not in use
const LARGEST_RULE_ID = 500; // ends the search if a rule disappears while we are looking for it
const ACCOUNTS_KEY = 'smart-accounts';
const FEE_KEY = 'smart-account-fee-key';
const PASSKEY_FORGOTTEN = 'This browser has lost its record of the passkey for this smart account, so it can no longer change the account. The gateway’s access ends by itself, after the days that were chosen when it was allowed.';

const storage = new IndexedDBStorage(); // where the kit keeps what it knows about our passkeys

/**
 * The accounts made in this browser, by the wallet that was signed in:
 * { account, credentialId, ruleId, config }. The gateway's public settings are kept too, so
 * that access can be removed when the gateway is gone.
 */
export function savedAccounts() {
  return JSON.parse(localStorage.getItem(ACCOUNTS_KEY) ?? '{}');
}

export function savedAccount(walletAddress) {
  return savedAccounts()[walletAddress];
}

function save(walletAddress, changes) {
  const accounts = savedAccounts();
  accounts[walletAddress] = { ...accounts[walletAddress], ...changes };
  localStorage.setItem(ACCOUNTS_KEY, JSON.stringify(accounts));
}

/**
 * Make a passkey, and a smart account that only this passkey controls. Never takes the place of
 * an account that this browser already has for the wallet: only here can its access be removed.
 */
export async function createAccount({ stellar, wallet, say }) {
  const existing = savedAccount(wallet.address);
  if (existing) {
    throw new Error(`This browser already has one for your wallet: ${shortAddress(existing.account)}.`);
  }
  if (!window.PublicKeyCredential) {
    throw new Error('This browser has no passkey support. Open the page in a current Chrome, Edge, Safari or Firefox.');
  }
  say('Preparing. Your browser will then ask you to create a passkey.');
  const kit = await openKit(stellar);
  const { contractId: account, credentialId, signedTransaction } = await inPlainWords(
    stellar, () => kit.createWallet('AI gateway', shortAddress(wallet.address)),
  );
  say('The passkey is ready. Waiting for Stellar to create the account.');
  const passphrase = stellar.config.network_passphrase;
  const [creation] = TransactionBuilder.fromXDR(signedTransaction, passphrase).operations;
  const { txHash, ledger } = await sendAsOwn(stellar, creation);
  // Before every change the kit looks at the transaction that created the account.
  await storage.update(credentialId, { creationTransactionHash: txHash, creationLedger: ledger });
  const faster = savedAccount(wallet.address);
  if (faster) {
    throw new PartlyDone(
      `Another tab of this browser was faster: your smart account is ${shortAddress(faster.account)}. The one made here is empty and will not be used.`,
    );
  }
  save(wallet.address, { account, credentialId, config: stellar.config });
  return txHash;
}

/** Let the gateway spend up to `units` in any 24 hours. Replaces any earlier budget. */
export async function grant({ stellar, wallet, units, days, token, say }) {
  const { config } = stellar;
  const kit = await connect(stellar, wallet);
  const validUntil = (await stellar.latestLedger()) + days * LEDGERS_PER_DAY;
  // Only the owner can add a rule, so this name proves to the gateway whose account it is.
  const { rule_name: name } = await call('/v1/permission/code', { token, body: {} });

  say('Approve the daily budget with your passkey, then wait for Stellar.');
  const added = await submit(stellar, kit, () => kit.rules.add(
    createCallContractContext(config.assets[0].contract),
    name,
    [gatewaySigner(config)],
    policies(kit, config, units),
    validUntil,
  ));
  const ruleId = scValToNative(added.returnValue).id;
  save(wallet.address, { ruleId, config });

  try {
    const { account } = savedAccount(wallet.address);
    await call('/v1/permission/link', { token, body: { account, rule_id: ruleId } });
  } catch (error) {
    const did = error instanceof GatewayUnreachable ? 'confirm' : 'accept'; // no answer, or a no
    throw new PartlyDone(
      `The budget is on Stellar, but the gateway did not ${did} it. ${error.message} Allow it again, or remove access.`,
    );
  }

  // Last, so that declining the first approval leaves the earlier budget as it was. And only now
  // can no lost budget arrive any more: ours has used up its sequence number.
  try {
    const earlierRules = await gatewayRules(stellar, kit, [OWNER_RULE, ruleId]);
    if (earlierRules.length > 0) say('The new budget works. Approve once more to remove the earlier one.');
    for (const { id } of earlierRules) await removeRule(stellar, kit, id);
  } catch (error) {
    throw new PartlyDone(
      `The new budget works, but the earlier one may still be open too. ${error.message} To close it, allow the budget again, or remove access.`,
    );
  }
  return added.txHash;
}

/**
 * Takes effect on Stellar. The gateway is not asked and need not be running. Returns what was
 * done. "Cancelled" is said only if a rule was there and is gone now.
 */
export async function cancel({ stellar, wallet, say }) {
  const saved = savedAccount(wallet.address);
  if (!saved) {
    return { result: 'There was nothing to remove: this browser has no smart account for your wallet.' };
  }
  if (!(await storage.get(saved.credentialId))) {
    return { result: `Not cancelled. ${PASSKEY_FORGOTTEN}`, problem: true }; // trying again is no use
  }
  const kit = await connect(stellar, wallet);
  const waiting = () => say(
    'An earlier step may still reach Stellar and give the gateway access. The page waits until it has arrived or no longer can. This can take up to three minutes.',
  );
  let txHash;
  let rules;
  // A budget whose confirmation we never saw may still arrive. If it came before our removal, we
  // see it when we look again. After our removal it cannot come: the same key pays for both, so
  // they have the same sequence number, and only one of them can enter the ledger. So we wait
  // only if there was nothing to remove.
  do {
    rules = await gatewayRules(stellar, kit);
    for (const { id } of rules) {
      say('Approve with your passkey to remove the gateway’s access, then wait for Stellar.');
      try {
        ({ txHash } = await removeRule(stellar, kit, id));
      } catch (error) {
        // An earlier removal may have arrived in the meantime. Then the rule is gone already.
        if (await inPlainWords(stellar, () => readRule(kit, id))) throw error;
      }
    }
  } while (rules.length > 0 || await stellar.settle(feeAddress(), waiting));
  save(wallet.address, { ruleId: null });
  if (!txHash) {
    return { result: 'There was nothing to remove: the gateway has no access to this smart account.' };
  }
  return { result: 'Cancelled. The gateway can take nothing more from this smart account.', txHash };
}

/** The address whose transactions change the permission. */
export function feeAddress() {
  return savedKey(FEE_KEY).publicKey();
}

/**
 * Is a budget of the gateway open on this account that `session.usage`, the gateway's answer,
 * leaves out? The gateway knows only the rule it is linked to. If a step of ours can still
 * arrive, this waits for it first.
 */
export async function hasOtherBudget({ stellar, session }) {
  await stellar.waitForLast(feeAddress());
  const rules = await gatewayRules(stellar, await connect(stellar, session.wallet));
  const ledger = await stellar.latestLedger();
  const open = rules.filter((rule) => rule.valid_until >= ledger); // expired rules can still be read
  const { payer, expires_ledger: linkedUntil } = session.usage;
  const isLinked = payer === savedAccount(session.wallet.address).account && linkedUntil >= ledger;
  return open.length > (isLinked ? 1 : 0);
}

function removeRule(stellar, kit, id) {
  return submit(stellar, kit, () => kit.rules.remove(id));
}

/**
 * The rules that name the gateway's key, except those we know already. Read from
 * Stellar rather than from this browser, so a rule whose confirmation we never saw is found too.
 */
async function gatewayRules(stellar, kit, known = [OWNER_RULE]) {
  const gateway = gatewaySigner(stellar.config);
  return inPlainWords(stellar, async () => {
    const count = await kit.rules.count();
    const found = [];
    let seen = known.length;
    for (let id = 0; seen < count && id <= LARGEST_RULE_ID; id += 1) {
      const rule = known.includes(id) ? null : await readRule(kit, id);
      if (rule) seen += 1;
      if (rule?.signers.some((signer) => signersEqual(signer, gateway))) found.push(rule);
    }
    // Never say that there is no rule when we have not seen them all.
    if (seen < count) throw new Error('not every rule of this smart account was found.');
    return found;
  });
}

async function readRule(kit, id) {
  try {
    return (await kit.rules.get(id)).result;
  } catch (error) {
    if (decodeContractError(error)?.contractCode === RULE_NOT_FOUND) return null;
    throw error;
  }
}

function gatewaySigner(config) {
  const key = Keypair.fromPublicKey(config.gateway_address).rawPublicKey();
  return createEd25519Signer(config.ed25519_verifier, key);
}

/** What Stellar checks on every payment: the daily budget, and that only we are paid. */
function policies(kit, config, units) {
  const budget = createSpendingLimitParams(units, LEDGERS_PER_DAY);
  const recipients = [Address.fromString(config.receiver_address)];
  return new Map([
    [config.spending_limit_policy, kit.convertPolicyParams('spending_limit', budget)],
    [config.recipient_policy, nativeToScVal({ recipients }, { type: { recipients: ['symbol'] } })],
  ]);
}

/** Ask for the passkey, send the change, and wait until it is on the ledger. */
async function submit(stellar, kit, buildChange) {
  const signed = await inPlainWords(stellar, async () => (
    kit.signAdmin(await buildChange(), { resolveContextRuleIds: () => [OWNER_RULE] })
  ));
  return sendAsOwn(stellar, signed.built.operations[0]);
}

/**
 * Put an operation of the kit into a transaction of ours. The kit's own offers only the minimum
 * fee and is sent once. The passkey signs what is done, not the transaction around it.
 */
function sendAsOwn(stellar, { func, auth }) {
  const operation = Operation.invokeHostFunction({ func, auth });
  return stellar.send(keyWallet(savedKey(FEE_KEY)), operation, { isContractCall: true });
}

async function connect(stellar, wallet) {
  const saved = savedAccount(wallet.address);
  if (!saved) throw new Error('This browser has no smart account for your wallet. Create one first.');
  const { account: contractId, credentialId } = saved;
  if (!(await storage.get(credentialId))) throw new Error(PASSKEY_FORGOTTEN);
  const kit = await openKit(stellar);
  // While connecting, the kit makes one more server for itself. This step only asks, so it is
  // repeated as a whole. The kit changes the account's rules through the server it keeps.
  const connecting = () => kit.connectWallet({ contractId, credentialId });
  await inPlainWords(stellar, () => patiently(connecting));
  patient(kit.wallet.options.server);
  return kit;
}

/** The kit with our settings. Like the rest of the page, it asks again while Stellar is busy. */
async function openKit(stellar) {
  const { config } = stellar;
  const kit = new SmartAccountKit({
    rpcUrl: config.rpc_url,
    networkPassphrase: config.network_passphrase,
    accountWasmHash: config.account_wasm_hash,
    webauthnVerifierAddress: config.webauthn_verifier,
    ed25519VerifierAddress: config.ed25519_verifier,
    deployerSecret: await feePayer(stellar),
    storage,
    // Whoever sees the passkey's approval could use it in a transaction of their own. The kit's
    // default is an hour. After "Remove access" has waited, nothing we signed may still work.
    signatureExpirationLedgers: APPROVAL_LEDGERS,
    indexerUrl: false, // we know our accounts, so no other company's service is needed
  });
  patient(kit.rpc);
  // For a new account too the kit makes a server of its own, so that step is repeated as a whole.
  const build = kit.buildDeployTransaction.bind(kit);
  kit.buildDeployTransaction = (...request) => patiently(() => build(...request));
  return kit;
}

/**
 * A throwaway key that pays network fees with free test XLM. It has no power over the account.
 * It is kept, because the account's address was made from it.
 */
async function feePayer(stellar) {
  const key = savedKey(FEE_KEY);
  if (!(await stellar.accountExists(key.publicKey()))) {
    await stellar.createTestAccount(key.publicKey());
  }
  return key.secret();
}

/** The kit's errors are written for programmers. Say what happened and what to do next. */
async function inPlainWords(stellar, work) {
  try {
    return await work();
  } catch (error) {
    if ([error.name, error.cause?.name].includes('NotAllowedError')) {
      throw new Error('The passkey request was cancelled or timed out. Try again when you are ready.');
    }
    const refusal = decodeContractError(error);
    if (refusal) throw new Error(`Stellar refused: ${refusal.message}`);
    // The kit says "not found" also when Stellar cannot be reached. Then this line says so.
    await stellar.latestLedger();
    throw plainError(error);
  }
}
