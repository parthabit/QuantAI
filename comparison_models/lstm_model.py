"""
BENCHMARK MODEL 2: PLAIN LSTM
--------------------------------
A standard single-feature LSTM (uses ONLY the closing price - no
sentiment, no blockchain trust score). This is the same architecture as
the "Baseline LSTM" already built inside FINAL YEAR PROJ.py, pulled out
here as its own reusable function purely so it can be benchmarked
side-by-side with ARIMA, Bi-LSTM, and the proposed hybrid model.

Usage:
    from comparison_models.lstm_model import run_lstm
    metrics = run_lstm(close_prices)
"""

import os
import sys
import time
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sklearn.preprocessing import MinMaxScaler
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from keras.models import Sequential
from keras.layers import Dense, LSTM, Input
from keras.optimizers import Adam

TIMESTEP = 20
EPOCHS = 30
BATCH_SIZE = 16


def _make_windows(dataset, timestep=TIMESTEP):
    X, Y = [], []
    for i in range(timestep, len(dataset)):
        X.append(dataset[i - timestep:i, 0])
        Y.append(dataset[i, 0])
    return np.array(X), np.array(Y)


def run_lstm(close_prices: np.ndarray, train_ratio: float = 0.85) -> dict:
    data = np.array(close_prices).reshape(-1, 1)
    scaler = MinMaxScaler(feature_range=(0, 1))
    scaled = scaler.fit_transform(data)

    train_len = int(len(scaled) * train_ratio)
    train_data, test_data = scaled[:train_len], scaled[train_len:]

    X_train, y_train = _make_windows(train_data)
    X_test, y_test = _make_windows(test_data)
    X_train = X_train.reshape(X_train.shape[0], X_train.shape[1], 1)
    X_test = X_test.reshape(X_test.shape[0], X_test.shape[1], 1)

    model = Sequential([
        Input(shape=(TIMESTEP, 1)),
        LSTM(64, return_sequences=True),
        LSTM(64),
        Dense(1)
    ])
    model.compile(optimizer=Adam(learning_rate=0.001), loss="mean_squared_error")

    start = time.time()
    model.fit(X_train, y_train, epochs=EPOCHS, batch_size=BATCH_SIZE, verbose=0)
    pred_scaled = model.predict(X_test, verbose=0)
    latency = time.time() - start

    predictions = scaler.inverse_transform(pred_scaled).flatten()
    actual = scaler.inverse_transform(y_test.reshape(-1, 1)).flatten()

    mae = mean_absolute_error(actual, predictions)
    rmse = np.sqrt(mean_squared_error(actual, predictions))
    mape = np.mean(np.abs((actual - predictions) / actual)) * 100
    r2 = r2_score(actual, predictions)
    accuracy = max(0, 100 - mape)

    return {
        "Model": "LSTM (plain)",
        "MAE": round(mae, 4),
        "RMSE": round(rmse, 4),
        "MAPE": round(mape, 4),
        "R2_Score": round(r2, 4),
        "Accuracy_%": round(accuracy, 2),
        "Latency_Sec": round(latency, 4),
        "predictions": predictions,
        "actual": actual,
    }
