"""
Feature 5: TAMPER-AWARE PREDICTION RECOVERY SYSTEM
------------------------------------------------------
Watches the original hash-chained ledger that FINAL YEAR PROJ.py already
writes (reports/blockchain_ledger.csv, produced by append_blockchain_log)
and automatically:

  1. Re-computes every block's hash from (index, timestamp, data,
     prev_hash) and compares it to the hash that was actually stored.
  2. Checks that every block's prev_hash correctly points at the hash of
     the block before it (this is what makes a blockchain "a chain" -
     changing any one block breaks every hash after it).
  3. If a mismatch is found anywhere, the corrupted ledger is
     automatically restored from the last verified-clean backup copy
     (blockchain_data/ledger_backup.csv), and the recovery event is
     logged - this is the "self-recovery" behaviour.
  4. If the chain is clean, the backup copy is refreshed so it always
     reflects the last known-good state.

Run this at the start of every prediction cycle (already wired into
blockchain_integration.py) so tampering is caught before anyone trusts
the data in the ledger.
"""

import os
import shutil
import hashlib
import pandas as pd
from datetime import datetime

from config import BLOCKCHAIN_DIR, REPORTS_DIR

LEDGER_PATH = os.path.join(REPORTS_DIR, "blockchain_ledger.csv")
BACKUP_PATH = os.path.join(BLOCKCHAIN_DIR, "ledger_backup.csv")
RECOVERY_LOG = os.path.join(BLOCKCHAIN_DIR, "recovery_log.csv")


def _recompute_hash(row) -> str:
    return hashlib.sha256(f"{row['index']}{row['timestamp']}{row['data']}{row['prev_hash']}".encode()).hexdigest()


def verify_chain_integrity(ledger_path: str = LEDGER_PATH):
    """Returns (is_clean: bool, tampered_indices: list[int])."""
    if not os.path.exists(ledger_path):
        return True, []  # nothing to check yet

    df = pd.read_csv(ledger_path)
    tampered = []
    for i, row in df.iterrows():
        expected_hash = _recompute_hash(row)
        if expected_hash != row["hash"]:
            tampered.append(int(row["index"]))
        if i > 0 and row["prev_hash"] != df.iloc[i - 1]["hash"]:
            tampered.append(int(row["index"]))

    return (len(tampered) == 0), sorted(set(tampered))


def _log_recovery(status: str, tampered_indices: list):
    record = {
        "Timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "Status": status,
        "Tampered_Block_Indices": str(tampered_indices),
    }
    if os.path.exists(RECOVERY_LOG):
        df = pd.read_csv(RECOVERY_LOG)
        df.loc[len(df)] = record
    else:
        df = pd.DataFrame([record])
    df.to_csv(RECOVERY_LOG, index=False)


def run_recovery_check(ledger_path: str = LEDGER_PATH) -> dict:
    """
    Full check-and-heal cycle. Call this once per run BEFORE trusting the
    ledger. Returns a summary dict for printing/logging.
    """
    is_clean, tampered_indices = verify_chain_integrity(ledger_path)

    if is_clean:
        # Chain is healthy -> refresh the "last known good" backup.
        if os.path.exists(ledger_path):
            shutil.copyfile(ledger_path, BACKUP_PATH)
        _log_recovery("CLEAN_BACKUP_REFRESHED", [])
        return {"status": "CLEAN", "tampered_blocks": [], "recovered": False}

    # Tampering detected -> attempt automatic recovery from backup.
    if os.path.exists(BACKUP_PATH):
        shutil.copyfile(BACKUP_PATH, ledger_path)
        _log_recovery("TAMPER_DETECTED_RECOVERED_FROM_BACKUP", tampered_indices)
        return {"status": "RECOVERED", "tampered_blocks": tampered_indices, "recovered": True}
    else:
        _log_recovery("TAMPER_DETECTED_NO_BACKUP_AVAILABLE", tampered_indices)
        return {"status": "TAMPERED_NO_BACKUP", "tampered_blocks": tampered_indices, "recovered": False}
