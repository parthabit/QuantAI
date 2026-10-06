"""
Data_collector.py  (fixed)
Downloads REAL (unadjusted) NSE closing prices for all 12 stocks and MERGES them
into data/<ticker>_history.xlsx. Old files are never deleted first, so a failed
download can no longer wipe your data. Safe to run any time, any number of times.
"""
import warnings
warnings.filterwarnings("ignore")
import live_data as LD

TICKERS = ["HCLTECH.NS", "INFY.NS", "WIPRO.NS", "TECHM.NS", "LTM.NS", "PERSISTENT.NS",
           "OFSS.NS", "POLICYBZR.NS", "SASKEN.NS", "QUICKHEAL.NS", "BSOFT.NS", "TCS.NS"]

status, why = LD.market_status()
print(f"NSE is {status} ({why}) - IST {LD.now_ist():%Y-%m-%d %H:%M}")
ok_count = 0
for t in TICKERS:
    df, ok = LD.update_history(t)
    if ok:
        ok_count += 1
        print(f"✅ {t}: {len(df)} rows, latest {df['Date'].iloc[-1]:%Y-%m-%d}  close ₹{df['Close'].iloc[-1]:.2f}")
    else:
        print(f"❌ {t}: download failed - kept existing file")
print(f"\nTask complete. {ok_count}/{len(TICKERS)} updated.")
