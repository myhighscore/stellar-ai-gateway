// What the browser tests in page.mjs do again and again: use the page, and ask Stellar.
import { contract, rpc, scValToNative, TransactionBuilder } from '@stellar/stellar-sdk';
import { chromium } from 'playwright-core';
import { patiently } from '../../web/src/stellar.js';

export const PAGE = process.env.PAGE ?? 'http://localhost:8000';
export const EXPLORER = 'https://stellar.expert/explorer/testnet';
const { CHROME, CHROME_FLAGS = '' } = process.env;

const answer = await fetch(`${PAGE}/config`).catch(() => null);
if (!answer) {
  console.log(`Nothing answers at ${PAGE}. Start the gateway first, as page.mjs describes.`);
  process.exit(1);
}
export const config = await answer.json();
const network = { rpcUrl: config.rpc_url, networkPassphrase: config.network_passphrase };
const server = new rpc.Server(config.rpc_url);
export const browser = await chromium.launch({
  ...(CHROME ? { executablePath: CHROME } : { channel: 'chrome' }),
  args: CHROME_FLAGS.split(' ').filter(Boolean),
});
let failures = 0;

export function check(condition, message) {
  if (!condition) throw new Error(message);
}

/** Run one test case and print its result. A failure does not stop the next ones. */
export async function test(id, title, run) {
  try {
    const hashes = (await run()) ?? [];
    console.log(`Pass  ${id}  ${title}`);
    for (const hash of hashes) console.log(`      ${EXPLORER}/tx/${hash}`);
    return true;
  } catch (error) {
    failures += 1;
    console.log(`Fail  ${id}  ${title}\n      ${error.message}`);
    return false;
  }
}

export async function finish() {
  await browser.close();
  console.log(failures ? `${failures} failed` : 'All passed');
  process.exitCode = failures ? 1 : 0;
}

/**
 * A new browser profile, or one more tab in that of `sibling`. Each has a passkey device of its
 * own, which approves everything unless told not to.
 */
export async function openPage(address = PAGE, sibling = undefined) {
  const context = sibling?.context() ?? await browser.newContext();
  const page = await context.newPage();
  const devtools = await context.newCDPSession(page);
  await devtools.send('WebAuthn.enable');
  const { authenticatorId } = await devtools.send('WebAuthn.addVirtualAuthenticator', {
    options: {
      protocol: 'ctap2', transport: 'internal', hasResidentKey: true, hasUserVerification: true,
      isUserVerified: true, automaticPresenceSimulation: true,
    },
  });
  // Declining: the device reports that it did not recognise its user (wrong finger or PIN).
  page.approvePasskeys = (isUserVerified) => (
    devtools.send('WebAuthn.setUserVerified', { authenticatorId, isUserVerified })
  );
  page.passkeysUsed = 0;
  devtools.on('WebAuthn.credentialAsserted', () => { page.passkeysUsed += 1; });
  await page.goto(address);
  return page;
}

/** Wait for a notice with this text (capitals do not matter). Returns the hash of the transaction it links to. */
export async function notice(page, text) {
  const shown = page.locator('#notice', { hasText: text });
  try {
    await shown.waitFor({ timeout: 90_000 });
  } catch {
    throw new Error(`expected "${text}", but the page says "${await page.textContent('#notice')}"`);
  }
  const links = shown.locator('a');
  return (await links.count()) ? (await links.getAttribute('href')).split('/').at(-1) : undefined;
}

export async function signIn(page) {
  await page.click('#connect-throwaway');
  await notice(page, 'Signed in');
}

/** Sign in with the throwaway wallet of another browser, like one wallet on two computers. */
export async function signInAs(other, page) {
  const wallet = 'throwaway-test-wallet';
  const key = await other.evaluate((name) => localStorage.getItem(name), wallet);
  await page.evaluate(([name, value]) => localStorage.setItem(name, value), [wallet, key]);
  await signIn(page);
}

/** Create a smart account with 5 test dollars. Returns the hashes of both transactions. */
export async function createAccount(page) {
  await page.click('#create-account');
  const created = await notice(page, 'Your smart account is ready');
  await page.click('#add-test-money');
  return [created, await notice(page, 'Added 5 test dollars')];
}

export async function allow(page, amount) {
  await page.fill('#grant-amount', amount);
  await page.click('#grant button:not([type])');
  await page.fill('#grant-amount', '9.99'); // too late to count, and the page must not say it
  return notice(page, `Allowed up to ${amount}`);
}

/** Wait until the page shows this balance or cap. */
export async function shows(page, id, amount) {
  await page.locator(`#${id}`, { hasText: new RegExp(`^${amount}$`) }).waitFor({ timeout: 30_000 });
}

/** Wait until the page says, or no longer says, that its number leaves out a budget. */
export async function saysOtherBudget(page, isSaid = true) {
  const state = isSaid ? 'visible' : 'hidden';
  await page.locator('#other-budget').waitFor({ state, timeout: 60_000 });
}

/** Ask. Returns "answered", or the gateway's error code once the page shows its message. */
export async function ask(page) {
  const replied = page.waitForResponse('**/v1/chat/completions', { timeout: 60_000 });
  await page.click('#ask button');
  const reply = await replied;
  if (reply.ok()) {
    await page.locator('#answer').waitFor();
    return 'answered';
  }
  const { error } = await reply.json();
  await notice(page, error.message);
  // The page removes the answer to the question before. Under a refusal it would mislead.
  check(!(await page.isVisible('#answer')), 'an earlier answer stays under the refusal');
  return error.code;
}

/** Wait until there are `rows` usage rows and the newest has this state. Returns its payment. */
export async function newestPayment(page, rows, state) {
  const table = `#records:has(tr:nth-child(${rows})):not(:has(tr:nth-child(${rows + 1})))`;
  const cell = page.locator(`${table} tr:first-child td:last-child`, { hasText: state });
  await cell.waitFor({ timeout: 90_000 });
  if (state !== 'paid') return undefined;
  return (await cell.locator('a').getAttribute('href')).split('/').at(-1);
}

/** What the page keeps about the smart account of the only wallet in this browser. */
export function savedAccount(page) {
  return page.evaluate(() => Object.values(JSON.parse(localStorage.getItem('smart-accounts')))[0]);
}

/** Ask a contract something. Nothing is sent, so we ask again while Stellar is busy. */
async function read(contractId, question, args) {
  const client = await contract.Client.from({ contractId, ...network });
  return patiently(() => client[question](args));
}

/** Read a rule of the account from Stellar. Null if it does not exist. */
export async function readRule(account, id) {
  const { simulation, result } = await read(account, 'get_context_rule', { context_rule_id: id });
  if (simulation.error?.includes('Error(Contract, #3000)')) return null;
  check(!simulation.error, `rule ${id} cannot be read: ${simulation.error}`);
  return result;
}

/** Does the gateway have a rule on this account? Without one, only the owner's rule is there. */
export async function gatewayHasAccess(account) {
  return (await read(account, 'get_context_rules_count')).result > 1;
}

/** Everyone whom the recipient policy lets this rule of the account pay. */
export async function readRecipients(account, ruleId) {
  const args = { context_rule_id: ruleId, smart_account: account };
  return (await read(config.recipient_policy, 'get_recipients', args)).result;
}

/** Function name and arguments of the contract call in a transaction. */
export function readCall(envelopeXdr) {
  const [operation] = TransactionBuilder.fromXDR(envelopeXdr, network.networkPassphrase).operations;
  const { functionName, args } = operation.func.invokeContract;
  return [functionName.toString(), ...args.map(scValToNative)];
}

/** The same for a successful transaction, as recorded by Stellar. */
export async function callIn(hash) {
  const found = await server.pollTransaction(hash, { attempts: 20 });
  check(found.status === 'SUCCESS', `transaction ${hash} is ${found.status}`);
  return readCall(found.envelopeXdr);
}
