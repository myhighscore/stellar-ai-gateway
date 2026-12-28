// How kit_signature.json was made: an independent signature to compare ours with (A-L2-1).
// In an empty folder outside this repository, with a copy of this file in it:
//   npm install smart-account-kit@0.11.1 @stellar/stellar-sdk@17.4.0
//   node kit_signature.mjs > kit_signature.json
// The key is a fixed test value and the account does not exist, so nothing here is secret.
import { Keypair, Networks } from "@stellar/stellar-sdk";
import { Ed25519Signer, signAuthEntryWithSigners } from "smart-account-kit";

const sample = {
  account: "CB3HISIIM23UBO6BMRSGKOEDV3ZMXDCMFTTK7QPKWIBDXTLSJY7W2FL3",
  verifier: "CAAVTMCBXEIBPR64EAASKFXERVPYFZA2JYP5A3BG6PESWEFUJX5IHKN4",
  rule_id: 7,
  expiration_ledger: 6500000,
  // What a simulation returns for transfer(account, a receiver, 4719), not yet signed.
  unsigned_entry:
    "AAAAAgAAAAF2dEkIZrdAu8FkZGU4g67yy4xMLOavweqyAjvNck4/bQAAAAAHW80VAAAAAAAAAAEAAAAAAAAAAXsnTgG3YQJo3csL1bHD8rn/hXn/y0C93RXu+vQZ7A+WAAAACHRyYW5zZmVyAAAAAwAAABIAAAABdnRJCGa3QLvBZGRlOIOu8suMTCzmr8HqsgI7zXJOP20AAAASAAAAAAAAAACBOXcOqH0XX1ajVGbDTH7My42KkbTuN6Jd9g9bj8mzlAAAAAoAAAAAAAAAAAAAAAAAABJvAAAAAA==",
};

const key = Keypair.fromRawEd25519Seed(Buffer.alloc(32, 1)); // 32 bytes with the value 1
sample.signed_entry = await signAuthEntryWithSigners(
  sample.unsigned_entry,
  [new Ed25519Signer(key, sample.verifier)],
  {
    networkPassphrase: Networks.TESTNET,
    authDigestScheme: "preimage-v1", // the one the kit uses for the v0.8.0 account program
    contextRuleIds: [sample.rule_id],
    expiration: sample.expiration_ledger,
  },
);
console.log(JSON.stringify(sample, null, 2));
