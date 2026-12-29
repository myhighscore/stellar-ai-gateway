// The page core: sign in, ask, prices and usage. It does not know how payment works. Granting
// and cancelling sit in permission/, chosen by the payment method the gateway reports.
import { GatewayUnreachable, call } from './gateway.js';
import * as allowance from './permission/allowance.js';
import {
  PartlyDone, Stellar, formatUnits, parseUnits, shortAddress, unconfirmed,
} from './stellar.js';
import { connectVarial, throwawayWallet, varialWallet } from './wallets.js';

const PERMISSION_MODULES = {
  allowance: async () => allowance,
  // Fetched only when needed, because it brings the large smart-account-kit with it.
  smart_account: () => import('./permission/smartAccount.js'),
};
const REFRESH_MS = 5000;
const SESSION_KEY = 'gateway-session';
const SIGNED_OUT_KEY = 'why-signed-out'; // a sentence that the page shows after a reload
const EXPLORER = 'https://stellar.expert/explorer/testnet';
const DEFAULT_CAP = '0.10';
// The assets that have a market price: the cap that the page offers first, and what to know.
const PRICED_ASSETS = {
  EURC: {
    cap: DEFAULT_CAP,
    note: 'To pay in EURC, the wallet needs a trustline for EURC and some testnet EURC.',
  },
  XLM: {
    cap: '1.00', // the network fee of one answer alone can be 0.1 XLM
    note: 'This balance is what you can spend. Stellar keeps some XLM locked in every account, and that part is left out.',
  },
};

const $ = (id) => document.getElementById(id);

let config;
let asset; // the entry of config.assets that the user pays in
let stellar; // works on that asset
let permission;
let session = null; // { wallet, token, usage }, where usage is the gateway's last answer
let looks = 0; // how often we looked for another budget. Only the last look counts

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
function nothingDone(sentence, error, wallet) {
  if (error instanceof PartlyDone) return error;
  if (!unconfirmed(permission.feeAddress(wallet))) return new Error(`${sentence} ${error.message}`);
  return new Error(
    `This step was not done. ${error.message} But an earlier step is not confirmed. It may have gone through, or still do so. Wait three minutes, and then look at the numbers on this page.`,
  );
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
    await lookForOtherBudget();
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
  showSnippet();
  $('connect').hidden = true;
  $('signed-in').hidden = false;
  showSmartAccount();
}

/** The code pays in the asset that the page shows. Without the header, the gateway takes dollars. */
function showSnippet() {
  const address = `base_url="${location.origin}/v1"`;
  const client = isDollar()
    ? [`client = OpenAI(${address}, api_key="sgw_...")  # your token`]
    : [
      'client = OpenAI(',
      `    ${address},`,
      '    api_key="sgw_...",  # your token',
      `    default_headers={"X-Payment-Asset": "${asset.code}"},`,
      ')',
    ];
  $('snippet').textContent = [
    'from openai import OpenAI',
    '',
    ...client,
    'reply = client.chat.completions.create(',
    `    model="${$('model').value}",`,
    '    messages=[{"role": "user", "content": "Hello"}],',
    ')',
    'print(reply.choices[0].message.content)',
  ].join('\n');
}

/** Load the page again, so that the next wallet sees nothing of this one, also no late result. */
function signOut(reason = '') {
  sessionStorage.removeItem(SESSION_KEY);
  sessionStorage.setItem(SIGNED_OUT_KEY, reason);
  session = null;
  location.reload();
}

function sayWhySignedOut() {
  const reason = sessionStorage.getItem(SIGNED_OUT_KEY);
  sessionStorage.removeItem(SIGNED_OUT_KEY);
  if (reason) notify(reason, { problem: true });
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
  return ` The gateway still has access to your other smart account, ${shortAddress(usage.payer)}. Only the browser that made it can remove that access. It also ends by itself, after the days that were chosen.`;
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
    const usage = await call(`/v1/usage?asset=${asset.code}`, { token: current.token });
    if (usage.asset !== asset.code) return; // another asset was chosen while we waited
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
    if (error.status === 401) return signOut(error.message);
    // Old numbers stay visible but faded, so they are not mistaken for current ones.
    document.querySelector('.account').classList.add('stale');
    // Beside the numbers, not in the notice: there it would cover the result of a step.
    $('refresh-problem').textContent = error.message;
    $('refresh-problem').hidden = false;
  }
}

/**
 * Say if the gateway has a budget on our account that the number on the page leaves out, such as
 * one that arrived after a reload. This asks Stellar several times, so only after a step.
 */
async function lookForOtherBudget() {
  if (!session?.usage || !savedAccount()) return;
  looks += 1;
  const thisLook = looks;
  try {
    const found = await permission.hasOtherBudget({ stellar, session });
    if (thisLook === looks) $('other-budget').hidden = !found;
  } catch {
    // Not a problem of the user's step. What we knew before stays, and the next step looks again.
  }
}

function showUsage(usage) {
  document.querySelector('.account').classList.remove('stale');
  $('refresh-problem').hidden = true;
  $('balance').textContent = shortAmount(usage.balance);
  $('cap').textContent = shortAmount(usage.cap_remaining);
  $('linked-elsewhere').hidden = !isElsewhere(usage);
  if (isElsewhere(usage)) showAddress('linked-account', usage.payer);
  // "In the next step" is true only as long as this smart account has no budget.
  $('before-budget').hidden = Boolean(usage.expires_ledger) && !isElsewhere(usage);
  showWaiting(usage);
  $('records').replaceChildren(...usage.records.map(usageRow));
  $('no-records').hidden = usage.records.length > 0;
}

/** Does this answer wait for a payment that takes several? With one each, it is being paid. */
function waits(record) {
  return config.answers_per_payment > 1 && record.state === 'answered';
}

/** How many answers wait in the chosen asset, and the sum of their AI costs. */
function showWaiting({ asset: code, waiting, records }) {
  const count = records.filter((record) => waits(record) && record.asset === code).length;
  $('waiting').hidden = count === 0;
  const answers = count === 1 ? '1 answer waits' : `${count} answers wait`;
  $('waiting').textContent = `${answers} to be paid together: ${waiting} ${code} plus one network fee`;
}

/** Drop needless zeros but keep two decimals: "0.1000000" becomes "0.10". */
function shortAmount(amount) {
  return amount.replace(/(\.\d\d\d*?)0+$/, '$1');
}

/** Rows are newest first. Of one payment for several answers, the newest row has the fee. */
function usageRow(record, index, records) {
  const newest = records.findIndex(({ tx_hash: hash }) => hash === record.tx_hash);
  const feeIsAbove = Boolean(record.tx_hash) && newest < index;
  const row = document.createElement('tr');
  const cells = [
    new Date(record.created_at).toLocaleTimeString(),
    record.simulated ? `${record.model} (simulated)` : record.model,
    `${record.input_tokens} / ${record.output_tokens}`,
    record.ai_cost,
    feeIsAbove ? 'paid with the fee above' : record.network_fee,
    totalCell(record),
    paymentCell(record),
  ];
  for (const content of cells) {
    const cell = document.createElement('td');
    cell.append(content);
    row.append(cell);
  }
  return row;
}

/** The total with its asset. Under it, the prices it was worked out with (FR-19). */
function totalCell(record) {
  const total = `${record.total} ${record.asset}`;
  if (!(record.asset in PRICED_ASSETS)) return total;
  const prices = [`1 ${record.asset} = $${shortPrice(record.asset_usd)}`];
  // The network fee is paid in XLM, so a row in EURC needs that price too.
  if (record.asset !== 'XLM') prices.push(`1 XLM = $${shortPrice(record.xlm_usd)} for the fee`);
  const line = document.createElement('small');
  const published = new Date(record.rate_time).toLocaleTimeString();
  line.textContent = `${prices.join(', ')}, published at ${published}`;
  const cell = document.createDocumentFragment();
  cell.append(total, line);
  return cell;
}

/** Cut a price to six decimals: the gateway sends fourteen. */
function shortPrice(price) {
  return price.replace(/(\.\d{6})\d+$/, '$1');
}

function paymentCell(record) {
  if (record.state === 'failed') return 'no answer, not charged';
  const paying = record.state === 'answered' || record.state === 'submitted';
  const state = waits(record) ? 'waits' : paying ? 'paying…' : record.state;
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

// The asset to pay in

function isDollar() {
  return asset === config.assets[0];
}

/** The balance, the cap, the permission and the next question are all in the chosen asset. */
async function chooseAsset() {
  asset = config.assets.find(({ code }) => code === $('pay-in').value);
  stellar = new Stellar(config, asset);
  const { cap = DEFAULT_CAP, note = '' } = PRICED_ASSETS[asset.code] ?? {};
  for (const label of document.querySelectorAll('.asset')) label.textContent = asset.code;
  // The numbers of the asset before must not stand beside the new name.
  for (const id of ['balance', 'cap']) $(id).textContent = '…';
  $('waiting').hidden = true;
  clearAnswer(); // it was paid in the asset before
  $('grant-amount').value = cap;
  $('asset-note').textContent = note;
  $('asset-note').hidden = !note;
  $('get-funds').hidden = !config.demo_mode || usesSmartAccount() || !isDollar();
  if (session) showSnippet();
  await offerTrustline();
}

/** EURC needs a trustline, and XLM none. For the dollar, "Get 5 test dollars" adds it. */
async function offerTrustline() {
  $('add-trustline').hidden = true;
  if (!session || isDollar() || !asset.issuer) return;
  $('add-trustline').hidden = await stellar.canHoldAsset(session.wallet.address);
}

/** The other assets in which the gateway may still take something from this wallet. */
async function openPermissions(cancelled, address) {
  const open = [];
  for (const other of config.assets.filter(({ code }) => code !== cancelled)) {
    // Asked on Stellar, not at the gateway: a cancel works without the gateway too.
    if ((await new Stellar(config, other).allowanceOf(address)) > 0n) open.push(other.code);
  }
  return open;
}

/**
 * With several assets, a cancel ends the permission in one of them. So `result`, which says that
 * the gateway can take nothing more, is shown only if Stellar says so for the other assets too.
 */
async function sayCancelled(result, cancelled, address) {
  if (!config || config.assets.length === 1) return result; // no config: the gateway is gone
  const oneClosed = `Cancelled. The gateway can take no more ${cancelled} from this wallet.`;
  let open;
  try {
    open = await openPermissions(cancelled, address);
  } catch {
    return oneClosed; // Stellar gave no answer about the others, so we say nothing about them
  }
  if (open.length === 0) return result;
  return `${oneClosed} The permission in ${open.join(' and in ')} stays open. To end it, choose that asset and cancel again.`;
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

onAction('pay-in', 'change', chooseAsset);
onAction('get-funds', 'click', () => getTestFunds(session.wallet));
onAction('add-trustline', 'click', async () => {
  const { code } = asset; // read only once: another asset can be chosen while we wait
  notify('Waiting for your wallet and for Stellar.');
  await stellar.addTrustline(session.wallet);
  notify(`This wallet can now hold ${code}.`);
  await offerTrustline();
});
onAction('sign-out', 'click', async () => signOut());

// What the notice says is about the account that was chosen before.
$('saved-accounts').addEventListener('change', () => { $('notice').hidden = true; });

onAction('create-account', 'click', async () => {
  try {
    const txHash = await permission.createAccount({ stellar, wallet: session.wallet, say: notify });
    showSmartAccount();
    notify('Your smart account is ready. Next, add money to it.', { txHash });
  } catch (error) {
    throw nothingDone('No smart account was created.', error, session.wallet);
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
  const { code } = asset;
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
    $('other-budget').hidden = true; // the new budget took the place of all others
    const period = usesSmartAccount() ? ' in any 24 hours' : '';
    notify(`Allowed up to ${shortAmount(amount)} ${code}${period}.${elsewhere}`, { txHash });
  } catch (error) {
    throw nothingDone('Nothing was granted.', error, session.wallet);
  }
});

onAction('cancel', 'click', () => removeAccess(stellar, session.wallet));

async function removeAccess(network, wallet) {
  const cancelled = asset?.code; // read only once: another asset can be chosen while we wait
  clearAnswer();
  notify('Waiting for your wallet and for Stellar.');
  try {
    const { result, ...details } = await permission.cancel({ stellar: network, wallet, say: notify });
    if (!details.problem) $('other-budget').hidden = true; // it found and removed them all
    const said = await sayCancelled(result, cancelled, wallet.address);
    notify(`${said}${accessElsewhere()}`, details);
  } catch (error) {
    throw nothingDone('Not cancelled. Try again.', error, wallet);
  }
}

/**
 * The answer to the question before must not stand under a refusal of the next one, beside
 * another asset, or under the notice that the permission has ended.
 */
function clearAnswer() {
  $('answer').hidden = true;
  $('answer').textContent = '';
}

onAction('ask', 'submit', async () => {
  const waiting = 'Waiting for the answer.';
  clearAnswer();
  notify(waiting);
  const reply = await call('/v1/chat/completions', {
    token: session.token,
    asset: asset.code,
    body: {
      model: $('model').value,
      messages: [{ role: 'user', content: $('question').value }],
    },
  });
  if ($('notice').textContent === waiting) $('notice').hidden = true; // not another step's result
  // textContent, never innerHTML: a model's answer must not be able to run code here.
  $('answer').textContent = reply.choices[0].message.content;
  $('answer').hidden = false;
});

onAction('copy-token', 'click', async () => {
  await navigator.clipboard.writeText(session.token);
  notify('Copied. Treat it like a password: it can spend up to each cap that you allowed.');
});

function showTextsFor(method) {
  for (const element of document.querySelectorAll('[data-method]')) {
    element.hidden = element.dataset.method !== method;
  }
}

async function start() {
  sayWhySignedOut();
  try {
    config = await call('/config');
  } catch (error) {
    if (error instanceof GatewayUnreachable) return offerRemoval(error);
    throw error;
  }
  showTextsFor(config.payment_method);
  if (usesSmartAccount() && location.hostname === '127.0.0.1') return askForLocalhost();
  permission = await PERMISSION_MODULES[config.payment_method]();
  $('pay-in').replaceChildren(...config.assets.map(({ code }) => new Option(code)));
  $('pay-in-label').hidden = config.assets.length === 1;
  $('per-asset').hidden = config.assets.length === 1;
  await chooseAsset();
  $('signed-in').classList.toggle('steps', usesSmartAccount());
  $('connect-throwaway').hidden = !config.demo_mode;
  $('add-test-money').hidden = !config.demo_mode;
  $('add-money').hidden = config.demo_mode;
  await showModels();
  $('connect').hidden = false;
  restoreSession();
  await refresh();
  setInterval(refresh, REFRESH_MS);
  await lookForOtherBudget();
}

start().catch((error) => notify(error.message, { problem: true }));
