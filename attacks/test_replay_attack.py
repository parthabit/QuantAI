"""
test_replay_attack.py
-----------------------

"Replay Attack: Tests whether an old or previously submitted prediction
can be reused without being detected."

WHAT THIS SCRIPT DOES
  Takes a prediction record that has ALREADY been submitted and approved
  once (row 0 of blockchain_data/smart_contract_ledger.csv), and submits
  the exact same (stock, predicted, actual, reputation) payload to the
  smart contract's verify function a second time - as an attacker would
  if they intercepted and resent an old, legitimate transaction.

RUN THIS TWICE, ONCE BEFORE AND ONCE AFTER THE FIX
  1. Run it now, against the ORIGINAL smart_contract.py:
          attacks/test_replay_attack.py
     -> You should see the replay get ACCEPTED again with a brand new
        TxIndex, proving the system currently has NO replay protection.
        This is your "before" evidence.

  2. Apply the replay-guard patch (see SECURING_AGAINST_ATTACKS.md /
     the patched smart_contract.py), then run this script again:
          attacks/test_replay_attack.py
     -> You should now see it REJECTED with status REJECTED_REPLAY,
        because the contract recognises the payload hash has already
        been committed to the ledger. This is your "after" evidence.

WHAT TO SCREENSHOT FOR YOUR REPORT
  - The original row being replayed (Stock/Predicted/Actual/Reputation).
  - The "before fix" console output showing a second APPROVED entry.
  - The "after fix" console output showing REJECTED_REPLAY.
  - The tail of blockchain_data/smart_contract_ledger.csv in both cases.
"""

import os
import sys
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import BLOCKCHAIN_DIR
from blockchain_modules import smart_contract

LEDGER_PATH = os.path.join(BLOCKCHAIN_DIR, "smart_contract_ledger.csv")


def banner(title):
    print("\n" + "=" * 60)
    print(f"  {title}")
    print("=" * 60)


def main():
    if not os.path.exists(LEDGER_PATH):
        print(f"No smart contract ledger found at {LEDGER_PATH}. "
              f"Run the main project at least once first.")
        return

    df = pd.read_csv(LEDGER_PATH)
    if df.empty:
        print("Ledger is empty, nothing to replay.")
        return

    original = df.iloc[0]
    banner("STEP 1: THE ORIGINAL, LEGITIMATE TRANSACTION (row 0)")
    print(f"Stock              : {original['Stock']}")
    print(f"Predicted          : {original['Predicted']}")
    print(f"Actual             : {original['Actual']}")
    print(f"Reputation_At_Submit: {original['Reputation_At_Submit']}")
    print(f"Original TxIndex   : {original['TxIndex']}  Status: {original['Status']}")

    rows_before = len(pd.read_csv(LEDGER_PATH))

    banner("STEP 2: ATTACKER RESENDS THE SAME PAYLOAD (replay)")
    print("Calling smart_contract.submit_and_verify() again with the "
          "identical (stock, predicted, actual, reputation) values...")

    replayed_record = smart_contract.submit_and_verify(
        original["Stock"],
        float(original["Predicted"]),
        float(original["Actual"]),
        float(original["Reputation_At_Submit"]),
    )

    rows_after = len(pd.read_csv(LEDGER_PATH))

    banner("STEP 3: RESULT")
    print(f"New TxIndex        : {replayed_record['TxIndex']}")
    print(f"New Status         : {replayed_record['Status']}")
    print(f"Ledger rows before : {rows_before}   after: {rows_after}")

    if replayed_record["Status"] == "REJECTED_REPLAY":
        print("\nPASS: the replay was detected and rejected. Replay "
              "protection is active.")
    else:
        print("\nVULNERABLE: the replayed transaction was accepted "
              f"(status={replayed_record['Status']}) as if it were a "
              "brand new, independent prediction. No replay protection "
              "is currently active - this is the finding to report, and "
              "exactly what the patched smart_contract.py fixes.")


if __name__ == "__main__":
    main()
