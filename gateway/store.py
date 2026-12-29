"""Everything we keep, in one SQLite file. Balances and caps are not here: Stellar has them."""

import sqlite3
import threading
import time
from dataclasses import asdict, dataclass, fields
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS challenges (
    id TEXT PRIMARY KEY, address TEXT NOT NULL, message TEXT NOT NULL,
    expires_at INTEGER NOT NULL, used_at INTEGER);
CREATE TABLE IF NOT EXISTS tokens (
    token_hash TEXT PRIMARY KEY, address TEXT NOT NULL, expires_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS billing (
    id TEXT PRIMARY KEY, created_at INTEGER NOT NULL,
    address TEXT NOT NULL, payer TEXT NOT NULL,
    model TEXT NOT NULL, simulated INTEGER NOT NULL,
    input_tokens INTEGER NOT NULL, cached_input_tokens INTEGER NOT NULL,
    output_tokens INTEGER NOT NULL,
    price_version TEXT NOT NULL, asset TEXT NOT NULL,
    asset_usd TEXT, xlm_usd TEXT, rate_time INTEGER,
    ai_cost_units INTEGER NOT NULL, fee_estimate_stroops INTEGER,
    fee_credit_units INTEGER NOT NULL, fee_units INTEGER NOT NULL,
    total_units INTEGER NOT NULL,
    state TEXT NOT NULL, tx_hash TEXT, tx_valid_until INTEGER,
    fee_actual_stroops INTEGER, error TEXT);
CREATE INDEX IF NOT EXISTS billing_by_address ON billing (address, created_at);
CREATE TABLE IF NOT EXISTS fee_credits (
    address TEXT NOT NULL, asset TEXT NOT NULL, units INTEGER NOT NULL,
    PRIMARY KEY (address, asset));
CREATE TABLE IF NOT EXISTS rule_codes (
    code TEXT PRIMARY KEY, address TEXT NOT NULL,
    expires_at INTEGER NOT NULL, used_at INTEGER);
CREATE TABLE IF NOT EXISTS accounts (
    address TEXT NOT NULL, asset TEXT NOT NULL, payer TEXT NOT NULL, rule_id INTEGER NOT NULL,
    PRIMARY KEY (address, asset));
"""

# States in which an answer has been given and its payment is not finished.
OPEN_STATES = "('answered', 'submitted', 'unpaid')"


@dataclass(frozen=True)
class BillingRecord:
    id: str
    created_at: int
    address: str
    payer: str
    model: str
    simulated: bool
    input_tokens: int
    cached_input_tokens: int
    output_tokens: int
    price_version: str
    asset: str
    state: str  # answered, submitted, paid, unpaid or failed
    ai_cost_units: int = 0
    fee_credit_units: int = 0
    fee_units: int = 0
    total_units: int = 0
    asset_usd: str | None = None
    xlm_usd: str | None = None
    rate_time: int | None = None
    fee_estimate_stroops: int | None = None
    fee_actual_stroops: int | None = None
    tx_hash: str | None = None
    tx_valid_until: int | None = None
    error: str | None = None


BILLING_COLUMNS = [field.name for field in fields(BillingRecord)]


class Store:
    def __init__(self, path: Path | str):
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._lock = threading.Lock()  # one connection, used by one thread at a time
        with self._lock:
            self._db.executescript(SCHEMA)

    def _write(self, sql: str, values: tuple = ()) -> int:
        """Run one statement in its own transaction. Returns the number of rows changed."""
        with self._lock, self._db:
            return self._db.execute(sql, values).rowcount

    def _read(self, sql: str, values: tuple = ()) -> list[sqlite3.Row]:
        with self._lock:
            return self._db.execute(sql, values).fetchall()

    # Sign-in

    def add_challenge(self, id: str, address: str, message: str, expires_at: int) -> None:
        self._write("DELETE FROM challenges WHERE expires_at < ?", (int(time.time()),))
        self._write(
            "INSERT INTO challenges (id, address, message, expires_at) VALUES (?, ?, ?, ?)",
            (id, address, message, expires_at),
        )

    def open_challenge(self, id: str) -> sqlite3.Row | None:
        rows = self._read(
            "SELECT * FROM challenges WHERE id = ? AND used_at IS NULL AND expires_at > ?",
            (id, int(time.time())),
        )
        return rows[0] if rows else None

    def swap_challenge_for_token(
        self, challenge_id: str, token_hash: str, address: str, expires_at: int
    ) -> bool:
        """Use up the challenge and save the token together, so it can only happen once."""
        with self._lock, self._db:
            used = self._db.execute(
                "UPDATE challenges SET used_at = ? WHERE id = ? AND used_at IS NULL",
                (int(time.time()), challenge_id),
            )
            if used.rowcount == 0:
                return False
            self._db.execute(
                "INSERT INTO tokens VALUES (?, ?, ?)", (token_hash, address, expires_at)
            )
            return True

    def address_for_token(self, token_hash: str) -> str | None:
        rows = self._read(
            "SELECT address FROM tokens WHERE token_hash = ? AND expires_at > ?",
            (token_hash, int(time.time())),
        )
        return rows[0]["address"] if rows else None

    # Smart accounts (Layer 2)

    def add_rule_code(self, code: str, address: str, expires_at: int) -> None:
        self._write("DELETE FROM rule_codes WHERE expires_at < ?", (int(time.time()),))
        self._write(
            "INSERT INTO rule_codes (code, address, expires_at) VALUES (?, ?, ?)",
            (code, address, expires_at),
        )

    def is_open_rule_code(self, code: str, address: str) -> bool:
        rows = self._read(
            "SELECT 1 FROM rule_codes "
            "WHERE code = ? AND address = ? AND used_at IS NULL AND expires_at > ?",
            (code, address, int(time.time())),
        )
        return bool(rows)

    def swap_rule_code_for_link(
        self, code: str, address: str, asset: str, payer: str, rule_id: int
    ) -> bool:
        """Use up the code and save the link together, so it can only happen once."""
        with self._lock, self._db:
            used = self._db.execute(
                "UPDATE rule_codes SET used_at = ? WHERE code = ? AND address = ? "
                "AND used_at IS NULL",
                (int(time.time()), code, address),
            )
            if used.rowcount == 0:
                return False
            self._db.execute(
                "INSERT INTO accounts VALUES (?, ?, ?, ?) ON CONFLICT (address, asset) "
                "DO UPDATE SET payer = excluded.payer, rule_id = excluded.rule_id",
                (address, asset, payer, rule_id),
            )
            return True

    def smart_account(self, address: str, asset: str) -> sqlite3.Row | None:
        """The linked account (payer) and rule_id of this wallet, if there is one."""
        rows = self._read(
            "SELECT payer, rule_id FROM accounts WHERE address = ? AND asset = ?",
            (address, asset),
        )
        return rows[0] if rows else None

    # Billing

    def add_record(self, record: BillingRecord) -> None:
        columns = ", ".join(BILLING_COLUMNS)
        marks = ", ".join("?" for _ in BILLING_COLUMNS)
        values = tuple(asdict(record).values())
        self._write(f"INSERT INTO billing ({columns}) VALUES ({marks})", values)

    def update_record(self, id: str, **changes) -> None:
        """Column names come from our own code, never from a request."""
        assignments = ", ".join(f"{name} = ?" for name in changes)
        self._write(f"UPDATE billing SET {assignments} WHERE id = ?", (*changes.values(), id))

    def mark_paid(self, record: BillingRecord, fee_actual: int, new_credit: int) -> None:
        """Finish a record and adjust the wallet's fee credit together."""
        with self._lock, self._db:
            changed = self._db.execute(
                "UPDATE billing SET state = 'paid', fee_actual_stroops = ?, error = NULL "
                "WHERE id = ? AND state = 'submitted'",
                (fee_actual, record.id),
            )
            if changed.rowcount == 0:
                return
            self._db.execute(
                "INSERT INTO fee_credits VALUES (?, ?, ?) "
                "ON CONFLICT (address, asset) DO UPDATE SET units = units + excluded.units",
                (record.address, record.asset, new_credit - record.fee_credit_units),
            )

    # Several answers in one payment. The newest record of the group carries the fee and the credit.

    def mark_group_submitted(self, ids: list[str], tx_hash: str, valid_until: int) -> None:
        """Save one payment's hash on all of its records together, before it is sent."""
        self._write(
            f"UPDATE billing SET state = 'submitted', tx_hash = ?, tx_valid_until = ? "
            f"WHERE id IN ({_marks(ids)})",
            (tx_hash, valid_until, *ids),
        )

    def mark_group_unpaid(self, ids: list[str], error: str | None, tx_hash: str | None) -> None:
        """A payment that failed leaves all of its records unpaid together."""
        self._write(
            f"UPDATE billing SET state = 'unpaid', error = ?, tx_hash = ? "
            f"WHERE id IN ({_marks(ids)})",
            (error, tx_hash, *ids),
        )

    def mark_group_paid(self, group: list[BillingRecord], fee_actual: int, new_credit: int) -> None:
        """Finish all records of one payment and adjust the wallet's fee credit together."""
        ids = [record.id for record in group]
        newest = group[-1]
        with self._lock, self._db:
            changed = self._db.execute(
                f"UPDATE billing SET state = 'paid', fee_actual_stroops = 0, error = NULL "
                f"WHERE id IN ({_marks(ids)}) AND state = 'submitted'",
                ids,
            )
            if changed.rowcount == 0:
                return
            self._db.execute(
                "UPDATE billing SET fee_actual_stroops = ? WHERE id = ?", (fee_actual, newest.id)
            )
            self._db.execute(
                "INSERT INTO fee_credits VALUES (?, ?, ?) "
                "ON CONFLICT (address, asset) DO UPDATE SET units = units + excluded.units",
                (newest.address, newest.asset, new_credit - newest.fee_credit_units),
            )

    def waiting_since(self, latest: int) -> list[tuple[str, str]]:
        """Each wallet and asset with an answer that has waited for its payment since this time."""
        rows = self._read(
            "SELECT DISTINCT address, asset FROM billing "
            "WHERE state = 'answered' AND created_at <= ?",
            (latest,),
        )
        return [(row["address"], row["asset"]) for row in rows]

    def record(self, id: str) -> BillingRecord:
        return self._records("WHERE id = ?", (id,))[0]

    def recent_records(self, address: str, limit: int = 50) -> list[BillingRecord]:
        return self._records(
            "WHERE address = ? ORDER BY created_at DESC, rowid DESC LIMIT ?", (address, limit)
        )

    def open_records(self, address: str) -> list[BillingRecord]:
        return self._records(
            f"WHERE address = ? AND state IN {OPEN_STATES} ORDER BY rowid", (address,)
        )

    def addresses_with_open_records(self) -> list[str]:
        rows = self._read(f"SELECT DISTINCT address FROM billing WHERE state IN {OPEN_STATES}")
        return [row["address"] for row in rows]

    def fee_credit(self, address: str, asset: str) -> int:
        rows = self._read(
            "SELECT units FROM fee_credits WHERE address = ? AND asset = ?", (address, asset)
        )
        return rows[0]["units"] if rows else 0

    def _records(self, where: str, values: tuple) -> list[BillingRecord]:
        columns = ", ".join(BILLING_COLUMNS)
        rows = self._read(f"SELECT {columns} FROM billing {where}", values)
        return [BillingRecord(**dict(row)) for row in rows]


def _marks(values: list) -> str:
    """One question mark for each value, for "IN (...)"."""
    return ", ".join("?" for _ in values)
