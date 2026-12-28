// The page core: sign in, ask, prices and usage. It does not know how payment works. Granting
// and cancelling sit in permission/, chosen by the payment method the gateway reports.
import { GatewayUnreachable, call } from './gateway.js';
import * as allowance from './permission/allowance.js';
import { PartlyDone, Stellar, formatUnits, parseUnits, shortAddress } from './stellar.js';
import { connectVarial, throwawayWallet, varialWallet } from './wallets.js';

const PERMISSION_MODULES = {
  allowance: async () => allowance,
  // Fetched only when needed, because it brings the large smart-account-kit with it.
  smart_account: () => import('./permission/smartAccount.js'),
};
const REFRESH_MS = 5000;
const SESSION_KEY = 'gateway-session';
const EXPLORER = 'https://stellar.expert/explorer/testnet';

const $ = (id) => document.getElementById(id);

let config;
let stellar;
let permission;
let session = null; // { wallet, token, usage }, where usage is the gateway's last answer
let refreshProblem; // what refresh() last said in the notice

function notify(message, { problem = false, txHash, more } = {}) {
  const notice = $('notice');
  notice.hidden = false;
  notice.classList.toggle('problem', problem);
  notice.textContent = message;
  if (txHash) more = link(`${EXPLORER}/tx/${txHash}`, 'View the transaction');
  if (more) notice.append(' ', more);
}

function link(href, text) {
  const anchor = document.createElement('a');
  Object.assign(anchor, { href, textContent: text, target: '_blank', rel: 'noreferrer' });
  return anchor;
}

/** Say first that nothing was done. Not if something changed on Stellar, or may still change. */
function nothingDone(sentence, error) {
  return error instanceof PartlyDone ? error : new Error(`${sentence} ${error.message}`);
}

/** Run a button's action with the button disabled, and show any problem in plain words. */
function onAction(id, event, action) {
  $(id).addEventListener(event, async (occurred) => {
    occurred.preventDefault();
    const button = occurred.submitter ?? occurred.currentTarget;
    button.disabled = true;
    try {
      await action();
    } catch (error) {
      notify(error.message, { problem: true });
    } finally {
      button.disabled = false;
    }
    await refresh();
  });
}

// Signing in

async function signIn(wallet) {
  const { network_passphrase: network } = config;
  const challenge = await call('/auth/challenge', { body: { address: wallet.address } });
  const signature = await wallet.signMessage(challenge.message, network);
  const { token } = await call('/auth/token', {
    body: { challenge_id: challenge.challenge_id, signature },
  });
  // Kept for this browser tab only, so a reload does not need another signature.
  sessionStorage.setItem(
    SESSION_KEY, JSON.stringify({ kind: wallet.kind, address: wallet.address, token }),
  );
  startSession({ wallet, token });
}

function restoreSession() {
  const saved = JSON.parse(sessionStorage.getItem(SESSION_KEY) ?? 'null');
  if (!saved) return;
  const wallet = saved.kind === 'throwaway' ? throwawayWallet() : varialWallet(saved.address);
  startSession({ wallet, token: saved.token });
}

function startSession(newSession) {
  session = newSession;
  $('address').textContent = session.wallet.address;
  $('snippet').textContent = [
    'from openai import OpenAI',
    '',
    `client = OpenAI(base_url="${location.origin}/v1", api_key="sgw_...")`,
  ].join('\n');
  $('connect').hidden = true;
  $('signed-in').hidden = false;
  showSmartAccount();
}

function signOut() {
  sessionStorage.removeItem(SESSION_KEY);
  session = null;
  $('records').replaceChildren();
  $('balance').textContent = '…';
  $('cap').textContent = '…';
  $('answer').hidden = true;
  $('linked-elsewhere').hidden = true;
  $('connect').hidden = false;
  $('signed-in').hidden = true;
}

/** Demo mode only: create the account, allow it to hold the test dollar, and fund it. */
async function getTestFunds(wallet) {
  notify('Preparing the test wallet. This takes about 15 seconds.');
  if (!(await stellar.accountExists(wallet.address))) await stellar.createTestAccount(wallet.address);
  if (!(await stellar.canHoldAsset(wallet.address))) await stellar.addTrustline(wallet);
  const { tx_hash: txHash } = await call('/demo/fund', { body: { address: wallet.address } });
  notify('Added 5 test dollars.', { txHash });
}

// The smart account (Layer 2 only)

function usesSmartAccount() {
  return config.payment_method === 'smart_account';
}

function savedAccount() {
  return usesSmartAccount() ? permission.savedAccount(session.wallet.address) : undefined;
}

function askForLocalhost() {
  const address = `http://localhost:${location.port}`;
  notify('Passkeys need an address with a name, not a number. Open this page here instead:', {
    problem: true, more: link(address, address),
  });
}

function showSmartAccount() {
  const saved = savedAccount();
  $('no-account').hidden = Boolean(saved);
  $('has-account').hidden = !saved;
  if (saved) showAddress('account-address', saved.account);
}

/** Not if it is there already: somebody may be selecting it to copy it. */
function showAddress(id, account) {
  if ($(id).textContent === account) return;
  $(id).replaceChildren(link(`${EXPLORER}/contract/${account}`, account));
}

/** Is the gateway linked to a smart account that this browser does not have? */
function isElsewhere({ address, payer }) {
  return payer !== address && payer !== savedAccount()?.account;
}

/** A sentence for the user if the gateway can take money from such an account. */
function accessElsewhere() {
  const usage = session?.usage; // no session: the gateway is gone, so we cannot know
  // No expiry: its access was removed.
  if (!usage?.expires_ledger || !isElsewhere(usage)) return '';
  return ` The gateway still has access to your other smart account, ${shortAddress(usage.payer)}. Only the browser that made it can remove that access.`;
}

/** Without the gateway, its access can still be removed for accounts made in this browser. */
async function offerRemoval(error) {
  permission = await PERMISSION_MODULES.smart_account();
  listSavedAccounts();
  if ($('saved-accounts').length === 0) {
    if (location.hostname === '127.0.0.1') return askForLocalhost();
    throw error;
  }
  showTextsFor('smart_account');
  $('gateway-gone').hidden = false;
}

function listSavedAccounts() {
  const saved = Object.entries(permission.savedAccounts());
  $('saved-accounts').replaceChildren(...saved.map(([wallet, { account, ruleId }]) => {
    const rule = ruleId ? `, rule ${ruleId}` : '';
    return new Option(`${shortAddress(account)} (wallet ${shortAddress(wallet)}${rule})`, wallet);
  }));
}

// Showing the account

async function refresh() {
  const current = session;
  if (!current) return;
  showSmartAccount(); // it may have been made in another tab
  try {
    const usage = await call('/v1/usage', { token: current.token });
    const saved = savedAccount();
    // The gateway tells us about the account it is linked to. If that is not the one we show,
    // ours has no budget, and its balance comes from Stellar.
    if (saved && usage.payer !== saved.account) {
      usage.balance = formatUnits(await stellar.balanceOf(saved.account));
      usage.cap_remaining = formatUnits(0n);
    }
    current.usage = usage;
    if (session === current) showUsage(usage);
  } catch (error) {
    if (session !== current) return;
    const account = document.querySelector('.account');
    const alreadySaid = account.classList.contains('stale');
    // Old numbers stay visible but faded, so they are not mistaken for current ones.
    account.classList.add('stale');
    if (error.status === 401) signOut();
    // Saying it again would cover the result of cancelling, which needs no gateway.
    else if (alreadySaid || stepFailed()) return;
    refreshProblem = error.message;
    notify(refreshProblem, { problem: true });
  }
}

/** Does the notice say why a step failed, and what to do now? Then it stays until the next step. */
function stepFailed() {
  const notice = $('notice');
  return !notice.hidden && notice.classList.contains('problem')
    && notice.textContent !== refreshProblem;
}

function showUsage(usage) {
  const account = document.querySelector('.account');
  if ($('notice').textContent === refreshProblem) $('notice').hidden = true;
  account.classList.remove('stale');
  $('balance').textContent = shortAmount(usage.balance);
  $('cap').textContent = shortAmount(usage.cap_remaining);
  $('linked-elsewhere').hidden = !isElsewhere(usage);
  if (isElsewhere(usage)) showAddress('linked-account', usage.payer);
  $('records').replaceChildren(...usage.records.map(usageRow));
  $('no-records').hidden = usage.records.length > 0;
}

/** Drop needless zeros but keep two decimals: "0.1000000" becomes "0.10". */
function shortAmount(amount) {
  return amount.replace(/(\.\d\d\d*?)0+$/, '$1');
}

function usageRow(record) {
  const row = document.createElement('tr');
  const cells = [
    new Date(record.created_at).toLocaleTimeString(),
    record.simulated ? `${record.model} (simulated)` : record.model,
    `${record.input_tokens} / ${record.output_tokens}`,
    record.ai_cost,
    record.network_fee,
    `${record.total} ${record.asset}`,
    paymentCell(record),
  ];
  for (const content of cells) {
    const cell = document.createElement('td');
    cell.append(content);
    row.append(cell);
  }
  return row;
}

function paymentCell(record) {
  if (record.state === 'failed') return 'no answer, not charged';
  const state = record.state === 'answered' || record.state === 'submitted' ? 'paying…' : record.state;
  return record.explorer_url ? link(record.explorer_url, state) : state;
}

async function showModels() {
  const { data } = await call('/v1/models');
  $('model').replaceChildren(...data.map((model) => {
    const price = `$${model.input_usd_per_million} in, $${model.output_usd_per_million} out per million tokens`;
    const label = model.owned_by.includes('simulated') ? `${model.id} (simulated)` : model.id;
    return new Option(`${label}: ${price}`, model.id);
  }));
}

// Buttons

onAction('connect-varial', 'click', async () => {
  await signIn(await connectVarial(config.network_passphrase));
  notify('Signed in.');
});

onAction('connect-throwaway', 'click', async () => {
  const wallet = throwawayWallet();
  // With a smart account the money goes there, and this wallet only signs in.
  if (!usesSmartAccount() && !(await stellar.canHoldAsset(wallet.address))) await getTestFunds(wallet);
  await signIn(wallet);
  const next = !usesSmartAccount() ? 'set a permission'
    : savedAccount() ? 'check your daily budget' : 'create a smart account';
  notify(`Signed in with a test wallet that lives in this browser. Next, ${next}.`);
});

onAction('get-funds', 'click', () => getTestFunds(session.wallet));
onAction('sign-out', 'click', async () => signOut());

onAction('create-account', 'click', async () => {
  try {
    const txHash = await permission.createAccount({ stellar, wallet: session.wallet, say: notify });
    showSmartAccount();
    notify('Your smart account is ready. Next, add money to it.', { txHash });
  } catch (error) {
    throw nothingDone('No smart account was created.', error);
  }
});

onAction('add-test-money', 'click', async () => {
  notify('Sending 5 test dollars to your smart account.');
  const { tx_hash: txHash } = await call('/demo/fund', { body: { address: savedAccount().account } });
  notify('Added 5 test dollars. Next, set a daily budget.', { txHash });
});

onAction('add-money', 'submit', async () => {
  const units = parseUnits($('add-amount').value);
  if (units === 0n) throw new Error('Enter an amount above zero.');
  notify('Waiting for your wallet and for Stellar.');
  const txHash = await stellar.transfer(session.wallet, savedAccount().account, units);
  notify('Moved to your smart account. Next, set a daily budget.', { txHash });
});

onAction('remove-access', 'submit', async () => {
  const address = $('saved-accounts').value;
  const { config: savedConfig } = permission.savedAccount(address);
  await removeAccess(new Stellar(savedConfig), { address });
  listSavedAccounts();
  $('saved-accounts').value = address;
});

onAction('grant', 'submit', async () => {
  // Read only once: the box can be changed while we wait.
  const amount = $('grant-amount').value.trim();
  const units = parseUnits(amount);
  if (units === 0n) throw new Error(`Enter an amount above zero, or use ${$('cancel').innerText.trim()}.`);
  const elsewhere = accessElsewhere(); // before this budget takes its place at the gateway
  notify('Waiting for your wallet and for Stellar.');
  try {
    const txHash = await permission.grant({
      stellar,
      wallet: session.wallet,
      units,
      days: Number($('grant-days').value),
      token: session.token,
      say: notify,
    });
    const period = usesSmartAccount() ? ' in any 24 hours' : '';
    notify(`Allowed up to ${shortAmount(amount)}${period}.${elsewhere}`, { txHash });
  } catch (error) {
    throw nothingDone('Nothing was granted.', error);
  }
});

onAction('cancel', 'click', () => removeAccess(stellar, session.wallet));

async function removeAccess(network, wallet) {
  notify('Waiting for your wallet and for Stellar.');
  try {
    const { result, ...details } = await permission.cancel({ stellar: network, wallet, say: notify });
    notify(`${result}${accessElsewhere()}`, details);
  } catch (error) {
    throw nothingDone('Not cancelled. Try again.', error);
  }
}

onAction('ask', 'submit', async () => {
  notify('Waiting for the answer.');
  const reply = await call('/v1/chat/completions', {
    token: session.token,
    body: {
      model: $('model').value,
      messages: [{ role: 'user', content: $('question').value }],
    },
  });
  $('notice').hidden = true;
  // textContent, never innerHTML: a model's answer must not be able to run code here.
  $('answer').textContent = reply.choices[0].message.content;
  $('answer').hidden = false;
});

onAction('copy-token', 'click', async () => {
  await navigator.clipboard.writeText(session.token);
  notify('Copied. Treat it like a password: it can spend up to your cap.');
});

function showTextsFor(method) {
  for (const element of document.querySelectorAll('[data-method]')) {
    element.hidden = element.dataset.method !== method;
  }
}

async function start() {
  try {
    config = await call('/config');
  } catch (error) {
    if (error instanceof GatewayUnreachable) return offerRemoval(error);
    throw error;
  }
  showTextsFor(config.payment_method);
  if (usesSmartAccount() && location.hostname === '127.0.0.1') return askForLocalhost();
  stellar = new Stellar(config);
  permission = await PERMISSION_MODULES[config.payment_method]();
  $('signed-in').classList.toggle('steps', usesSmartAccount());
  $('connect-throwaway').hidden = !config.demo_mode;
  $('get-funds').hidden = !config.demo_mode || usesSmartAccount();
  $('add-test-money').hidden = !config.demo_mode;
  $('add-money').hidden = config.demo_mode;
  for (const label of document.querySelectorAll('.asset')) label.textContent = config.assets[0].code;
  await showModels();
  $('connect').hidden = false;
  restoreSession();
  await refresh();
  setInterval(refresh, REFRESH_MS);
}

start().catch((error) => notify(error.message, { problem: true }));
