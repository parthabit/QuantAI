"""
Feature 4: SELF-EVOLVING BLOCKCHAIN TRUST INTELLIGENCE
---------------------------------------------------------
Combines three signals into one adaptive "Trust Intelligence Score",
and the WEIGHT given to each signal evolves over time based on which
one has been the best predictor of actual accuracy so far. This is the
"self-evolving" part - the formula literally rewrites its own weights
after every run.

The three signals:
  1. Consistency   - are recent prediction errors stable, or wildly
                      swinging run to run? (low rolling std = trustworthy)
  2. Anomaly score - is today's error a shock compared to the recent
                      pattern (z-score)? A large shock lowers trust.
  3. Reputation    - the node's long-term Dynamic Reputation Engine
                      score (Feature 1).

score = w_consistency * consistency
      + w_anomaly      * (1 - anomaly)
      + w_reputation   * reputation

After each run we nudge whichever weight was most aligned with the
actual outcome slightly upward (learning_rate), then renormalise all
three weights back to sum to 1. Weights are saved to
blockchain_data/trust_weights.json so they persist and keep evolving
across every future run.
"""

import os
import json
import numpy as np
import pandas as pd
from datetime import datetime

from config import BLOCKCHAIN_DIR

TRUST_LOG = os.path.join(BLOCKCHAIN_DIR, "trust_intelligence_log.csv")
WEIGHTS_FILE = os.path.join(BLOCKCHAIN_DIR, "trust_weights.json")
LEARNING_RATE = 0.02
HISTORY_WINDOW = 10


def _load_weights() -> dict:
    if os.path.exists(WEIGHTS_FILE):
        with open(WEIGHTS_FILE, "r") as f:
            return json.load(f)
    return {"consistency": 1 / 3, "anomaly": 1 / 3, "reputation": 1 / 3}


def _save_weights(weights: dict):
    with open(WEIGHTS_FILE, "w") as f:
        json.dump(weights, f, indent=2)


def _recent_errors(node_id: str) -> np.ndarray:
    if not os.path.exists(TRUST_LOG):
        return np.array([])
    df = pd.read_csv(TRUST_LOG)
    df = df[df["Node"] == node_id].tail(HISTORY_WINDOW)
    return df["Error_Pct"].values if not df.empty else np.array([])


def update_trust_intelligence(node_id: str, actual_price: float, predicted_price: float,
                               reputation_score: float) -> dict:
    """Compute the evolving trust score for this run and update the weights."""
    error_pct = 0.0 if not actual_price else abs(actual_price - predicted_price) / actual_price * 100
    history = _recent_errors(node_id)

    # 1. Consistency: inverse of the rolling std-dev of recent errors (0..1)
    if len(history) >= 2:
        consistency = float(np.clip(1 - (np.std(history) / 20.0), 0, 1))
    else:
        consistency = 0.5  # not enough history yet -> neutral

    # 2. Anomaly: how many std-devs today's error is from the recent mean
    if len(history) >= 2 and np.std(history) > 0:
        z = abs(error_pct - np.mean(history)) / np.std(history)
        anomaly = float(np.clip(z / 3.0, 0, 1))   # 0 = normal, 1 = extreme anomaly
    else:
        anomaly = 0.0

    weights = _load_weights()
    trust_score = (
        weights["consistency"] * consistency +
        weights["anomaly"] * (1 - anomaly) +
        weights["reputation"] * reputation_score
    )
    trust_score = float(np.clip(trust_score, 0, 1))

    # --- "self-evolving" step: reward whichever signal best matches outcome ---
    actual_accuracy = max(0.0, 1 - min(1.0, error_pct / 100))
    signal_values = {
        "consistency": consistency,
        "anomaly": 1 - anomaly,
        "reputation": reputation_score,
    }
    best_signal = min(signal_values, key=lambda k: abs(signal_values[k] - actual_accuracy))
    weights[best_signal] += LEARNING_RATE
    total = sum(weights.values())
    weights = {k: round(v / total, 4) for k, v in weights.items()}
    _save_weights(weights)

    record = {
        "Node": node_id,
        "Timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "Error_Pct": round(error_pct, 4),
        "Consistency": round(consistency, 4),
        "Anomaly": round(anomaly, 4),
        "Reputation": reputation_score,
        "Trust_Intelligence_Score": round(trust_score, 4),
        "Weight_Consistency": weights["consistency"],
        "Weight_Anomaly": weights["anomaly"],
        "Weight_Reputation": weights["reputation"],
    }


    if os.path.exists(TRUST_LOG):
        df = pd.read_csv(TRUST_LOG)
        df.loc[len(df)] = record
    else:
        df = pd.DataFrame([record])
    df.to_csv(TRUST_LOG, index=False)

    return record
