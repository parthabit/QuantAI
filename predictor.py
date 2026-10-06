"""
predictor.py
------------
More accurate + honest prediction engine.

Problems in the old model (and the fix)
  1. It predicted the ABSOLUTE price after MinMax-scaling the whole history
     (test data leaked into the scaler, and recent prices fell outside the
     0-1 range). Fix: predict the next-day RETURN, scalers fit on train only.
  2. Un-scaling used dummy zeros / stale values for the other features, which
     produced wrong prices in the plot. Fix: price = last_close * exp(return).
  3. Features were just Close/Sentiment/MA7. Fix: returns, MA ratios, RSI,
     volatility, sentiment (neutral if stale instead of silently re-using
     months-old values).
  4. A single LSTM is noisy on ~400 rows. Fix: LSTM + Ridge + "no-change"
     ensemble weighted on a validation set, so it can never be much worse
     than the naive baseline.
  5. Trust score was clipped to 0.95 and could not be explained. Fix: a
     transparent 0-10 score built from measurable components.
"""

import os
import numpy as np
import pandas as pd

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "3")

from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler

TIMESTEP = 20
FEATURES = ["ret1", "ret2", "ret3", "ret5", "ma7r", "ma14r", "rsi", "vol10", "sent", "sent3"]


# ------------------------------------------------------------------ features
def build_features(prices, sentiment=None):
    """prices: DataFrame(Date, Close). sentiment: DataFrame(Date, Sentiment) or None.
    Returns (feature_df, sentiment_age_days)."""
    df = prices[["Date", "Close"]].copy().reset_index(drop=True)
    c = df["Close"]
    lr = np.log(c).diff()
    df["ret1"] = lr
    df["ret2"] = lr.shift(1)
    df["ret3"] = lr.shift(2)
    df["ret5"] = lr.rolling(5).sum()
    df["ma7r"] = c / c.rolling(7).mean() - 1
    df["ma14r"] = c / c.rolling(14).mean() - 1
    delta = c.diff()
    gain = delta.clip(lower=0).rolling(14).mean()
    loss = (-delta.clip(upper=0)).rolling(14).mean()
    df["rsi"] = (100 - 100 / (1 + gain / loss.replace(0, np.nan))).fillna(50) / 100
    df["vol10"] = lr.rolling(10).std()

    sent_age = None
    if sentiment is not None and len(sentiment):
        s = sentiment.groupby("Date")["Sentiment"].mean().reset_index()
        df = df.merge(s, on="Date", how="left")
        sent_age = int((df["Date"].iloc[-1] - s["Date"].max()).days)
        # carry forward at most 3 days; anything older is treated as neutral
        df["sent"] = df["Sentiment"].ffill(limit=3).fillna(0.0)
    else:
        df["sent"] = 0.0
    df["sent3"] = df["sent"].rolling(3, min_periods=1).mean()

    df["target"] = df["ret1"].shift(-1)          # next-day log return
    df = df.dropna(subset=FEATURES).reset_index(drop=True)
    return df, sent_age


def _windows(X, y, ts):
    xs, ys = [], []
    for i in range(ts - 1, len(X)):
        xs.append(X[i - ts + 1:i + 1])
        ys.append(y[i])
    return np.array(xs), np.array(ys)


# --------------------------------------------------------------------- model
def _build_lstm(model_type, n_feat):
    from keras.models import Sequential
    from keras.layers import LSTM, Dense, Input, Dropout
    from keras.optimizers import Adam
    m = Sequential([Input(shape=(TIMESTEP, n_feat))])
    if model_type == "light":
        m.add(LSTM(24))
    else:
        m.add(LSTM(64, return_sequences=True))
        m.add(Dropout(0.2))
        m.add(LSTM(32))
    m.add(Dropout(0.1))
    m.add(Dense(1))
    m.compile(optimizer=Adam(0.002), loss="huber")
    return m


def run_prediction(prices, sentiment=None, model_type="deep", seed=42):
    import tensorflow as tf
    from keras.callbacks import EarlyStopping
    tf.keras.utils.set_random_seed(seed)

    feat, sent_age = build_features(prices, sentiment)
    if len(feat) < TIMESTEP + 60:
        raise ValueError("Not enough history (need at least ~80 trading days).")

    last_known = feat.iloc[-1]                       # latest completed close
    train_part = feat.dropna(subset=["target"]).reset_index(drop=True)

    n = len(train_part)
    i_tr, i_va = int(n * 0.70), int(n * 0.85)

    Xf = train_part[FEATURES].values
    y = train_part["target"].values
    sx = StandardScaler().fit(Xf[:i_tr])             # train only -> no leakage
    y_sd = y[:i_tr].std() or 1e-3
    Xs = sx.transform(Xf)

    # ---- LSTM on windows
    Xw, yw = _windows(Xs, y / y_sd, TIMESTEP)
    off = TIMESTEP - 1                               # window k ends at row k+off
    tr_end, va_end = i_tr - off, i_va - off
    lstm = _build_lstm(model_type, len(FEATURES))
    lstm.fit(Xw[:tr_end], yw[:tr_end], validation_data=(Xw[tr_end:va_end], yw[tr_end:va_end]),
             epochs=80, batch_size=16, verbose=0,
             callbacks=[EarlyStopping(patience=10, restore_best_weights=True)])
    p_lstm = lstm.predict(Xw, verbose=0).ravel() * y_sd           # aligned to rows off..n-1
    rows = np.arange(off, n)

    # ---- Ridge on single-day features
    ridge = Ridge(alpha=50.0).fit(Xs[:i_tr], y[:i_tr])
    p_ridge = ridge.predict(Xs)[rows]
    y_al = y[rows]
    va = (rows >= i_tr) & (rows < i_va)
    te = rows >= i_va

    # ---- ensemble weights from validation MAE (naive "0 return" is a member)
    cands = {"lstm": p_lstm, "ridge": p_ridge, "naive": np.zeros_like(p_lstm)}
    inv = {k: 1.0 / (np.mean(np.abs(v[va] - y_al[va])) + 1e-9) for k, v in cands.items()}
    tot = sum(inv.values())
    w = {k: v / tot for k, v in inv.items()}
    p_ens = sum(w[k] * cands[k] for k in cands)

    # ---- test metrics in PRICE space (predict close[t+1] from data up to t)
    close_t = train_part["Close"].values[rows]
    actual_next = close_t * np.exp(y_al)
    pred_next = close_t * np.exp(p_ens)
    naive_next = close_t
    def mape(a, p): return float(np.mean(np.abs((a - p) / a)) * 100)
    a, p, nv = actual_next[te], pred_next[te], naive_next[te]
    mae = float(np.mean(np.abs(a - p)))
    rmse = float(np.sqrt(np.mean((a - p) ** 2)))
    m_mape, naive_mape = mape(a, p), mape(a, nv)
    dir_acc = float(np.mean(np.sign(p_ens[te]) == np.sign(y_al[te])) * 100)
    ss_res, ss_tot = np.sum((a - p) ** 2), np.sum((a - a.mean()) ** 2)
    r2 = float(1 - ss_res / ss_tot)

    # ---- 80% prediction band: rolling conformal. For every test day the band
    # uses ONLY the previous 40 residuals, so coverage is measured honestly
    # out-of-sample and the band adapts when volatility changes.
    resid = y_al - p_ens
    W = 40
    te_idx = np.where(te)[0]
    hits = []
    for k in te_idx:
        past = resid[max(0, k - W):k]
        lo, hi = np.quantile(past, [0.10, 0.90])
        hits.append(lo <= resid[k] <= hi)
    coverage = float(np.mean(hits) * 100)
    q_lo, q_hi = np.quantile(resid[-W:], [0.10, 0.90])

    # ---- the two predictions we show the user
    def predict_from(idx_end):
        """Return ensemble log-return forecast using data up to row idx_end (full feature frame)."""
        sub = feat.iloc[:idx_end + 1]
        xs = sx.transform(sub[FEATURES].values)
        pl = lstm.predict(xs[-TIMESTEP:].reshape(1, TIMESTEP, -1), verbose=0)[0, 0] * y_sd
        pr = ridge.predict(xs[-1:])[0]
        return w["lstm"] * pl + w["ridge"] * pr

    last_idx = len(feat) - 1
    ret_next = predict_from(last_idx)
    ret_back = predict_from(last_idx - 1)            # forecast made one day earlier for the last close
    last_close = float(last_known["Close"])
    prev_close = float(feat["Close"].iloc[-2])

    return {
        "last_close": last_close,
        "last_date": pd.to_datetime(last_known["Date"]),
        "backtest_pred_last_close": prev_close * float(np.exp(ret_back)),
        "next_pred": last_close * float(np.exp(ret_next)),
        "next_lo": last_close * float(np.exp(ret_next + q_lo)),
        "next_hi": last_close * float(np.exp(ret_next + q_hi)),
        "metrics": {"MAE": mae, "RMSE": rmse, "MAPE": m_mape, "Naive_MAPE": naive_mape,
                    "R2": r2, "Direction_Acc": dir_acc, "Band_Coverage": coverage,
                    "Accuracy": 100 - m_mape},
        "weights": w, "sentiment_age_days": sent_age, "feat": feat,
        "test_dates": feat["Date"].values[rows + 1][te], "test_pred": p, "test_actual": a,
        "n_train": int(i_tr), "n_test": int(te.sum()),
    }


# --------------------------------------------------------------- trust score
def _business_gap(d_from, d_to):
    return max(0, int(np.busday_count(pd.to_datetime(d_from).date(), pd.to_datetime(d_to).date())))


def verify_price(last_close, last_date, live, market):
    """Cross-check the stored price against the exchange quote.
    Returns (score 0-1, message)."""
    if not live:
        return 0.3, "no live quote available (offline?) - price NOT cross-checked"
    diff = abs(live["price"] - last_close) / last_close
    if market == "CLOSED":
        # after the close the last traded price must match the stored close
        if diff <= 0.005:
            return 1.0, f"stored close matches exchange quote (diff {diff*100:.2f}%)"
        return 0.2, f"MISMATCH: stored close {last_close:.2f} vs live {live['price']:.2f}"
    if diff <= 0.20:  # NSE circuit limits keep intraday moves inside +/-20%
        return 1.0, f"live quote plausible vs last close (diff {diff*100:.2f}%)"
    return 0.2, f"live quote {live['price']:.2f} looks wrong vs last close {last_close:.2f}"


def compute_trust_score(result, refreshed, live, market, ledger_ok=True):
    """
    Transparent 0-10 RELIABILITY score. Every part is measured, nothing is
    hard-coded, and a bad stock / stale data / mismatched price lowers it.

      Price verified vs exchange   25%  stored price == live NSE quote
      Data freshness               15%  latest row = latest exchange session
      Accuracy (unseen test data)  20%  100-MAPE mapped 95%->0 .. 100%->10
      Not worse than naive         15%  MAPE <= 'tomorrow = today' MAPE
      Band calibration             15%  the 80% band really holds ~80%
      Sentiment freshness           5%
      Ledger integrity             5%
    """
    m = result["metrics"]
    ver, ver_msg = verify_price(result["last_close"], result["last_date"], live, market)

    ref_date = live["trade_date"] if live and live.get("trade_date") is not None else None
    if ref_date is None:
        fresh = 0.5
    else:
        gap = _business_gap(result["last_date"], ref_date)
        fresh = np.clip(1 - 0.34 * gap, 0, 1)
    if not refreshed:
        fresh *= 0.6

    acc = float(np.clip((m["Accuracy"] - 95) / 5, 0, 1))
    skill = float(np.clip(1 - 2 * max(0.0, m["MAPE"] / max(m["Naive_MAPE"], 1e-9) - 1), 0, 1))
    calib = float(np.clip(1 - abs(m["Band_Coverage"] - 80) / 30, 0, 1))
    age = result["sentiment_age_days"]
    sent = 0.5 if age is None else float(np.clip(1 - max(0, age - 3) / 60, 0.2, 1))
    ledger = 1.0 if ledger_ok else 0.0

    parts = {"Price verified": (0.25, ver), "Data freshness": (0.15, fresh),
             "Accuracy": (0.20, acc), "Not worse than naive": (0.15, skill),
             "Band calibration": (0.15, calib), "Sentiment freshness": (0.05, sent),
             "Ledger integrity": (0.05, ledger)}
    score = 10 * sum(w * v for w, v in parts.values())
    return float(score), {k: round(10 * v, 2) for k, (w, v) in parts.items()}, ver_msg
