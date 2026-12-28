// What the browser tests in page.mjs do again and again: use the page, and ask Stellar.
import { contract, rpc, scValToNative, TransactionBuilder } from '@stellar/stellar-sdk';
import { chromium } from 'playwright-core';

export const PAGE = 'http://localhost:8000';
export const EXPLORER = 'https://stellar.expert/explorer/testnet';
const { CHROME, CHROME_FLAGS = '', SCREENSHOTS } = process.env;

export const config = await (await fetch(`${PAGE}/config`)).json();
const network = { rpcUrl: config.rpc_url, networkPassphrase: config.network_passphrase };
const server = new rpc.Server(config.rpc_url);
export const browser = await chromium.launch({
  ...(CHROME ? { executablePath: CHROME } : { channel: 'chrome' }),
  args: CHROME_FLAGS.split(' ').filter(Boolean),
});
let failures = 0;
let pictures = 0;

export function check(condition, message) {
  if (!condition) throw new Error(message);
}

/** Run one test case, print its result, and carry on with the next one if it fails. */
export async function test(id, title, run) {
  try {
    const hashes = (await run()) ?? [];
    console.log(`Pass  ${id}  ${title}`);
    for (const hash of hashes) console.log(`      ${EXPLORER}/tx/${hash}`);
  } catch (error) {
    failures += 1;
    console.log(`Fail  ${id}  ${title}\n      ${error.message}`);
  }
}

export async function finish() {
  await browser.close();
  console.log(failures ? `${failures} failed` : 'All passed');
  process.exitCode = failures ? 1 : 0;
}

/** A new browser profile, with a passkey device that approves everything unless told not to. */
export async function openPage(address = PAGE) {
  const context = await browser.newContext();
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

/** With SCREENSHOTS set, save the page as a computer and as a phone show it. */
export async function picture(page, name) {
  if (!SCREENSHOTS) return;
  pictures += 1;
  await page.evaluate(() => window.scrollTo(0, 0));
  for (const [size, width, height] of [['desktop', 1280, 900], ['phone', 390, 844]]) {
    await page.setViewportSize({ width, height });
    const file = `${String(pictures).padStart(2, '0')}-${name}-${size}.png`;
    await page.screenshot({ path: `${SCREENSHOTS}/${file}`, fullPage: true });
  }
}

/** Wait for a notice with this text. Returns the hash of the transaction it links to. */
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

export async function allow(page, amount) {
  await page.fill('#grant-amount', amount);
  await page.click('#grant button:not([type])');
  return notice(page, `Allowed up to ${amount}`);
}

/** Wait until the page shows this balance or cap. */
export async function shows(page, id, amount) {
  await page.locator(`#${id}`, { hasText: new RegExp(`^${amount}$`) }).waitFor({ timeout: 30_000 });
}

/** Ask. Returns "answered", or the gateway's error code once the page shows its message. */
export async function ask(page) {
  await page.evaluate(() => { document.getElementById('answer').hidden = true; });
  const replied = page.waitForResponse('**/v1/chat/completions', { timeout: 60_000 });
  await page.click('#ask button');
  const reply = await replied;
  if (reply.ok()) {
    await page.locator('#answer').waitFor();
    return 'answered';
  }
  const { error } = await reply.json();
  await notice(page, error.message);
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

/** Read a rule of the account from Stellar. Null if it does not exist. */
export async function readRule(account, id) {
  const client = await contract.Client.from({ contractId: account, ...network });
  const { simulation, result } = await client.get_context_rule({ context_rule_id: id });
  if (simulation.error?.includes('Error(Contract, #3000)')) return null;
  check(!simulation.error, `rule ${id} cannot be read: ${simulation.error}`);
  return result;
}

/** Function name and arguments of a successful transaction, as recorded by Stellar. */
export async function callIn(hash) {
  const found = await server.pollTransaction(hash, { attempts: 20 });
  check(found.status === 'SUCCESS', `transaction ${hash} is ${found.status}`);
  const [operation] = TransactionBuilder.fromXDR(found.envelopeXdr, network.networkPassphrase).operations;
  const { functionName, args } = operation.func.invokeContract;
  return [functionName.toString(), ...args.map(scValToNative)];
}
