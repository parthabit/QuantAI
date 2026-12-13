"""
FINAL YEAR PROJ.py  -  Stock prediction system (fixed + more accurate)

What changed vs. the old version (details in FIXES_README.md)
  * REAL prices: unadjusted exchange closes, merged into the Excel files without
    ever deleting old data, plus a LIVE quote cross-check against Yahoo/NSE.
  * Sentiment is filtered per company (the old merge duplicated every price row 12x).
  * Prediction engine = predictor.py (return-based, no scaler leakage,
    LSTM + Ridge + naive ensemble, rolling 80% band).
  * Trust score = transparent 0-10 reliability score (breakdown is printed).
  * Blockchain layer (reputation, smart contract, IPFS, ...) is called again.
"""
import base64
import hashlib
import os
import time
import warnings
from datetime import datetime

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "3")
warnings.filterwarnings("ignore")

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from openpyxl import load_workbook

import live_data as LD
import predictor as PR

stock_map = {
    "1": ("TCS.NS", "TCS"), "2": ("HCLTECH.NS", "HCL Tech"), "3": ("INFY.NS", "Infosys"),
    "4": ("WIPRO.NS", "Wipro"), "5": ("TECHM.NS", "Tech Mahindra"),
    "6": ("LTM.NS", "LTIMindtree"),            # was LTIM.NS -> file-not-found
    "7": ("PERSISTENT.NS", "Persistent"), "8": ("OFSS.NS", "Oracle Fin"),
    "9": ("POLICYBZR.NS", "Policy Bazaar"), "10": ("SASKEN.NS", "Sasken"),
    "11": ("QUICKHEAL.NS", "Quick Heal"), "12": ("BSOFT.NS", "Birlasoft"),
}
base_path = os.path.dirname(os.path.abspath(__file__))
CHAIN_PATH = os.path.join(base_path, "reports", "blockchain_ledger.csv")


# ----------------------------------------------------------------- blockchain
def verify_chain():
    """Re-compute every block hash; True if the ledger is intact."""
    if not os.path.exists(CHAIN_PATH):
        return True
    try:
        c = pd.read_csv(CHAIN_PATH)
        prev = "GENESIS"
        for _, r in c.iterrows():
            h = hashlib.sha256(f"{r['index']}{r['timestamp']}{r['data']}{prev}".encode()).hexdigest()
            if r["prev_hash"] != prev or r["hash"] != h:
                return False
            prev = r["hash"]
        return True
    except Exception:
        return False


def append_blockchain_log(record):
    os.makedirs(os.path.dirname(CHAIN_PATH), exist_ok=True)
    if os.path.exists(CHAIN_PATH):
        chain = pd.read_csv(CHAIN_PATH)
        prev_hash, index = chain.iloc[-1]["hash"], len(chain)
    else:
        chain = pd.DataFrame(columns=["index", "timestamp", "data", "prev_hash", "hash"])
        prev_hash, index = "GENESIS", 0
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    data_hash = hashlib.sha256(str(record).encode()).hexdigest()
    block_hash = hashlib.sha256(f"{index}{ts}{data_hash}{prev_hash}".encode()).hexdigest()
    chain.loc[len(chain)] = [index, ts, data_hash, prev_hash, block_hash]
    chain.to_csv(CHAIN_PATH, index=False)


# ---------------------------------------------------------------- excel log
def log_to_excel(sheet, run_ts, last_date, last_close, base_today, sent_today,
                 target_date, base_next, sent_next, prices):
    path = os.path.join(base_path, "reports", "LSTM_Sentiment_Comparison.xlsx")
    cols = ["Timestamp", "Date", "Actual Closing Price", "LSTM Predicted Price",
            "Sentiment + LSTM Predicted Price", "Difference"]
    sheet_aliases = {"LTMindtree": "LTIMindtree"} if sheet == "LTIMindtree" else {}
    rows = pd.DataFrame([
        [run_ts, last_date, round(last_close, 2), round(base_today, 2), round(sent_today, 2),
         round(last_close - sent_today, 2)],
        [run_ts, target_date, "WAITING", round(base_next, 2), round(sent_next, 2), None]], columns=cols)
    try:
        if os.path.exists(path):
            workbook = load_workbook(path)
            parts = []
            for source_sheet in [sheet] + list(sheet_aliases.keys()):
                if source_sheet in workbook.sheetnames:
                    part = pd.read_excel(path, sheet_name=source_sheet)
                    if len(part):
                        parts.append(part)
            old = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=cols)
        else:
            old = pd.DataFrame(columns=cols)
        if len(old):
            old["Timestamp"] = pd.to_datetime(old["Timestamp"], errors="coerce")
            old["_Run_Date"] = old["Timestamp"].dt.strftime("%Y-%m-%d")
            latest_batch = old.groupby("_Run_Date", dropna=True)["Timestamp"].transform("max")
            old = old[old["_Run_Date"].isna() | (old["Timestamp"] == latest_batch)]
            old = old.drop(columns="_Run_Date")
            old["Timestamp"] = old["Timestamp"].dt.strftime("%Y-%m-%d %H:%M:%S")
            old["Date"] = pd.to_datetime(old["Date"], errors="coerce").dt.strftime("%Y-%m-%d")
            real = prices.assign(D=prices["Date"].dt.strftime("%Y-%m-%d")).set_index("D")["Close"]
            for i in old.index[old["Actual Closing Price"].astype(str) == "WAITING"]:
                d = old.at[i, "Date"]
                if d in real.index:                      # fill in the real price once it exists
                    old.at[i, "Actual Closing Price"] = round(float(real[d]), 2)
                    old.at[i, "Difference"] = round(float(real[d]) - float(old.at[i, "Sentiment + LSTM Predicted Price"]), 2)
            old = old[~old["Date"].isin([last_date, target_date])]
        old = pd.concat([old, rows], ignore_index=True)
        old = old.dropna(subset=["Date"])
        old = old.sort_values("Date").drop_duplicates(subset=["Date"], keep="last")
        old = old.sort_values("Date").reset_index(drop=True)
        out = old
        if os.path.exists(path):
            with pd.ExcelWriter(path, engine="openpyxl", mode="a", if_sheet_exists="replace") as w:
                out.to_excel(w, index=False, sheet_name=sheet)
        else:
            out.to_excel(path, index=False, sheet_name=sheet)
        if sheet_aliases:
            workbook = load_workbook(path)
            for alias in sheet_aliases:
                if alias in workbook.sheetnames:
                    workbook.remove(workbook[alias])
            workbook.save(path)
        print("📊 Successfully updated: reports/LSTM_Sentiment_Comparison.xlsx")
    except Exception as e:
        print(f"❌ Excel Logging Error: {e}")


# --------------------------------------------------------------------- main
while True:
    print("\n" + "=" * 30 + "\n  STOCK PREDICTION SYSTEM  \n" + "=" * 30)
    for k, v in stock_map.items():
        print(f"[{k:2}] {v[1]}")
    print("[Q ] Quit Program")
    choice = input("\nSelect stock number (1-12) or 'Q' to Exit: ").strip().upper()
    if choice == "Q":
        print("Exiting System... Goodbye!")
        break
    if choice not in stock_map:
        print(f"⚠️ Choice '{choice}' not recognized. Please try again.")
        continue
    ticker, name = stock_map[choice]

    print("\nSelect Optimization Priority:")
    print("[1] Accuracy  → Deep Hybrid LSTM")
    print("[2] Speed     → Lightweight LSTM (Low Latency)")
    model_type = "light" if input("Enter choice (1 or 2): ").strip() == "2" else "deep"

    print(f"\n🚀 Initializing Analysis for: {name} ({ticker})")
    print("📡 Fetching latest exchange data ...")
    pf = LD.get_price_frame(ticker, refresh=True)
    prices, live, market = pf["df"], pf["live"], pf["market"]
    if prices.empty:
        print(f"❌ No price data for {ticker}. Check your internet and try again.")
        continue
    if not pf["refreshed"]:
        print("⚠️  Could not download fresh prices (offline?). Using the saved file - it may be OLD.")

    sentiment = LD.load_sentiment(ticker)
    t0 = time.time()
    try:
        res = PR.run_prediction(prices, sentiment, model_type)
        base = PR.run_prediction(prices, None, "light")     # price-only LSTM for comparison
    except Exception as e:
        print(f"❌ Prediction failed: {e}")
        continue
    latency = time.time() - t0

    ledger_ok = verify_chain()
    score, parts, ver_msg = PR.compute_trust_score(res, pf["refreshed"], live, market, ledger_ok)
    last_date, last_close = res["last_date"], res["last_close"]
    target = LD.next_trading_day(last_date)
    arrow = "▲" if res["next_pred"] >= last_close else "▼"
    chg = (res["next_pred"] / last_close - 1) * 100

    # ---------------------------------------------------------- output
    print(f"\n📌 PRICE PREDICTION OUTPUT  [{name}]")
    print(f"Market status        : {market} (NSE, IST {LD.now_ist():%Y-%m-%d %H:%M})")
    if live:
        print(f"Live price           : ₹{live['price']:.2f}   ({live['source']})")
    else:
        print("Live price           : unavailable")
    print(f"Verification         : {ver_msg}")
    print(f"\nLast completed close ({last_date:%Y-%m-%d})")
    print(f"  Actual Price       : ₹{last_close:.2f}")
    print(f"  Model had predicted: ₹{res['backtest_pred_last_close']:.2f}")
    print(f"\nNext trading day ({target:%Y-%m-%d})")
    print(f"  Predicted          : ₹{res['next_pred']:.2f}  {arrow} {chg:+.2f}%")
    print(f"  80% likely range   : ₹{res['next_lo']:.2f} – ₹{res['next_hi']:.2f}")
    print(f"  Validation winner  : {res['selected_model']} "
          f"(validation MAPE {res['validation_mape']:.2f}%)")
    print(f"  Trust Score        : {score:.2f} / 10")
    for k, v in parts.items():
        print(f"      {k:<22}{v:>5.2f} / 10")
    if res["sentiment_age_days"] is not None and res["sentiment_age_days"] > 3:
        print(f"⚠️  Sentiment data is {res['sentiment_age_days']} days old (treated as neutral). Run sentiment.py to refresh.")

    # ------------------------------------------------ logs, blockchain, files
    run_ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    log_to_excel(name[:31], run_ts, last_date.strftime("%Y-%m-%d"), last_close,
                 base["backtest_pred_last_close"], res["backtest_pred_last_close"],
                 target.strftime("%Y-%m-%d"), base["next_pred"], res["next_pred"], prices)

    try:
        with open(os.path.join(base_path, "message.txt"), "w", encoding="utf-8") as f:
            f.write(f"{name} | Next Day: {res['next_pred']:.2f} ₹")
        cipher = base64.b64encode(
            f"STOCK:{name}|PRICE:{res['next_pred']:.2f}|TRUST:{score:.2f}/10".encode()).decode()
        record = {"Stock": name, "Actual": round(last_close, 2), "Predicted": round(res["next_pred"], 2),
                  "TrustScore": round(score, 2), "Secure_Cipher": cipher,
                  "Integrity": "VERIFIED" if ledger_ok else "TAMPER-DETECTED"}
        append_blockchain_log(record)
        print(f"\n🛡️  Blockchain Integrity: {record['Integrity']}")
        print(f"🔐 Secure Cipher Generated: {cipher[:20]}...")
        try:
            from blockchain_modules.blockchain_integration import run_blockchain_layer
            bc = res["feat"][["Date", "Close", "sent"]].rename(columns={"sent": "Sentiment"}).copy()
            bc["Return"] = bc["Close"].pct_change()
            run_blockchain_layer(name, ticker, bc, score / 10.0, last_close,
                                 res["backtest_pred_last_close"], res["next_pred"], record)
        except Exception as e:
            print(f"⚠️ Blockchain layer skipped: {e}")
    except Exception as e:
        print(f"Automation/Blockchain Error: {e}")

    # -------------------------------------------------------------- plot
    plots = os.path.join(base_path, "plots")
    os.makedirs(plots, exist_ok=True)
    fig, ax = plt.subplots(figsize=(14, 7))
    hist = prices.iloc[-60:]
    ax.plot(hist["Date"], hist["Close"], color="royalblue", lw=2.2, marker="o", ms=3, label="Actual close")
    td = pd.to_datetime(res["test_dates"])
    m = td >= hist["Date"].iloc[0]
    ax.plot(td[m], np.asarray(res["test_pred"])[m], color="darkorange", ls="--", lw=1.6, marker="s", ms=3,
            label="Model prediction (made the day before)")
    ax.errorbar([target], [res["next_pred"]], yerr=[[res["next_pred"] - res["next_lo"]],
                [res["next_hi"] - res["next_pred"]]], fmt="D", color="green", capsize=6, ms=8,
                label=f"Next day: ₹{res['next_pred']:.2f} (80% range)")
    if live:
        ax.scatter([pd.Timestamp(live["trade_date"]) if live.get("trade_date") is not None else last_date],
                   [live["price"]], color="red", s=70, zorder=5, label=f"Live ₹{live['price']:.2f}")
    ax.set_title(f"{name} | Forecast for {target:%Y-%m-%d} | Trust {score:.1f}/10")
    ax.set_xlabel("Date"); ax.set_ylabel("Price (₹)"); ax.grid(alpha=0.25); ax.legend(loc="upper left")
    fig.autofmt_xdate(); fig.tight_layout()
    fig.savefig(os.path.join(plots, f"{name}_Analysis.png")); plt.close(fig)
    print(f"📈 Plot updated successfully → plots/{name}_Analysis.png")

    # ------------------------------------------------- performance metrics
    mt = res["metrics"]
    perf = {"Timestamp": run_ts, "Stock": name, "Model_Type": model_type.upper(),
            "MAE": round(mt["MAE"], 4), "RMSE": round(mt["RMSE"], 4), "MAPE": round(mt["MAPE"], 4),
            "Validation_Selected_Model": res["selected_model"],
            "Validation_MAPE": round(res["validation_mape"], 4),
            "R2_Score": round(mt["R2"], 4), "Real_Accuracy": round(mt["Accuracy"], 4),
            "Computational_Latency_Sec": round(latency, 4), "Blockchain_Overhead_MS": 0.0,
            "Trust_Level": round(score / 10, 4), "Trust_Score_10": round(score, 2),
            "Direction_Acc": round(mt["Direction_Acc"], 2), "Naive_MAPE": round(mt["Naive_MAPE"], 4)}
    pp = os.path.join(base_path, "reports", "system_performance_report.csv")
    try: 
        df_p = pd.DataFrame([perf])
        if os.path.exists(pp):
            df_p = pd.concat([pd.read_csv(pp), df_p], ignore_index=True)   # keeps history, adds new columns
        df_p["_Run_Date"] = df_p["Timestamp"].astype(str).str.strip().str[:10]
        df_p = df_p.drop_duplicates(subset=["Stock", "_Run_Date"], keep="last").drop(columns="_Run_Date")
        df_p.to_csv(pp, index=False)
        if len(df_p) > 1:
            plt.figure(figsize=(8, 5))
            plt.scatter(df_p["Computational_Latency_Sec"], df_p["Real_Accuracy"], alpha=0.7, label="Past Runs")
            plt.scatter(latency, mt["Accuracy"], s=120, label="Current Run")
            plt.xlabel("Latency (seconds) ↓"); plt.ylabel("100-MAPE proxy (%) ↑")
            plt.title("Pareto Trade-off: Accuracy vs Latency"); plt.legend(); plt.grid(alpha=0.3)
            plt.savefig(os.path.join(plots, "pareto_tradeoff.png")); plt.close()
    except Exception as e:
        print(f"⚠️ Metrics logging error: {e}")

    print("\n📊 RESEARCH METRICS (on unseen test days)")
    print(f"MAE {mt['MAE']:.2f} | RMSE {mt['RMSE']:.2f} | MAPE {mt['MAPE']:.2f}% "
          f"(no-change baseline {mt['Naive_MAPE']:.2f}%) | "
          f"100-MAPE proxy {mt['Accuracy']:.2f}% (not directional accuracy)")
    direction_accuracy = (
        "N/A (no-change model selected)"
        if not np.isfinite(mt["Direction_Acc"])
        else f"{mt['Direction_Acc']:.1f}%"
    )
    print(f"Direction accuracy {direction_accuracy} | 80%-band coverage {mt['Band_Coverage']:.1f}% | "
          f"Latency {latency:.1f}s")
    print("\n" + "-" * 30)
