"""
run_comparison.py
-------------------
Runs the three benchmark models (ARIMA, plain LSTM, plain Bi-LSTM) on the
SAME stock data your main project uses, then reads in the latest result
already produced by your proposed model (FINAL YEAR PROJ.py, saved in
reports/system_performance_report.csv) and puts everything side-by-side
in one Excel workbook:

    comparison_reports/Model_Comparison_<STOCK>.xlsx
        Sheet 1 "Forecast Metrics"   -> MAE / RMSE / MAPE / R2 / 100-MAPE proxy / Latency
        Sheet 2 "Feature Comparison" -> which model has sentiment analysis,
                                         blockchain trust scoring, smart
                                         contract verification, IPFS storage,
                                         tamper recovery, manipulation
                                         detection, reputation engine
        + an embedded bar chart comparing RMSE and Accuracy%

IMPORTANT: run FINAL YEAR PROJ.py for the same stock at least once BEFORE
running this script, otherwise there is no proposed-model result yet to
compare against (you will get a clear message telling you this).
"""

import os
import sys
import warnings

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
warnings.filterwarnings("ignore")

import pandas as pd
from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.styles import Font, PatternFill

from config import DATA_DIR, REPORTS_DIR, COMPARISON_DIR
from comparison_models.arima_model import run_arima
from comparison_models.lstm_model import run_lstm
from comparison_models.bilstm_model import run_bilstm

# Same stock list as FINAL YEAR PROJ.py (kept as a separate copy here so
# this script can run completely on its own).
stock_map = {
    "1": ("TCS.NS", "TCS"),
    "2": ("HCLTECH.NS", "HCL Tech"),
    "3": ("INFY.NS", "Infosys"),
    "4": ("WIPRO.NS", "Wipro"),
    "5": ("TECHM.NS", "Tech Mahindra"),
    "6": ("LTIM.NS", "LTIMindtree"),
    "7": ("PERSISTENT.NS", "Persistent"),
    "8": ("OFSS.NS", "Oracle Fin"),
    "9": ("POLICYBZR.NS", "Policy Bazaar"),
    "10": ("SASKEN.NS", "Sasken"),
    "11": ("QUICKHEAL.NS", "Quick Heal"),
    "12": ("BSOFT.NS", "Birlasoft"),
}

PROPOSED_MODEL_NAME = "Proposed (Sentiment + Blockchain-Trust Hybrid LSTM)"

FEATURE_MATRIX = {
    "Sentiment Analysis (News/FinBERT/VADER)": {"ARIMA": "No", "LSTM (plain)": "No", "Bi-LSTM (plain)": "No", PROPOSED_MODEL_NAME: "Yes"},
    "Blockchain Trust Scoring":                {"ARIMA": "No", "LSTM (plain)": "No", "Bi-LSTM (plain)": "No", PROPOSED_MODEL_NAME: "Yes"},
    "Dynamic Reputation Engine":               {"ARIMA": "No", "LSTM (plain)": "No", "Bi-LSTM (plain)": "No", PROPOSED_MODEL_NAME: "Yes"},
    "Smart Contract Verification":             {"ARIMA": "No", "LSTM (plain)": "No", "Bi-LSTM (plain)": "No", PROPOSED_MODEL_NAME: "Yes"},
    "IPFS Decentralized Storage":              {"ARIMA": "No", "LSTM (plain)": "No", "Bi-LSTM (plain)": "No", PROPOSED_MODEL_NAME: "Yes"},
    "Self-Evolving Trust Intelligence":        {"ARIMA": "No", "LSTM (plain)": "No", "Bi-LSTM (plain)": "No", PROPOSED_MODEL_NAME: "Yes"},
    "Tamper-Aware Recovery System":            {"ARIMA": "No", "LSTM (plain)": "No", "Bi-LSTM (plain)": "No", PROPOSED_MODEL_NAME: "Yes"},
    "Market Manipulation Detection":           {"ARIMA": "No", "LSTM (plain)": "No", "Bi-LSTM (plain)": "No", PROPOSED_MODEL_NAME: "Yes"},
}


def load_close_prices(ticker: str):
    path = os.path.join(DATA_DIR, f"{ticker}_history.xlsx")
    if not os.path.exists(path):
        raise FileNotFoundError(
            f"Could not find {path}\nRun Data_collector.py first (see README)."
        )
    df = pd.read_excel(path)
    df["Date"] = pd.to_datetime(df["Date"], errors="coerce")
    df.dropna(subset=["Date"], inplace=True)
    df.sort_values("Date", inplace=True)
    return pd.to_numeric(df["Close"], errors="coerce").dropna().values


def load_proposed_model_metrics(friendly_name: str):
    perf_path = os.path.join(REPORTS_DIR, "system_performance_report.csv")
    if not os.path.exists(perf_path):
        return None
    df = pd.read_csv(perf_path)
    rows = df[df["Stock"] == friendly_name]
    if rows.empty:
        return None
    latest = rows.iloc[-1]
    return {
        "Model": PROPOSED_MODEL_NAME,
        "MAE": latest["MAE"],
        "RMSE": latest["RMSE"],
        "MAPE": latest["MAPE"],
        "R2_Score": latest["R2_Score"],
        "Accuracy_%": latest["Real_Accuracy"],
        "Latency_Sec": latest["Computational_Latency_Sec"],
    }


def build_excel_report(friendly_name: str, results: list):
    wb = Workbook()

    # ---- Sheet 1: Forecast Metrics ----
    ws1 = wb.active
    ws1.title = "Forecast Metrics"
    headers = ["Model", "MAE", "RMSE", "MAPE (%)", "R2 Score", "100-MAPE proxy (%)", "Latency (Sec)"]
    ws1.append(headers)
    for cell in ws1[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill(start_color="305496", end_color="305496", fill_type="solid")

    for r in results:
        ws1.append([r["Model"], r["MAE"], r["RMSE"], r["MAPE"], r["R2_Score"], r["Accuracy_%"], r["Latency_Sec"]])

    for col in ws1.columns:
        max_len = max(len(str(c.value)) for c in col)
        ws1.column_dimensions[col[0].column_letter].width = max_len + 4

    # ---- Chart: RMSE and Accuracy comparison ----
    chart = BarChart()
    chart.title = f"{friendly_name}: RMSE and 100-MAPE proxy comparison"
    chart.y_axis.title = "Value"
    chart.x_axis.title = "Model"
    data = Reference(ws1, min_col=3, max_col=3, min_row=1, max_row=ws1.max_row)   # RMSE
    data2 = Reference(ws1, min_col=6, max_col=6, min_row=1, max_row=ws1.max_row)  # 100-MAPE proxy
    cats = Reference(ws1, min_col=1, min_row=2, max_row=ws1.max_row)
    chart.add_data(data, titles_from_data=True)
    chart.add_data(data2, titles_from_data=True)
    chart.set_categories(cats)
    ws1.add_chart(chart, "I2")

    # ---- Sheet 2: Feature Comparison ----
    ws2 = wb.create_sheet("Feature Comparison")
    model_names = [r["Model"] for r in results]
    ws2.append(["Feature"] + model_names)
    for cell in ws2[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill(start_color="305496", end_color="305496", fill_type="solid")

    for feature, support in FEATURE_MATRIX.items():
        row = [feature] + [support.get(m, "No") for m in model_names]
        ws2.append(row)

    for col in ws2.columns:
        max_len = max(len(str(c.value)) for c in col)
        ws2.column_dimensions[col[0].column_letter].width = max_len + 4

    out_path = os.path.join(COMPARISON_DIR, f"Model_Comparison_{friendly_name.replace(' ', '_')}.xlsx")
    wb.save(out_path)
    return out_path


def main():
    print("=" * 50)
    print("   MODEL COMPARISON: ARIMA vs LSTM vs Bi-LSTM vs Proposed")
    print("=" * 50)
    for key, value in stock_map.items():
        print(f"[{key:2}] {value[1]}")

    choice = input("\nSelect stock number (1-12): ").strip()
    if choice not in stock_map:
        print("⚠️ Invalid choice.")
        return

    ticker, friendly_name = stock_map[choice]
    print(f"\n🚀 Benchmarking models for {friendly_name} ({ticker})...")

    close_prices = load_close_prices(ticker)

    results = []

    print("\n[1/4] Running ARIMA ...")
    results.append(run_arima(close_prices))
    print(f"      Done. RMSE={results[-1]['RMSE']}  100-MAPE proxy={results[-1]['Accuracy_%']}%")

    print("[2/4] Running plain LSTM ...")
    results.append(run_lstm(close_prices))
    print(f"      Done. RMSE={results[-1]['RMSE']}  100-MAPE proxy={results[-1]['Accuracy_%']}%")

    print("[3/4] Running plain Bi-LSTM ...")
    results.append(run_bilstm(close_prices))
    print(f"      Done. RMSE={results[-1]['RMSE']}  100-MAPE proxy={results[-1]['Accuracy_%']}%")

    print("[4/4] Reading proposed model's latest saved result ...")
    proposed = load_proposed_model_metrics(friendly_name)
    if proposed is None:
        print(f"      ⚠️ No saved result found for {friendly_name}.")
        print(f"      Run FINAL YEAR PROJ.py and select {friendly_name} at least once, then re-run this script.")
        return
    results.append(proposed)
    print(f"      Done. RMSE={proposed['RMSE']}  100-MAPE proxy={proposed['Accuracy_%']}%")

    out_path = build_excel_report(friendly_name, results)

    print("\n" + "=" * 50)
    print("   COMPARISON SUMMARY")
    print("=" * 50)
    for r in results:
        print(f"{r['Model']:<45} RMSE={r['RMSE']:<10} "
              f"100-MAPE proxy={r['Accuracy_%']}%  Latency={r['Latency_Sec']}s")

    best = min(results, key=lambda r: r["RMSE"])
    print(f"\n🏆 Lowest RMSE: {best['Model']}")
    print(f"📊 Full report saved -> {out_path}")


if __name__ == "__main__":
    main()
