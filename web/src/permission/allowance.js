// Layer 1 permission: a token allowance. Layer 2 gets its own file with the same two functions.

const LEDGERS_PER_DAY = 17_280; // one ledger takes about five seconds

/** Let the gateway take up to `units` in total. Replaces any earlier permission. */
export async function grant({ stellar, wallet, units, days }) {
  await stellar.requireReady(wallet.address);
  const liveUntil = (await stellar.latestLedger()) + days * LEDGERS_PER_DAY;
  return stellar.approve(wallet, units, liveUntil);
}

/** Takes effect on Stellar. The gateway is not asked and need not be running. */
export async function cancel({ stellar, wallet }) {
  const txHash = await stellar.approve(wallet, 0n, await stellar.latestLedger());
  return { result: 'Cancelled. The gateway can take nothing more.', txHash };
}
