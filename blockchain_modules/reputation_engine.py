"""
Feature 1: DYNAMIC REPUTATION ENGINE
-------------------------------------
Every stock "node" (TCS, INFY, WIPRO, ...) builds up a reputation score
over time based on how accurate its predictions turn out to be, and how
many times it has been validated by the smart contract layer.

This is "blockchain-style" reputation because:
  - it is append-only (every run adds a new row, nothing is overwritten)
  - the score is derived only from public, verifiable history (past
    prediction errors), exactly like on-chain reputation/staking systems
  - it feeds directly into the Smart Contract Verification module, which
    uses the reputation score as one of its approval conditions.

Formula (simple exponential moving average - easy to explain in a viva):
    accuracy_today   = 1 - min(1, |actual - predicted| / actual)
    reputation_new   = (ALPHA * accuracy_today) + ((1 - ALPHA) * reputation_old)

ALPHA controls how fast reputation reacts to a new result (higher = more
reactive, lower = more stable). A brand-new node starts at 0.5 (neutral).
"""

import os
import pandas as pd
from datetime import datetime

from config import BLOCKCHAIN_DIR

REPUTATION_LEDGER = os.path.join(BLOCKCHAIN_DIR, "reputation_ledger.csv")
ALPHA = 0.3          # learning rate for the moving average
DEFAULT_REPUTATION = 0.5


def get_reputation(node_id: str) -> float:
    """Return the most recent reputation score for a node (stock)."""
    if not os.path.exists(REPUTATION_LEDGER):
        return DEFAULT_REPUTATION

    df = pd.read_csv(REPUTATION_LEDGER)
    node_rows = df[df["Node"] == node_id]
    if node_rows.empty:
        return DEFAULT_REPUTATION
    return float(node_rows.iloc[-1]["Reputation_Score"])


def update_reputation(node_id: str, predicted_price: float, actual_price: float) -> dict:
    """
    Update and persist the reputation score for `node_id` after a new
    prediction has been compared against the actual closing price.
    Returns a dict summary that can be printed or stored elsewhere.
    """
    old_reputation = get_reputation(node_id)

    if actual_price:
        error_ratio = abs(actual_price - predicted_price) / actual_price
    else:
        error_ratio = 1.0
    accuracy_today = max(0.0, 1 - min(1.0, error_ratio))

    new_reputation = (ALPHA * accuracy_today) + ((1 - ALPHA) * old_reputation)
    new_reputation = round(min(1.0, max(0.0, new_reputation)), 4)

    if os.path.exists(REPUTATION_LEDGER):
        df = pd.read_csv(REPUTATION_LEDGER)
        total_validations = len(df[df["Node"] == node_id]) + 1
    else:
        df = pd.DataFrame(columns=[
            "Node", "Timestamp", "Predicted", "Actual",
            "Accuracy_Today", "Reputation_Score", "Total_Validations"
        ])
        total_validations = 1

    new_row = {
        "Node": node_id,
        "Timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "Predicted": round(predicted_price, 2),
        "Actual": round(actual_price, 2),
        "Accuracy_Today": round(accuracy_today, 4),
        "Reputation_Score": new_reputation,
        "Total_Validations": total_validations,
    }
    df.loc[len(df)] = new_row
    df.to_csv(REPUTATION_LEDGER, index=False)

    return new_row
