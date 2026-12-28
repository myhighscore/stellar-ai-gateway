// The few Stellar steps the page needs. All of them go straight from the browser to Stellar.
import {
  Address, Asset, BASE_FEE, Contract, Operation, TransactionBuilder, nativeToScVal, rpc,
} from '@stellar/stellar-sdk';

const UNITS_PER_DOLLAR = 10_000_000n;
const TIMEOUT_SECONDS = 60;
const UNREACHABLE = 'Stellar testnet cannot be reached. Try again in a minute.';
const SERVER_BUSY = -32004; // Stellar's server has no room for one more simulation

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

/** Turn "it is not on the ledger" into false, but do not mistake a network problem for it. */
async function found(lookup) {
  try {
    await lookup;
    return true;
  } catch (error) {
    if (/not found/i.test(error.message)) return false;
    throw new Error(UNREACHABLE);
  }
}

export class Stellar {
  constructor(config) {
    this.config = config;
    this.server = new rpc.Server(config.rpc_url);
    const { code, issuer, contract } = config.assets[0];
    this.asset = new Asset(code, issuer);
    this.contract = new Contract(contract);
  }

  async accountExists(address) {
    return found(this.server.getAccountEntry(address));
  }

  /** Stellar accounts must opt in (add a "trustline") before they can hold an asset. */
  async canHoldAsset(address) {
    const passphrase = this.config.network_passphrase;
    return found(this.server.getAssetBalance(address, this.asset, passphrase));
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
    } catch {
      throw new Error(UNREACHABLE);
    }
    return BigInt(balance.balanceEntry?.amount ?? 0); // no entry: it never held any
  }

  /** Say what is missing before the wallet is asked to sign something that cannot work. */
  async requireReady(address) {
    if (!(await this.accountExists(address))) {
      throw new Error('This wallet has no testnet account yet. It needs some test XLM first.');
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
    return this.send(wallet, call, { isContractCall: true });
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
    return this.send(wallet, call, { isContractCall: true });
  }

  async latestLedger() {
    return (await this.server.getLatestLedger()).sequence;
  }

  async send(wallet, operation, { isContractCall }) {
    const networkPassphrase = this.config.network_passphrase;
    const account = await this.server.getAccount(wallet.address);
    let transaction = new TransactionBuilder(account, { fee: String(10 * BASE_FEE), networkPassphrase })
      .addOperation(operation)
      .setTimeout(TIMEOUT_SECONDS)
      .build();
    // Contract calls are simulated first, which works out their fee.
    if (isContractCall) {
      transaction = await this.server.prepareTransaction(transaction).catch((error) => {
        if (error.code === SERVER_BUSY) throw new Error('Stellar testnet is busy. Try again in a minute.');
        throw error;
      });
    }
    const signedXdr = await wallet.signTransaction(transaction.toXDR(), networkPassphrase);
    const sent = await this.server.sendTransaction(
      TransactionBuilder.fromXDR(signedXdr, networkPassphrase),
    );
    if (sent.status === 'ERROR') throw new Error('Stellar did not accept the transaction.');
    await this.confirmed(sent.hash);
    return sent.hash;
  }

  /** Wait until a sent transaction is on the ledger. Returns what Stellar says about it. */
  async confirmed(hash) {
    const result = await this.server.pollTransaction(hash, { attempts: TIMEOUT_SECONDS });
    if (result.status !== 'SUCCESS') {
      throw new Error(`The transaction did not succeed: ${hash}`);
    }
    return result;
  }
}
