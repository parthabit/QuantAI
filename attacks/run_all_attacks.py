"""
run_all_attacks.py
--------------------
Runs BOTH attack demonstrations in one go, in the right order:

  1. Prediction-Record Tampering (test_tampering_attack.py)
  2. Replay Attack (test_replay_attack.py) - run TWICE, because the
     first submission of a payload is legitimately new, and only the
     second identical submission is a genuine replay.

HOW TO RUN
    cd Finalyear_project_code
    python attacks/run_all_attacks.py

This just calls the two individual scripts' main() functions in
sequence - see test_tampering_attack.py and test_replay_attack.py if
you want to run either one on its own instead.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from attacks import test_tampering_attack
from attacks import test_replay_attack


def banner(title):
    print("\n" + "#" * 70)
    print(f"#  {title}")
    print("#" * 70)


def main():
    banner("ATTACK 1 / 2 : PREDICTION-RECORD TAMPERING")
    test_tampering_attack.main()

    banner("ATTACK 2 / 2 : REPLAY ATTACK  (run 1 of 2 - establishes the payload)")
    test_replay_attack.main()

    banner("ATTACK 2 / 2 : REPLAY ATTACK  (run 2 of 2 - this IS the actual replay)")
    test_replay_attack.main()

    banner("ALL DEMOS COMPLETE")
    print("Check blockchain_data/recovery_log.csv for the tampering audit trail,")
    print("and the tail of blockchain_data/smart_contract_ledger.csv for the")
    print("REJECTED_REPLAY row from the second replay run above.")


if __name__ == "__main__":
    main()
