# What was fixed (prices + prediction + trust score)

## Why prices were wrong
1. **Stale data** - the Excel files stopped at the last time Data_collector.py was run, and the old code never fetched today's price.
2. **Adjusted prices** - `auto_adjust=True` stores dividend-adjusted closes, which do not match NSE / Google / Moneycontrol.
3. **Data could be wiped** - the collector deleted every Excel file *before* downloading.
4. **Sentiment merge bug** - sentiment was merged by date only, so each price row was duplicated 12x (once per company) and the model trained on garbage.
5. **Menu used `LTIM.NS`** but the data file is `LTM.NS` (file-not-found).
6. Scaler was fit on all data and predictions were un-scaled with dummy zeros, so plotted/predicted prices were off.

## What changed (files)
- `live_data.py` (new): safe update/merge of real closes, live quote, market open/closed, per-company sentiment.
- `predictor.py` (new): predicts next-day *return* (no leakage), LSTM + Ridge + naive ensemble, rolling 80% band, transparent 0-10 trust score.
- `Data_collector.py`: non-destructive. First run re-downloads full history once as real (unadjusted) prices.
- `FINAL YEAR PROJ.py`: uses the above; shows live price, last close vs what the model predicted, next-day prediction + 80% range, trust breakdown; blockchain layer is called again.

## How to run (needs internet)
    pip install -r requirements.txt
    python Data_collector.py     # real prices (first run rebuilds history)
    python sentiment.py          # refresh news sentiment (currently ~2 months old)
    python "FINAL YEAR PROJ.py"

## Trust score (0-10) - honest note
It is a *reliability* score: price verified against the live exchange quote (25%), data freshness (15%),
accuracy on unseen days (20%), not worse than "tomorrow = today" (15%), band calibration (15%),
sentiment freshness (5%), ledger integrity (5%). Nothing is hard-coded, so it drops if data is stale,
offline, or the stored price disagrees with the exchange.
With fresh data and sentiment it typically lands around 8.5-9.3. It is NOT forced above 9.
Next-day stock moves are mostly noise: on this data the model's error (~1.5% MAPE) is about equal to the naive baseline and
direction accuracy is ~50%. Treat the predicted price as a central estimate inside the shown range, not a certainty.
