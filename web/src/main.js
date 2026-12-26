// The page core: sign in, ask, prices and usage. It does not know how payment works. Granting
// and cancelling sit in permission/, chosen by the payment method the gateway reports.
import { call } from './gateway.js';
import * as allowance from './permission/allowance.js';
import { Stellar, parseUnits } from './stellar.js';
import { connectVarial, throwawayWallet, varialWallet } from './wallets.js';

const PERMISSION_MODULES = { allowance };
const REFRESH_MS = 5000;
const SESSION_KEY = 'gateway-session';
const EXPLORER = 'https://stellar.expert/explorer/testnet/tx/';

const $ = (id) => document.getElementById(id);

let config;
let stellar;
let permission;
let session = null; // { wallet, token }

function notify(message, { problem = false, txHash } = {}) {
  const notice = $('notice');
  notice.hidden = false;
  notice.classList.toggle('problem', problem);
  notice.textContent = message;
  if (txHash) notice.append(' ', link(EXPLORER + txHash, 'View the transaction'));
}

function link(href, text) {
  const anchor = document.createElement('a');
  Object.assign(anchor, { href, textContent: text, target: '_blank', rel: 'noreferrer' });
  return anchor;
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
}

function signOut() {
  sessionStorage.removeItem(SESSION_KEY);
  session = null;
  $('records').replaceChildren();
  $('balance').textContent = '…';
  $('cap').textContent = '…';
  $('answer').hidden = true;
  $('connect').hidden = false;
  $('signed-in').hidden = true;
}

/** Demo mode only: create the account, allow it to hold the test dollar, and fund it. */
async function getTestFunds(wallet) {
  notify('Preparing the test wallet. This takes about 15 seconds.');
  if (!(await stellar.accountExists(wallet.address))) {
    const reply = await fetch(`${config.friendbot_url}?addr=${wallet.address}`);
    if (!reply.ok) throw new Error('Friendbot, which gives out test XLM, did not answer. Try again.');
  }
  if (!(await stellar.canHoldAsset(wallet.address))) await stellar.addTrustline(wallet);
  const { tx_hash: txHash } = await call('/demo/fund', { body: { address: wallet.address } });
  notify('Added 5 test dollars.', { txHash });
}

// Showing the account

async function refresh() {
  const current = session;
  if (!current) return;
  try {
    const usage = await call('/v1/usage', { token: current.token });
    if (session === current) showUsage(usage);
  } catch (error) {
    if (session !== current) return;
    // Old numbers stay visible but faded, so they are not mistaken for current ones.
    document.querySelector('.account').classList.add('stale');
    if (error.status === 401) signOut();
    notify(error.message, { problem: true });
  }
}

function showUsage(usage) {
  const account = document.querySelector('.account');
  if (account.classList.contains('stale')) $('notice').hidden = true;
  account.classList.remove('stale');
  $('balance').textContent = shortAmount(usage.balance);
  $('cap').textContent = shortAmount(usage.cap_remaining);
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
  if (!(await stellar.canHoldAsset(wallet.address))) await getTestFunds(wallet);
  await signIn(wallet);
  notify('Signed in with a test wallet that lives in this browser. Next, set a permission.');
});

onAction('get-funds', 'click', () => getTestFunds(session.wallet));
onAction('sign-out', 'click', async () => signOut());

onAction('grant', 'submit', async () => {
  const units = parseUnits($('grant-amount').value);
  if (units === 0n) throw new Error('Enter an amount above zero, or use Cancel permission.');
  notify('Waiting for your wallet and for Stellar.');
  try {
    const txHash = await permission.grant({
      stellar, wallet: session.wallet, units, days: Number($('grant-days').value),
    });
    notify(`Allowed up to ${shortAmount($('grant-amount').value)}.`, { txHash });
  } catch (error) {
    throw new Error(`Nothing was granted. ${error.message}`);
  }
});

onAction('cancel', 'click', async () => {
  notify('Waiting for your wallet and for Stellar.');
  try {
    const txHash = await permission.cancel({ stellar, wallet: session.wallet });
    notify('Cancelled. The gateway can take nothing more.', { txHash });
  } catch (error) {
    throw new Error(`Not cancelled. Try again. ${error.message}`);
  }
});

onAction('ask', 'submit', async () => {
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

async function start() {
  config = await call('/config');
  stellar = new Stellar(config);
  permission = PERMISSION_MODULES[config.payment_method];
  $('connect-throwaway').hidden = !config.demo_mode;
  $('get-funds').hidden = !config.demo_mode;
  for (const label of document.querySelectorAll('.asset')) label.textContent = config.assets[0].code;
  await showModels();
  $('connect').hidden = false;
  restoreSession();
  await refresh();
  setInterval(refresh, REFRESH_MS);
}

start().catch((error) => notify(error.message, { problem: true }));
