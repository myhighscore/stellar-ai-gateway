// The few Stellar steps the page needs. All of them go straight from the browser to Stellar.
import {
  Account, Address, Asset, Contract, Keypair, Operation, TransactionBuilder, nativeToScVal, rpc,
  scValToNative, xdr,
} from '@stellar/stellar-sdk';

const UNITS_PER_DOLLAR = 10_000_000n;
// The most we offer to get into a ledger, as in gateway/payments/allowance.py.
const INCLUSION_FEE_STROOPS = '10000';
const LIFETIME_SECONDS = 180; // it takes time to read a wallet's window and type a password
const WAIT_SECONDS = 60;
const SEND_AGAIN_SECONDS = 5;
const EXPIRY_MARGIN_SECONDS = 5; // as in gateway/payments/allowance.py
const UNCONFIRMED = 'unconfirmed-transaction-of-'; // then the address that pays its fee
const UNREACHABLE = 'Stellar testnet cannot be reached';
const BUSY = 'Stellar testnet is busy';
// Stellar's server has no room for one more simulation. It did not run it, and a simulation
// changes nothing, so asking again is safe. We wait as gateway/patient_client.py does.
const SERVER_BUSY = -32004;
const BUSY_WAITS_SECONDS = [0.5, 1, 1.5, 2, 2.5, 3, 4]; // 14.5 in total
const NO_ACCOUNT = 'This wallet has no testnet account yet. It needs some test XLM first.';

const TOO_LATE = 'Stellar refused the transaction because its time was over. Either the approval took more than three minutes, or the clock of this computer is wrong. Check the clock, and then try again.';

/** Something changed on Stellar, or may still change, so "nothing was granted" would be wrong. */
export class PartlyDone extends Error {}

function pause(seconds) {
  return new Promise((resolve) => { setTimeout(resolve, seconds * 1000); });
}

/** Do something that only asks Stellar, and do it again while Stellar's server is busy. */
export async function patiently(question) {
  for (const seconds of BUSY_WAITS_SECONDS) {
    try {
      return await question();
    } catch (error) {
      if (error.code !== SERVER_BUSY) throw error;
      await pause(seconds);
    }
  }
  return question();
}

/** Make one server object of the SDK ask again by itself. Returns the same object. */
export function patient(server) {
  const simulate = server.simulateTransaction.bind(server);
  server.simulateTransaction = (...request) => patiently(() => simulate(...request));
  return server;
}

/** The transaction's hash as text, the form in which Stellar's server knows it. */
function hashOf(transaction) {
  return [...transaction.hash()].map((byte) => byte.toString(16).padStart(2, '0')).join('');
}

/** An answer such as status 429 or 503 means that the server has no room now. */
function busyOrUnreachable(error) {
  return error.response || error.code === SERVER_BUSY ? BUSY : UNREACHABLE;
}

/** The SDK's errors are written for programmers. Say what happened and what to do next. */
export function plainError(error) {
  if (error.isAxiosError || error.code === SERVER_BUSY) {
    return new Error(`${busyOrUnreachable(error)}. Try again in a minute.`);
  }
  const [refusal] = /Error\(\w+, #?\w+\)/.exec(error.message) ?? []; // a long event log follows it
  if (refusal) return new Error(`Stellar refused: ${refusal}.`);
  return new Error(`Something went wrong. Try again in a minute. Details: ${error.message}`);
}

/** Turn "0.10" into 1000000n without using floating point. */
export function parseUnits(text) {
  const match = /^(\d{1,9})(?:\.(\d{1,7}))?$/.exec(text.trim());
  if (!match) throw new Error('Enter an amount such as 0.10, with at most 7 decimals.');
  return BigInt(match[1]) * UNITS_PER_DOLLAR + BigInt((match[2] ?? '').padEnd(7, '0'));
}

/** Turn 1000000n into "0.1000000", the form the gateway uses too. */
export function formatUnits(units) {
  const digits = units.toString().padStart(8, '0');
  return `${digits.slice(0, -7)}.${digits.slice(-7)}`;
}

/** Enough of an address to recognise it: "GBTH…S5P2". */
export function shortAddress(address) {
  return `${address.slice(0, 4)}…${address.slice(-4)}`;
}

/** The last transaction sent from this address, if we have not seen it on the ledger. */
export function unconfirmed(address) {
  return JSON.parse(localStorage.getItem(UNCONFIRMED + address) ?? 'null');
}

/**
 * It is on the ledger, or can no longer enter one. The same is then true for any that we sent
 * before it: they have the same sequence number, and would have expired earlier. But if Stellar
 * refused it at once, the one `before` it may still arrive.
 */
function forget(address, hash, before = null) {
  // Another tab may have sent a newer one in the meantime.
  if (unconfirmed(address)?.hash !== hash) return;
  localStorage.setItem(UNCONFIRMED + address, JSON.stringify(before));
}

export class Stellar {
  /** For one asset of `config.assets`: the dollar, unless another is chosen. */
  constructor(config, { code, issuer, contract } = config.assets[0]) {
    this.config = config;
    this.server = patient(new rpc.Server(config.rpc_url));
    // Nobody issues XLM, and every account can hold it.
    this.asset = issuer ? new Asset(code, issuer) : Asset.native();
    this.contract = new Contract(contract);
  }

  /** Ask Stellar's server something, and describe any problem in plain words. */
  async ask(question) {
    try {
      return await question(this.server);
    } catch (error) {
      throw plainError(error);
    }
  }

  /**
   * Read an entry of the ledger; undefined if there is none. The SDK's getAccount and
   * getTrustline say "not found" also when the server cannot be reached.
   */
  async entry(key) {
    const { entries } = await this.ask((server) => server.getLedgerEntries(key));
    return entries[0]?.val.value;
  }

  async account(address) {
    const accountId = Keypair.fromPublicKey(address).xdrAccountId();
    return this.entry(xdr.LedgerKey.account(new xdr.LedgerKeyAccount({ accountId })));
  }

  async accountExists(address) {
    return Boolean(await this.account(address));
  }

  /** Stellar accounts must opt in (add a "trustline") before they can hold an asset. Not for XLM. */
  async canHoldAsset(address) {
    if (this.asset.isNative()) return this.accountExists(address);
    const accountId = Keypair.fromPublicKey(address).xdrAccountId();
    const asset = this.asset.toTrustLineXdrObject();
    const trustline = new xdr.LedgerKeyTrustLine({ accountId, asset });
    return Boolean(await this.entry(xdr.LedgerKey.trustline(trustline)));
  }

  /** Friendbot gives a new testnet account free test XLM. */
  async createTestAccount(address) {
    const reply = await fetch(`${this.config.friendbot_url}?addr=${address}`).catch(() => null);
    if (!reply?.ok) {
      throw new Error('Friendbot, which gives out test XLM, did not answer. Try again.');
    }
  }

  /** How much of the asset a wallet or a smart account holds, in units. */
  async balanceOf(address) {
    const passphrase = this.config.network_passphrase;
    let balance;
    try {
      balance = await this.server.getAssetBalance(address, this.asset, passphrase);
    } catch (error) {
      throw new Error(`${busyOrUnreachable(error)}. Try again in a minute.`);
    }
    return BigInt(balance.balanceEntry?.amount ?? 0); // no entry: it never held any
  }

  /** Say what is missing before the wallet is asked to sign something that cannot work. */
  async requireReady(address) {
    if (!(await this.accountExists(address))) {
      throw new Error(NO_ACCOUNT);
    }
    if (!(await this.canHoldAsset(address))) {
      throw new Error(
        `This wallet cannot hold ${this.asset.code} yet. Add a trustline for it in your wallet, then add some funds.`,
      );
    }
  }

  async addTrustline(wallet) {
    await this.send(wallet, Operation.changeTrust({ asset: this.asset }), { isContractCall: false });
  }

  /** approve(from, spender, amount, live_until_ledger) on the token contract. */
  async approve(wallet, units, liveUntilLedger) {
    const call = this.contract.call(
      'approve',
      Address.fromString(wallet.address).toScVal(),
      Address.fromString(this.config.gateway_address).toScVal(),
      nativeToScVal(units, { type: 'i128' }),
      nativeToScVal(liveUntilLedger, { type: 'u32' }),
    );
    return (await this.send(wallet, call, { isContractCall: true })).txHash;
  }

  /**
   * How much the gateway may still take from a wallet, in units: allowance(from, spender) on the
   * token contract. It is only simulated, which reads the ledger and changes nothing.
   */
  async allowanceOf(address) {
    const call = this.contract.call(
      'allowance',
      Address.fromString(address).toScVal(),
      Address.fromString(this.config.gateway_address).toScVal(),
    );
    const networkPassphrase = this.config.network_passphrase;
    // A simulation does not check the sequence number, so the account is not read first.
    const source = new Account(address, '0');
    const transaction = new TransactionBuilder(source, { fee: INCLUSION_FEE_STROOPS, networkPassphrase })
      .addOperation(call)
      .setTimeout(LIFETIME_SECONDS)
      .build();
    const simulated = await this.ask((server) => server.simulateTransaction(transaction));
    if (rpc.Api.isSimulationError(simulated)) throw new Error(`${BUSY}. Try again in a minute.`);
    return scValToNative(simulated.result.retval);
  }

  /** transfer(from, to, amount) on the token contract. */
  async transfer(wallet, to, units) {
    await this.requireReady(wallet.address);
    const held = await this.balanceOf(wallet.address);
    if (held < units) {
      throw new Error(`Your wallet holds only ${formatUnits(held)} ${this.asset.code}. Enter less, or add funds to it.`);
    }
    const call = this.contract.call(
      'transfer',
      Address.fromString(wallet.address).toScVal(),
      Address.fromString(to).toScVal(),
      nativeToScVal(units, { type: 'i128' }),
    );
    return (await this.send(wallet, call, { isContractCall: true })).txHash;
  }

  async latestLedger() {
    return (await this.ask((server) => server.getLatestLedger())).sequence;
  }

  /** Sign and send a transaction. Returns what the ledger says about it, or says what went wrong. */
  async send(wallet, operation, { isContractCall }) {
    const networkPassphrase = this.config.network_passphrase;
    const account = await this.account(wallet.address);
    if (!account) throw new Error(NO_ACCOUNT);
    const source = new Account(wallet.address, account.seqNum.toString());
    let transaction = new TransactionBuilder(source, { fee: INCLUSION_FEE_STROOPS, networkPassphrase })
      .addOperation(operation)
      .setTimeout(LIFETIME_SECONDS)
      .build();
    // Contract calls are simulated first, which works out their fee.
    if (isContractCall) {
      transaction = await this.ask((server) => server.prepareTransaction(transaction));
    }
    const signedXdr = await wallet.signTransaction(transaction.toXDR(), networkPassphrase);
    const signed = TransactionBuilder.fromXDR(signedXdr, networkPassphrase);
    const hash = hashOf(signed);
    const validUntil = Number(transaction.timeBounds.maxTime);
    const before = unconfirmed(wallet.address);
    // From now on it can arrive, whatever happens to this page. So it is written down first.
    localStorage.setItem(UNCONFIRMED + wallet.address, JSON.stringify({ hash, validUntil }));
    const result = await this.deliver(signed, hash);
    if (['SUCCESS', 'FAILED'].includes(result.status)) forget(wallet.address, hash);
    if (result.status === 'SUCCESS') return result;
    if (result.status === 'FAILED') {
      throw new Error(`The transaction did not succeed: ${result.txHash}`);
    }
    if (result.status === 'ERROR') {
      forget(wallet.address, hash, before);
      const { type } = result.errorResult.result;
      if (type === 'txTooLate') throw new Error(TOO_LATE);
      throw new Error(`Stellar refused the transaction: ${type}. Try again.`);
    }
    throw new PartlyDone(
      `${result.problem}. This step is not confirmed, and it may still go through. Wait three minutes, look at the numbers on this page, and then try again.`,
    );
  }

  /**
   * Send a signed transaction, and again every five seconds until it is on the ledger. A busy
   * server can refuse it or lose it. It is the same transaction with the same sequence number,
   * so it can enter the ledger only once.
   */
  async deliver(transaction, hash) {
    const deadline = Date.now() + WAIT_SECONDS * 1000;
    let problem;
    for (let isFirst = true; Date.now() < deadline; isFirst = false) {
      try {
        const sent = await this.server.sendTransaction(transaction);
        // Later, an error can also mean that it has just entered the ledger.
        if (isFirst && sent.status === 'ERROR') return sent;
        problem = BUSY;
      } catch (error) {
        problem = busyOrUnreachable(error);
      }
      // After an error too we look for it: it may have arrived, and only the answer was lost.
      try {
        const result = await this.server.pollTransaction(hash, { attempts: SEND_AGAIN_SECONDS });
        if (result.status !== 'NOT_FOUND') return result;
      } catch (error) {
        problem = busyOrUnreachable(error);
        await pause(SEND_AGAIN_SECONDS);
      }
    }
    return { problem };
  }

  /**
   * Wait until nothing that was sent from this address can still arrive. Calls `onWait` while it
   * waits. Returns the transaction it waited for, or null.
   */
  async waitForLast(address, onWait = () => {}) {
    const sent = unconfirmed(address);
    while (sent && await this.canStillArrive(sent)) {
      onWait();
      await pause(SEND_AGAIN_SECONDS);
    }
    return sent;
  }

  /** The same, and then forget it. Returns false if there was nothing to wait for. */
  async settle(address, onWait) {
    const sent = await this.waitForLast(address, onWait);
    if (sent) forget(address, sent.hash);
    return Boolean(sent);
  }

  /** Decided by the ledger's clock, as AllowancePayment.resolve does. This computer's may be wrong. */
  async canStillArrive({ hash, validUntil }) {
    const found = await this.ask((server) => server.getTransaction(hash));
    const isOver = Number(found.latestLedgerCloseTime) > validUntil + EXPIRY_MARGIN_SECONDS;
    return found.status === 'NOT_FOUND' && !isOver;
  }
}
