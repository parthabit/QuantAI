"""
test_tampering_attack.py
-------------------------

"Prediction-Record Tampering: Tests whether modification of a stored
prediction is detected through SHA-256 integrity verification."

WHAT THIS SCRIPT DOES (safe, local-only, on YOUR OWN ledger file):
  1. Prints the current status of your hash-chained ledger
     (reports/blockchain_ledger.csv) - should be CLEAN.
  2. Simulates an attacker directly editing one stored record's 'data'
     field on disk (e.g. someone opening the CSV and changing a value).
  3. Re-runs the exact same integrity check your project already ships
     with (blockchain_modules/recovery_system.py) to prove the
     tampering is detected and the ledger is auto-restored from the
     verified backup.

HOW TO RUN
    cd Finalyear_project_code
    python attacks/test_tampering_attack.py

WHAT TO SCREENSHOT FOR YOUR REPORT
  - The "BEFORE ATTACK" block (status CLEAN).
  - The line showing the row you changed, old vs new 'data' value.
  - The "AFTER ATTACK" block (status TAMPERED / RECOVERED) and the
    tampered block index it reports.
  - Open blockchain_data/recovery_log.csv afterwards to show the
    permanent audit trail entry this created.
"""

import os
import sys
import shutil
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import REPORTS_DIR, BLOCKCHAIN_DIR
from blockchain_modules import recovery_system

LEDGER_PATH = os.path.join(REPORTS_DIR, "blockchain_ledger.csv")
BACKUP_PATH = os.path.join(BLOCKCHAIN_DIR, "ledger_backup.csv")


def banner(title):
    print("\n" + "=" * 60)
    print(f"  {title}")
    print("=" * 60)


def main():
    if not os.path.exists(LEDGER_PATH):
        print(f"No ledger found at {LEDGER_PATH}. Run the main project "
              f"at least once first so it has some blocks to attack.")
        return

    # Make sure there's a known-good backup to recover from, same as a
    # normal run of the project would do.
    banner("STEP 0: BASELINE CHECK (before any attack)")
    result = recovery_system.run_recovery_check(LEDGER_PATH)
    print(f"Ledger status : {result['status']}")

    if not os.path.exists(BACKUP_PATH):
        print("No backup existed yet - one was just created by the check above.")

    df = pd.read_csv(LEDGER_PATH)
    if df.empty:
        print("Ledger is empty, nothing to tamper with.")
        return

    # Attack a row (last one is easiest to see, but any row works and
    # breaks every hash after it too, since each block links to the
    # previous block's hash).
    target_row = len(df) - 1
    original_value = df.loc[target_row, "data"]

    banner("STEP 1: SIMULATED ATTACK - editing a stored record on disk")
    print(f"Target block index : {target_row}")
    print(f"Original data hash : {original_value}")

    tampered_value = "ATTACKER_MODIFIED_" + str(original_value)[:20]
    df.loc[target_row, "data"] = tampered_value
    df.to_csv(LEDGER_PATH, index=False)

    print(f"Tampered data hash : {tampered_value}")
    print("(This simulates an attacker opening the ledger CSV directly, "
          "or a compromised process rewriting one field, WITHOUT going "
          "through the project's normal hashing code.)")

    banner("STEP 2: RUNNING YOUR PROJECT'S INTEGRITY CHECK")
    is_clean, tampered_indices = recovery_system.verify_chain_integrity(LEDGER_PATH)
    print(f"Chain clean?        : {is_clean}")
    print(f"Tampered indices    : {tampered_indices}")

    result = recovery_system.run_recovery_check(LEDGER_PATH)
    print(f"\nFinal status        : {result['status']}")
    print(f"Auto-recovered?     : {result['recovered']}")
    if result["recovered"]:
        print("The ledger has been automatically restored from "
              "blockchain_data/ledger_backup.csv.")

    banner("RESULT")
    if not is_clean and result["recovered"]:
        print("PASS: tampering was detected via SHA-256 mismatch and the "
              "ledger self-healed. See blockchain_data/recovery_log.csv "
              "for the permanent audit entry.")
    elif not is_clean:
        print("Tampering detected, but no backup was available to recover "
              "from (this only happens on a brand-new project with no "
              "prior clean run).")
    else:
        print("UNEXPECTED: tampering was not detected. Check that "
              "verify_chain_integrity() is comparing the right columns.")


if __name__ == "__main__":
    main()
