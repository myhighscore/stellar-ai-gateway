// Two kinds of wallet with the same shape: { kind, address, signMessage, signTransaction }.
import varial from '@stellar/varial-sdk';
import { Keypair, TransactionBuilder } from '@stellar/stellar-sdk';

const THROWAWAY_KEY = 'throwaway-test-wallet';

function unwrap(result) {
  if (result.error) throw new Error(`Your wallet said: ${result.error.message}`);
  return result;
}

function toBase64(bytes) {
  return btoa(String.fromCharCode(...bytes));
}

export async function connectVarial(networkPassphrase) {
  if (!(await varial.isConnected()).isConnected) {
    throw new Error('The Varial extension was not found. Install it from varialwallet.com and reload.');
  }
  const { address } = unwrap(await varial.requestAccess());
  const network = unwrap(await varial.getNetworkDetails());
  if (network.networkPassphrase !== networkPassphrase) {
    throw new Error('Switch Varial to Test Net and try again.');
  }
  return varialWallet(address);
}

export function varialWallet(address) {
  return {
    kind: 'varial',
    address,
    async signMessage(message, networkPassphrase) {
      const result = unwrap(await varial.signMessage(message, { address, networkPassphrase }));
      if (result.signerAddress && result.signerAddress !== address) {
        throw new Error('Varial signed with a different account. Select the first one and try again.');
      }
      const { signedMessage } = result;
      return typeof signedMessage === 'string' ? signedMessage : toBase64(signedMessage);
    },
    async signTransaction(xdr, networkPassphrase) {
      return unwrap(await varial.signTransaction(xdr, { address, networkPassphrase })).signedTxXdr;
    },
  };
}

/** A testnet key made and kept in this browser. Offered in demo mode only. */
export function throwawayWallet() {
  return { kind: 'throwaway', ...keyWallet(savedKey(THROWAWAY_KEY)) };
}

/** The key that this browser keeps under a name. Made at the first call. */
export function savedKey(name) {
  const saved = localStorage.getItem(name);
  const key = saved ? Keypair.fromSecret(saved) : Keypair.random();
  localStorage.setItem(name, key.secret());
  return key;
}

/** A wallet that signs at once, because the page has its key. */
export function keyWallet(key) {
  return {
    address: key.publicKey(),
    async signMessage(message) {
      return toBase64(key.signMessage(message));
    },
    async signTransaction(xdr, networkPassphrase) {
      const transaction = TransactionBuilder.fromXDR(xdr, networkPassphrase);
      transaction.sign(key);
      return transaction.toXDR();
    },
  };
}
