"""
BENCHMARK MODEL 1: ARIMA
--------------------------
Classic statistical time-series model. Uses ONLY the closing price
(no sentiment, no blockchain trust score, no technical indicators) and
has no concept of "learning from many examples" the way a neural network
does - it fits a fixed statistical formula to the series. This is the
simplest, most common baseline in stock-prediction research papers,
which is exactly why it is included here for comparison.

Usage:
    from comparison_models.arima_model import run_arima
    metrics, predictions = run_arima(close_prices)
"""

import os
import sys
import time
import warnings
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
warnings.filterwarnings("ignore")

from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from statsmodels.tsa.arima.model import ARIMA

ARIMA_ORDER = (5, 1, 0)   # (p, d, q) - a standard, simple starting point


def run_arima(close_prices: np.ndarray, train_ratio: float = 0.85) -> dict:
    """
    close_prices: 1-D array of closing prices in chronological order.
    Returns a dict of metrics + latency + the raw predictions, so
    run_comparison.py can log everything to Excel.
    """
    n = len(close_prices)
    train_len = int(n * train_ratio)
    train, test = close_prices[:train_len], close_prices[train_len:]

    start = time.time()
    model = ARIMA(train, order=ARIMA_ORDER)
    fitted = model.fit()
    forecast = fitted.forecast(steps=len(test))
    latency = time.time() - start

    mae = mean_absolute_error(test, forecast)
    rmse = np.sqrt(mean_squared_error(test, forecast))
    mape = np.mean(np.abs((test - forecast) / test)) * 100
    r2 = r2_score(test, forecast)
    accuracy = max(0, 100 - mape)

    return {
        "Model": "ARIMA",
        "MAE": round(mae, 4),
        "RMSE": round(rmse, 4),
        "MAPE": round(mape, 4),
        "R2_Score": round(r2, 4),
        "Accuracy_%": round(accuracy, 2),
        "Latency_Sec": round(latency, 4),
        "predictions": forecast,
        "actual": test,
    }
