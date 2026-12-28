// Browser test of the page, in a real Google Chrome with a simulated passkey device.
// It is for development only: neither demo.py nor pytest runs it.
//
//   cd tests/browser && npm ci
//   node page.mjs                 needs: python3 demo.py --serve --smart-account
//   node page.mjs remove-midway   needs the same with DEMO_DELAY_SECONDS=30 in .env
//   node page.mjs allowance       needs: python3 demo.py --serve
//
// Optional variables: CHROME (path of the browser), CHROME_FLAGS (extra flags, separated by
// spaces), SCREENSHOTS (a folder for pictures of the steps).
import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { StrKey } from '@stellar/stellar-sdk';
import {
  EXPLORER, PAGE, allow, ask, callIn, check, config, finish, newestPayment, notice, openPage,
  picture, readRule, savedAccount, shows, signIn, test,
} from './helpers.mjs';

const DIST = fileURLToPath(new URL('../../web/dist', import.meta.url));
const FILE_SERVER_PORT = 8123;
const NO_BUDGET = 'insufficient_permission';

/** Create a smart account with money and a budget. */
async function setUp(page) {
  await signIn(page);
  await page.click('#create-account');
  const created = await notice(page, 'Your smart account is ready');
  await page.click('#add-test-money');
  const funded = await notice(page, 'Added 5 test dollars');
  return [created, funded, await allow(page, '0.10')];
}

/** FR-18b: the same check runs under both payment methods. */
async function checkUsageRow(page) {
  const columns = await page.locator('thead th').allTextContents();
  const expected = 'Time|Model|Tokens in / out|AI cost|Network fee|Total|Payment';
  check(columns.join('|') === expected, `columns are ${columns}`);
  const row = await page.locator('#records tr').first().locator('td').allTextContents();
  const units = row.slice(3, 6).map((text) => BigInt(text.split(' ')[0].replace('.', '')));
  check(units[0] > 0n && units[0] + units[1] === units[2], `costs do not add up: ${row}`);
  check(row[1] === 'demo-model (simulated)' && row[6] === 'paid', `unexpected row: ${row}`);
}

async function smartAccount() {
  const page = await openPage();
  let account;

  await test('FR-14f', 'Asking without a smart account is refused with a next step', async () => {
    await picture(page, 'start');
    await signIn(page);
    await picture(page, 'signed-in');
    check((await ask(page)) === NO_BUDGET, 'expected a refusal');
    await picture(page, 'asked-without-account');
  });

  await test('FR-14a', 'Create an account with a passkey', async () => {
    await page.click('#create-account');
    const hash = await notice(page, 'Your smart account is ready');
    account = await page.textContent('#account-address');
    check(StrKey.isValidContract(account), `not an account address: ${account}`);
    const href = await page.getAttribute('#account-address a', 'href');
    check(href === `${EXPLORER}/contract/${account}`, `wrong link: ${href}`);
    await picture(page, 'account-created');
    return [hash];
  });

  await test('FR-14d', 'Decline the passkey while granting (user verification switched off)', async () => {
    await page.approvePasskeys(false);
    await page.click('#grant button:not([type])');
    await notice(page, 'Nothing was granted. The passkey request was cancelled');
    await picture(page, 'passkey-declined');
    await page.approvePasskeys(true);
    check((await readRule(account, 1)) === null, 'a rule was added');
    await shows(page, 'cap', '0.00');
  });

  await test('FR-14b', 'Add money, allow 0.10 a day, and link', async () => {
    await page.click('#add-test-money');
    const funded = await notice(page, 'Added 5 test dollars');
    await shows(page, 'balance', '5.00');
    await picture(page, 'money-added');
    const granted = await allow(page, '0.10');
    await shows(page, 'cap', '0.10');
    await shows(page, 'balance', '5.00');
    await picture(page, 'budget-set');

    const gatewayKey = StrKey.decodeEd25519PublicKey(config.gateway_address);
    const isGateway = ({ values }) => Buffer.from(values[1] ?? []).equals(Buffer.from(gatewayKey));
    const owner = await readRule(account, 0);
    check(owner.context_type.tag === 'Default' && owner.signers.length === 1, 'rule 0 has changed');
    check(!owner.signers.some(isGateway), 'the gateway key is on the default rule');
    const rule = await readRule(account, (await savedAccount(page)).ruleId);
    check(rule.context_type.values[0] === config.assets[0].contract, 'the rule is not for the token');
    check(rule.signers.length === 1 && isGateway(rule.signers[0]), 'wrong signers on the rule');
    check(rule.policies[0] === config.spending_limit_policy, 'the rule has no spending limit');
    return [funded, granted];
  });

  await test('FR-14c', 'A question is paid from the smart account', async () => {
    check((await ask(page)) === 'answered', 'expected an answer');
    const hash = await newestPayment(page, 1, 'paid');
    const [name, from, to] = await callIn(hash);
    check(name === 'transfer' && from === account, `${name} from ${from}`);
    check(to === config.receiver_address, `paid to ${to}`);
    await picture(page, 'answered');
    return [hash];
  });

  await test('FR-18b', 'The usage row has the usual columns and adds up', () => checkUsageRow(page));

  await test('FR-15b', 'A budget of 0.0121 pays for one question, not two', async () => {
    const before = page.passkeysUsed;
    const { ruleId: earlier } = await savedAccount(page);
    const granted = await allow(page, '0.0121');
    check(page.passkeysUsed === before + 2, 'expected two approvals: add the new, remove the old');
    check((await readRule(account, earlier)) === null, 'the earlier budget is still open');
    check((await ask(page)) === 'answered', 'the first question was refused');
    const paid = await newestPayment(page, 2, 'paid');
    check((await ask(page)) === NO_BUDGET, 'the second question was not refused');
    return [granted, paid];
  });

  await test('FR-17a', 'Remove access on the page, then ask', async () => {
    const before = page.passkeysUsed;
    await page.click('#cancel');
    const hash = await notice(page, 'Cancelled. The gateway can take nothing more');
    check(page.passkeysUsed === before + 1, 'the passkey was not requested');
    await shows(page, 'cap', '0.00');
    check((await ask(page)) === NO_BUDGET, 'expected a refusal');
    await picture(page, 'access-removed');
    return [hash];
  });

  await test('FR-17c', 'Remove access while only a file server serves the page', async () => {
    const granted = await allow(page, '0.10');
    // The README's command, on another port because the gateway has 8000. Everything the page
    // asks of localhost:8000 goes there, so the gateway is as good as gone.
    const files = spawn(process.platform === 'win32' ? 'python' : 'python3', [
      '-m', 'http.server', FILE_SERVER_PORT, '--bind', '127.0.0.1', '--directory', DIST,
    ], { stdio: 'ignore' });
    const toFileServer = async (route) => {
      const url = route.request().url().replace(PAGE, `http://127.0.0.1:${FILE_SERVER_PORT}`);
      await route.fulfill({ response: await route.fetch({ url }) });
    };
    let removed;
    try {
      await new Promise((resolve) => { setTimeout(resolve, 1500); });
      await page.route(`${PAGE}/**`, toFileServer);
      await page.evaluate(() => sessionStorage.clear());
      await page.reload();
      await page.locator('#gateway-gone', { hasText: 'The gateway is not running' }).waitFor();
      await picture(page, 'gateway-gone');
      await page.click('#remove-access button');
      removed = await notice(page, 'Cancelled. The gateway can take nothing more');
    } finally {
      await page.unroute(`${PAGE}/**`);
      files.kill();
    }
    await page.reload();
    await signIn(page);
    await shows(page, 'cap', '0.00');
    check((await ask(page)) === NO_BUDGET, 'expected a refusal with the gateway back');
    return [granted, removed];
  });

  await test('FR-14e', 'At 127.0.0.1 the page asks to open localhost', async () => {
    const other = await openPage(PAGE.replace('localhost', '127.0.0.1'));
    await notice(other, 'Open this page here instead');
    check((await other.getAttribute('#notice a', 'href')) === PAGE, 'wrong link');
    check(!(await other.isVisible('#connect')), 'signing in is still offered');
    await picture(other, '127-0-0-1');
  });
}

async function removeMidway() {
  const [page, other] = [await openPage(), await openPage()];

  await test('L2-7a', 'Remove access while an answer is being generated', async () => {
    const hashes = await setUp(page);
    const answer = ask(page);
    await page.click('#cancel');
    hashes.push(await notice(page, 'Cancelled'));
    check((await answer) === 'answered', 'the answer did not arrive');
    await newestPayment(page, 1, 'unpaid');
    await picture(page, 'unpaid');
    return hashes;
  });

  await test('L2-7b', 'The next question is refused and names the amount', async () => {
    check((await ask(page)) === 'unpaid_balance', 'expected a refusal');
    await notice(page, 'An earlier answer is still unpaid: 0.0');
  });

  await test('L2-7c', 'Signing in again does not help', async () => {
    await page.click('#sign-out');
    await signIn(page);
    check((await ask(page)) === 'unpaid_balance', 'expected a refusal');
  });

  await test('L2-7d', 'Another wallet is not blocked', async () => {
    const hashes = await setUp(other);
    check((await ask(other)) === 'answered', 'expected an answer');
    return [...hashes, await newestPayment(other, 1, 'paid')];
  });

  await test('L2-7e', 'After a new grant, the old answer and a new one are paid', async () => {
    const granted = await allow(page, '0.10');
    check((await ask(page)) === 'answered', 'expected an answer');
    const second = await newestPayment(page, 2, 'paid');
    const href = await page.getAttribute('#records tr:nth-child(2) a', 'href');
    const first = href.split('/').at(-1);
    check(first !== second, 'both rows name the same payment');
    await Promise.all([callIn(first), callIn(second)]); // both succeeded
    return [granted, first, second];
  });
}

async function allowance() {
  const page = await openPage();
  await test('FR-18c', 'Layer 1: sign in, allow, ask, cancel, ask', async () => {
    await signIn(page);
    await shows(page, 'balance', '5.00');
    check(!(await page.isVisible('text=Smart account')), 'the page mentions smart accounts');
    const granted = await allow(page, '0.10');
    await shows(page, 'cap', '0.10');
    check((await ask(page)) === 'answered', 'expected an answer');
    const paid = await newestPayment(page, 1, 'paid');
    check((await callIn(paid))[0] === 'transfer_from', 'not paid from the allowance');
    await picture(page, 'allowance');
    await page.click('#cancel');
    const cancelled = await notice(page, 'Cancelled');
    await shows(page, 'cap', '0.00');
    check((await ask(page)) === NO_BUDGET, 'expected a refusal');
    return [granted, paid, cancelled];
  });
  await test('FR-18b', 'The usage row has the usual columns and adds up', () => checkUsageRow(page));
}

const suites = { 'smart-account': smartAccount, 'remove-midway': removeMidway, allowance };
const chosen = process.argv[2] ?? 'smart-account';
const method = chosen === 'allowance' ? 'allowance' : 'smart_account';
await test('Setup', `Tests "${chosen}" against PAYMENT_METHOD=${method}`, async () => {
  check(suites[chosen], `use one of: ${Object.keys(suites).join(', ')}`);
  check(config.payment_method === method, `the gateway runs with ${config.payment_method}`);
  await suites[chosen]();
});
await finish();
