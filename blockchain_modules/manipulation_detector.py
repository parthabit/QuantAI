"""
Feature 6: REAL-TIME BLOCKCHAIN MARKET MANIPULATION DETECTOR
------------------------------------------------------------------
A trust-aware anomaly module that scans the most recent price + sentiment
history (already computed by FINAL YEAR PROJ.py as `df_merged`) for the
three classic manipulation signatures, and cross-checks them against the
blockchain Trust Score so alerts are prioritised by how much they should
actually be trusted:

  1. SPOOFING / ABNORMAL PRICE MOVE - today's daily return is a large
     statistical outlier (z-score) compared to the last 30 trading days.
  2. PUMP-AND-DUMP - a strong multi-day price run-up immediately followed
     by the model predicting a sharp reversal.
  3. SENTIMENT ATTACK - the sentiment score jumps far more than its
     recent volatility would suggest, without a matching move in price
     (a classic sign of coordinated fake news / social-media pumping).

Every alert is written to blockchain_data/manipulation_alerts.csv so a
full history of suspicious activity is kept (and can be cross-referenced
against the tamper-aware recovery log and the smart-contract ledger).
"""

import os
import numpy as np
import pandas as pd
from datetime import datetime

from config import BLOCKCHAIN_DIR

ALERTS_LOG = os.path.join(BLOCKCHAIN_DIR, "manipulation_alerts.csv")

PRICE_ZSCORE_THRESHOLD = 2.5
PUMP_RUN_UP_THRESHOLD = 0.06      # 6% cumulative rise over the lookback window
SENTIMENT_ZSCORE_THRESHOLD = 2.5
LOOKBACK_DAYS = 30


def _log_alerts(stock: str, alerts: list):
    if not alerts:
        return
    rows = [{
        "Timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "Stock": stock,
        "Alert_Type": a["type"],
        "Severity": a["severity"],
        "Details": a["details"],
    } for a in alerts]

    df_new = pd.DataFrame(rows)
    if os.path.exists(ALERTS_LOG):
        df = pd.read_csv(ALERTS_LOG)
        df = pd.concat([df, df_new], ignore_index=True)
    else:
        df = df_new
    df.to_csv(ALERTS_LOG, index=False)


def detect(stock: str, df_merged: pd.DataFrame, trust_score: float) -> list:
    """
    Scans df_merged (must contain 'Return' and 'Sentiment' columns, most
    recent row last) for manipulation patterns. Returns a list of alert
    dicts (empty list = nothing suspicious found).
    """
    window = df_merged.tail(LOOKBACK_DAYS).copy()
    alerts = []

    if len(window) < 5:
        return alerts  # not enough history to judge anything yet

    returns = window["Return"].dropna()
    if len(returns) >= 3 and returns.std() > 0:
        latest_return = returns.iloc[-1]
        z = abs(latest_return - returns.mean()) / returns.std()
        if z > PRICE_ZSCORE_THRESHOLD:
            severity = "HIGH" if trust_score < 0.5 else "MEDIUM"
            alerts.append({
                "type": "SPOOFING_ABNORMAL_PRICE_MOVE",
                "severity": severity,
                "details": f"Return z-score={z:.2f} (threshold {PRICE_ZSCORE_THRESHOLD})",
            })

    cumulative_run_up = (window["Close"].iloc[-1] / window["Close"].iloc[0]) - 1
    if cumulative_run_up > PUMP_RUN_UP_THRESHOLD and len(returns) >= 2 and returns.iloc[-1] < 0:
        severity = "HIGH" if trust_score < 0.5 else "MEDIUM"
        alerts.append({
            "type": "PUMP_AND_DUMP_SUSPECTED",
            "severity": severity,
            "details": f"{cumulative_run_up*100:.2f}% run-up over {len(window)} days, followed by a reversal",
        })

    sentiment = window["Sentiment"].dropna()
    if len(sentiment) >= 3 and sentiment.std() > 0:
        latest_sentiment = sentiment.iloc[-1]
        sz = abs(latest_sentiment - sentiment.mean()) / sentiment.std()
        price_move = abs(returns.iloc[-1]) if len(returns) else 0
        if sz > SENTIMENT_ZSCORE_THRESHOLD and price_move < 0.01:
            severity = "HIGH" if trust_score < 0.5 else "MEDIUM"
            alerts.append({
                "type": "SENTIMENT_ATTACK_SUSPECTED",
                "severity": severity,
                "details": f"Sentiment z-score={sz:.2f} with negligible matching price move ({price_move*100:.2f}%)",
            })

    _log_alerts(stock, alerts)
    return alerts
