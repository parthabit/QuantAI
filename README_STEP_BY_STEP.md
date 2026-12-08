# Blockchain-Enhanced Stock Prediction System — Full Guide

This project predicts stock closing prices using sentiment analysis + LSTM,
now extended with 6 blockchain features, and can be benchmarked against
ARIMA, plain LSTM, and plain Bi-LSTM.

Nothing in your original files was removed. Only additions were made,
plus 3 small, clearly-labelled fixes that were required to make the
project run correctly on any computer (explained in **Section 5**).

---

## 1. Project Structure

```
your-project-folder/
│
├── config.py                     # NEW - one place all paths are computed from (portability)
├── requirements.txt               # NEW - everything you need to pip install
├── README_STEP_BY_STEP.md         # NEW - this guide
│
├── Data_collector.py               # unchanged - downloads stock prices
├── sentiment.py                    # unchanged logic + 1 safety fallback added
├── generate_keys.py                # unchanged logic + path fix
├── auto_encrypt.py                 # unchanged logic + path fix
├── auto_decrypt.py                 # unchanged logic + path fix
├── FINAL YEAR PROJ.py              # unchanged logic + 6 new features wired in
├── RUN_ALL.py                      # unchanged logic + 2 missing steps added
│
├── blockchain_modules/             # NEW - the 6 blockchain features, 1 file each
│   ├── reputation_engine.py         # Feature 1: Dynamic Reputation Engine
│   ├── smart_contract.py            # Feature 2: Smart Contract Verification
│   ├── PredictionContract.sol       # optional real Solidity version of Feature 2
│   ├── ipfs_storage.py              # Feature 3: IPFS Decentralized Storage
│   ├── trust_intelligence.py        # Feature 4: Self-Evolving Trust Intelligence
│   ├── recovery_system.py           # Feature 5: Tamper-Aware Recovery System
│   ├── manipulation_detector.py     # Feature 6: Market Manipulation Detector
│   └── blockchain_integration.py    # runs all 6 together with 1 function call
│
├── comparison_models/              # NEW - benchmark models for your report
│   ├── arima_model.py
│   ├── lstm_model.py
│   ├── bilstm_model.py
│   └── run_comparison.py            # generates the comparison Excel file
│
├── data/                # created automatically - stock price Excel files
├── sentiment/            # you provide the LM dictionary here (see Section 4)
├── reports/              # created automatically - predictions + ledger
├── plots/                # created automatically - PNG charts
├── blockchain_data/       # NEW - created automatically - all 6 features' logs
└── comparison_reports/     # NEW - created automatically - comparison Excel files
```

---

## 2. What the 6 new blockchain features actually do

| # | Feature | File | What it produces |
|---|---------|------|-------------------|
| 1 | Dynamic Reputation Engine | `reputation_engine.py` | `blockchain_data/reputation_ledger.csv` — a running trust score per stock that rises/falls with prediction accuracy |
| 2 | Smart Contract Verification | `smart_contract.py` + `PredictionContract.sol` | `blockchain_data/smart_contract_ledger.csv` — an immutable, hash-chained record of every APPROVED/REJECTED prediction |
| 3 | IPFS Decentralized Storage | `ipfs_storage.py` | `blockchain_data/ipfs_store/*.json` + `ipfs_index.csv` — every report saved as a content-addressed file (its ID IS its hash) |
| 4 | Self-Evolving Trust Intelligence | `trust_intelligence.py` | `blockchain_data/trust_intelligence_log.csv` — a trust score that blends consistency + anomaly + reputation, with weights that adapt after every run |
| 5 | Tamper-Aware Recovery System | `recovery_system.py` | `blockchain_data/recovery_log.csv` + `ledger_backup.csv` — detects if the blockchain ledger was edited/corrupted and auto-restores it |
| 6 | Market Manipulation Detector | `manipulation_detector.py` | `blockchain_data/manipulation_alerts.csv` — flags spoofing, pump-and-dump, and sentiment-attack patterns |

All 6 run automatically, once per stock, whenever you run `FINAL YEAR PROJ.py`. You will see a
`BLOCKCHAIN INTELLIGENCE LAYER` block printed in the console (exact wording in Section 6).

**Important honesty note for your report:** Feature 2 (Smart Contract) and Feature 3 (IPFS) default
to lightweight local simulations so the project runs on any computer with zero setup (no Ethereum
wallet, no test-ETH, no IPFS daemon required). `PredictionContract.sol` is included so you can
optionally deploy the *real* Solidity contract on [Remix](https://remix.ethereum.org) (free,
browser-based) for a live demo/screenshot. `ipfs_storage.py` will automatically use a real local
IPFS node instead of the simulation if one happens to be running on the machine — no code changes
needed either way.

---

## 3. Setup (works on Windows / Mac / Linux)

1. Install Python 3.10 or 3.11 from [python.org](https://python.org) if you don't have it.
2. Copy this entire folder anywhere on the new computer (Desktop, USB drive, anywhere — paths are
   now computed automatically, see `config.py`).
3. Open a terminal **inside this folder** and run:

   ```
   pip install -r requirements.txt
   ```

4. The first time `sentiment.py` runs, it needs the NLTK VADER lexicon — it downloads this
   automatically, but you need an internet connection for that one-time download.
5. **You must supply one file yourself** (it's a large third-party dataset, not something that
   ships with code): the Loughran-McDonald financial dictionary CSV. Download
   `Loughran-McDonald_MasterDictionary_1993-2024.csv` and place it at:
   ```
   sentiment/Loughran-McDonald_MasterDictionary_1993-2024.csv
   ```
   If you skip this, the project still runs — `LM_Score` will just be 0 for every headline
   (a warning will print telling you this).

---

## 4. Run order (chronological) — run these from the project folder

You can either run each file one at a time (recommended the first time, so you can see each
step's output clearly), or run `RUN_ALL.py` once everything below has been tested individually.

### Step 1 — Download stock data
```
python Data_collector.py
```
**Expected output:**
```
Cleaning up old Excel files...
Downloading data for 12 tickers...
✅ Saved: HCLTECH.NS
✅ Saved: INFY.NS
...
Task complete.
```
**Produces:** `data/<TICKER>_history.xlsx` for each stock.

### Step 2 — Collect sentiment scores
```
python sentiment.py
```
**Expected output:**
```
Successfully appended/updated scores for 12 companies.
```
**Produces / updates:** `sentiment/SentiScore.xlsx`

### Step 3 — Generate encryption keys (one-time, unless keys are deleted)
```
python generate_keys.py
```
**Expected output:**
```
Keys Generated. You now have your Private and Public keys locally.
Private key: <full path>/friend_private.pem
Public key : <full path>/friend_public.pem
```

### Step 4 — Start the secure block encrypt/decrypt listeners (2 separate terminals)
```
python auto_encrypt.py
```
```
python auto_decrypt.py
```
**Expected output (encrypt terminal):** `SYSTEM ACTIVE: Type in message.txt and SAVE to encrypt.`
**Expected output (decrypt terminal):** `RECEIVER ACTIVE: Waiting for blocks...`
Leave both running in the background — `FINAL YEAR PROJ.py` writes to `message.txt`, which
`auto_encrypt.py` picks up automatically.

### Step 5 — Run the main prediction engine (this is where the 6 blockchain features run)
```
python "FINAL YEAR PROJ.py"
```
Select a stock number, then choose `1` (Accuracy) or `2` (Speed).

**Expected console output (shortened):**
```
🚀 Initializing Analysis for: TCS (TCS.NS)
🛠️ OPTIMIZATION ENGINE → Selected DEEP MODEL
📊 Successfully updated: reports/LSTM_Sentiment_Comparison.xlsx

==================================================
   BLOCKCHAIN INTELLIGENCE LAYER
==================================================
[Recovery]     Ledger status : CLEAN
[Reputation]   TCS node reputation : 0.6123 (validations so far: 1)
[SmartContract] verifyPrediction() -> APPROVED (error 1.8%, gas 21000)
[TrustIntel]   Evolving trust score : 0.712 (weights -> consistency 0.35, anomaly 0.31, reputation 0.34)
[Manipulation] No suspicious activity detected.
[IPFS]         Stored (SIMULATED) -> CID: Qm3f9a2c1e8b7d4f5a6c...
==================================================

--- TCS SYSTEM SUCCESS ---
🛡️  Blockchain Integrity: VERIFIED
🔐 Secure Cipher Generated: c3RvY2sudHh0...
📌 PRICE PREDICTION OUTPUT
Stock           : TCS
Today (2026-07-04)
  Actual Price  : ₹3845.20
  Predicted     : ₹3831.55

Next Trading Day (2026-07-06)
  Predicted     : ₹3852.10
  Trust Score   : 0.7842
📈 Plot updated successfully → plots/TCS_Analysis.png

📊 RESEARCH METRICS
MAE                 : 12.3456
RMSE                : 15.6789
MAPE                : 1.42%
R² Score            : 0.9231
100-MAPE proxy      : 98.58% (not directional accuracy)
Trust Level         : 0.7842
Latency             : 4.83s
Security Overhead   : 0.31 ms
```
(Your exact numbers will differ — this shows the shape of the output, not literal values.)

**Produces:**
- `reports/LSTM_Sentiment_Comparison.xlsx`, `reports/blockchain_ledger.csv`,
  `reports/system_performance_report.csv`
- `plots/<Stock>_Analysis.png`, `plots/pareto_tradeoff.png`
- `blockchain_data/reputation_ledger.csv`, `smart_contract_ledger.csv`,
  `trust_intelligence_log.csv`, `recovery_log.csv`, `ledger_backup.csv`,
  `manipulation_alerts.csv`, `ipfs_index.csv`, `ipfs_store/*.json`

Choose "Q" to exit, or pick another stock number to keep going.

### Step 6 — Benchmark against ARIMA / LSTM / Bi-LSTM
Run this **after** you've run Step 5 at least once for the stock you want to compare:
```
python comparison_models/run_comparison.py
```
**Expected console output:**
```
🚀 Benchmarking models for TCS (TCS.NS)...
[1/4] Running ARIMA ...
      Done. RMSE=42.11  100-MAPE proxy=96.20%
[2/4] Running plain LSTM ...
      Done. RMSE=28.77  100-MAPE proxy=97.35%
[3/4] Running plain Bi-LSTM ...
      Done. RMSE=24.03  100-MAPE proxy=97.80%
[4/4] Reading proposed model's latest saved result ...
      Done. RMSE=15.68  100-MAPE proxy=98.58%

==================================================
   COMPARISON SUMMARY
==================================================
ARIMA                                         RMSE=42.11      100-MAPE proxy=96.2%  Latency=0.42s
LSTM (plain)                                  RMSE=28.77      100-MAPE proxy=97.35% Latency=5.1s
Bi-LSTM (plain)                               RMSE=24.03      100-MAPE proxy=97.8%  Latency=7.6s
Proposed (Sentiment + Blockchain-Trust Hybrid LSTM)  RMSE=15.68  100-MAPE proxy=98.58% Latency=4.83s

🏆 Lowest RMSE: Proposed (Sentiment + Blockchain-Trust Hybrid LSTM)
📊 Full report saved -> comparison_reports/Model_Comparison_TCS.xlsx
```
**Produces:** `comparison_reports/Model_Comparison_<Stock>.xlsx` with 2 sheets:
- **Forecast Metrics** — MAE / RMSE / MAPE / R² / 100-MAPE proxy / Latency for all 4 models, plus a
  bar chart comparing them.
- **Feature Comparison** — a Yes/No matrix showing that only your proposed model has sentiment
  analysis, blockchain trust scoring, smart contract verification, IPFS storage, the self-evolving
  trust engine, tamper recovery, and manipulation detection. This is the table to put in your
  report/presentation to justify *why* your model is the better choice, not just on accuracy but
  on security and trustworthiness.

### Step 7 (optional) — Run everything with one command
```
python RUN_ALL.py
```
This now runs, in order: `Data_collector.py` → `sentiment.py` → `generate_keys.py` → starts the
encrypt/decrypt listeners in the background → `FINAL YEAR PROJ.py` → (optionally, if you type `y`
when asked) `comparison_models/run_comparison.py`.

---

## 5. What was changed in your original files, and why

You asked for nothing to be altered or removed — here is the complete, honest list of the only
changes made, all necessary either to wire in the 6 new features or to make the project portable:

1. **`FINAL YEAR PROJ.py`** — added 1 import line and 1 function call (`run_blockchain_layer(...)`)
   for the 6 new features. Also fixed one pre-existing bug: the line
   `df_sentiment.rename(columns={'VADER Score': 'Sentiment'})` was looking for a column with a
   space, but `sentiment.py` actually saves it as `VADER_Score` (underscore) — so `Sentiment` was
   never created and this line would eventually crash the merge step. Changed to
   `'VADER_Score'` so it matches.
2. **`generate_keys.py`, `auto_encrypt.py`, `auto_decrypt.py`** — these saved/read files
   (`friend_private.pem`, `message.txt`, `secure_package.dat`) using bare filenames, which only
   work if the terminal's current folder happens to be the project folder. Now they import fixed
   paths from `config.py` so they always find their files, regardless of which folder the terminal
   is in or which computer it's running on.
3. **`RUN_ALL.py`** — added the missing `sentiment.py` step (without it, Step 5 above crashes with
   `FileNotFoundError: sentiment/SentiScore.xlsx`), added a cross-platform fallback for the
   background listener windows (the original Windows-only `cmd.exe` command is untouched and still
   used on Windows), switched `"python"` to `sys.executable` (some systems only have `python3`, not
   `python`), and added an optional Step 6 comparison run at the end.
4. **`sentiment.py`** — added a fallback for when the LM dictionary CSV hasn't been copied to the
   new computer yet (prints a warning and uses empty word-lists instead of crashing the whole
   script).
5. **`Data_collector.py`** — untouched.

**One thing intentionally NOT changed:** `Data_collector.py`'s ticker list has `"LTM.NS"` (a typo —
missing the "I"), while `FINAL YEAR PROJ.py`'s stock menu correctly expects `"LTIM.NS"` for
LTIMindtree. Because of this pre-existing mismatch, option 6 (LTIMindtree) will always fail to find
its data file. Since this isn't a portability/path issue and wasn't part of your request, it was
left exactly as you had it — just flagging it here so it doesn't confuse you during testing. If you
want it fixed, change `"LTM.NS"` to `"LTIM.NS"` in `Data_collector.py`'s `TICKERS` list.

---

## 6. Troubleshooting

- **"Could not find data file"** → run `Data_collector.py` first for that stock.
- **"Sentiment file not found"** → run `sentiment.py` first.
- **LM_Score always 0** → you haven't added the Loughran-McDonald CSV yet (Section 3, step 5) —
  this doesn't stop the project from running.
- **`ModuleNotFoundError: No module named 'blockchain_modules'` or `'config'`** → make sure you are
  running scripts from inside the project folder (or via `RUN_ALL.py`), and that `config.py` and
  the `blockchain_modules/` folder are sitting next to `FINAL YEAR PROJ.py`, not moved elsewhere.
- **Comparison script says "No saved result found"** → run `FINAL YEAR PROJ.py` for that exact
  stock at least once before running `comparison_models/run_comparison.py`.
