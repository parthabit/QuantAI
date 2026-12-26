"""
live_data.py
------------
Fixes the "wrong / stale price" problem.

What was wrong before
  * Data_collector.py deleted every Excel file BEFORE downloading, so a failed
    download left you with nothing (or old data) and no warning.
  * Prices were dividend-adjusted (auto_adjust=True), so the "actual price"
    did not match the price shown on NSE / Google / Moneycontrol.
  * Today's price was never fetched while the market was open.
  * The menu used LTIM.NS but the data file is LTM.NS -> file-not-found.

What this module does
  * update_history(ticker): downloads, MERGES with the existing file and only
    writes if the download succeeded (old data is never destroyed).
  * get_live_quote(ticker): latest traded price, with several fallbacks.
  * market_status(): is the NSE open right now (IST)?
  * get_price_frame(ticker): completed daily closes only (today's unfinished
    candle is excluded while the market is open) + the live quote.
"""

import os
import warnings
from datetime import datetime, timedelta, timezone

import pandas as pd

from config import DATA_DIR, SENTIMENT_DIR

warnings.filterwarnings("ignore")

IST = timezone(timedelta(hours=5, minutes=30))
START_DATE = "2024-12-10"

# menu/ticker -> company name used inside sentiment/SentiScore.xlsx
SENTIMENT_NAME = {
    "TCS.NS": "TCS", "HCLTECH.NS": "HCLTECH", "INFY.NS": "INFY",
    "WIPRO.NS": "WIPRO", "TECHM.NS": "TECHM", "LTM.NS": "LTIM",
    "PERSISTENT.NS": "PERSISTENT", "OFSS.NS": "OFSS",
    "POLICYBZR.NS": "POLICYBZR", "SASKEN.NS": "SASKEN",
    "QUICKHEAL.NS": "QUICKHEAL", "BSOFT.NS": "BSOFT",
}


def now_ist():
    return datetime.now(IST)


def market_status():
    """Return ('OPEN'|'CLOSED', reason). NSE: Mon-Fri 09:15-15:30 IST."""
    t = now_ist()
    if t.weekday() >= 5:
        return "CLOSED", "weekend"
    minutes = t.hour * 60 + t.minute
    if minutes < 9 * 60 + 15:
        return "CLOSED", "pre-market"
    if minutes <= 15 * 60 + 30:
        return "OPEN", "trading hours"
    return "CLOSED", "after market close"


def _history_path(ticker):
    return os.path.join(DATA_DIR, f"{ticker}_history.xlsx")


def load_local(ticker):
    path = _history_path(ticker)
    if not os.path.exists(path):
        return pd.DataFrame(columns=["Date", "Close"])
    df = pd.read_excel(path)
    df["Date"] = pd.to_datetime(df["Date"], errors="coerce")
    df["Close"] = pd.to_numeric(df["Close"], errors="coerce")
    return df.dropna().sort_values("Date").reset_index(drop=True)


def _download_daily(ticker, start):
    import yfinance as yf
    # auto_adjust=False -> 'Close' is the real quoted market close
    df = yf.Ticker(ticker).history(start=start, auto_adjust=False, actions=False)
    if df is None or df.empty:
        return pd.DataFrame(columns=["Date", "Close"])
    df = df[["Close"]].dropna()
    df.index.name = "Date"            # robust: index may be named Date/Datetime/None
    df = df.reset_index()
    df["Date"] = pd.to_datetime(df["Date"]).dt.tz_localize(None).dt.normalize()
    return df[["Date", "Close"]]


def update_history(ticker, verbose=True):
    """Download recent data and merge into the local Excel file.
    Returns (dataframe, ok_flag). Never deletes existing data."""
    local = load_local(ticker)
    # Old files held dividend-ADJUSTED prices (they don't match NSE). Until the
    # marker file exists we re-download the full history once as real prices.
    marker = os.path.join(DATA_DIR, ".prices_unadjusted_v2")
    full = local.empty or not os.path.exists(marker)
    # otherwise re-download a 10-day overlap so any wrongly stored price is corrected
    start = START_DATE if full else (local["Date"].max() - timedelta(days=10)).strftime("%Y-%m-%d")
    try:
        new = _download_daily(ticker, start)
    except Exception as e:
        if verbose:
            print(f"   ⚠️ Download failed for {ticker}: {e}")
        return local, False
    if new.empty:
        if verbose:
            print(f"   ⚠️ No data returned for {ticker}; keeping existing file.")
        return local, False

    if full and len(new) < 0.8 * len(local):
        full = False                  # partial download: never shrink existing history
    base = local.iloc[0:0] if full else local          # full refresh replaces old adjusted rows
    merged = pd.concat([base, new]).drop_duplicates("Date", keep="last")
    merged = merged.sort_values("Date").reset_index(drop=True)
    out = merged.copy()
    out["Date"] = out["Date"].dt.strftime("%Y-%m-%d")
    out.to_excel(_history_path(ticker), index=False, sheet_name=ticker[:20])
    if full:
        try:
            open(marker, "w").write("prices are unadjusted exchange closes")
        except Exception:
            pass
    return merged, True


def _last_trade_date(t):
    """Date of the most recent daily bar = last session the exchange traded."""
    try:
        d = t.history(period="5d", interval="1d", auto_adjust=False)
        return pd.Timestamp(d.index[-1]).tz_localize(None).normalize()
    except Exception:
        return None


def get_live_quote(ticker):
    """Latest traded price. Tries fast_info -> 1-minute bars -> daily bar."""
    try:
        import yfinance as yf
        t = yf.Ticker(ticker)
    except Exception:
        return None

    try:
        p = float(t.fast_info["last_price"])
        if p > 0:
            return {"price": p, "source": "Yahoo fast_info", "time": now_ist(), "trade_date": _last_trade_date(t)}
    except Exception:
        pass
    try:
        intra = t.history(period="1d", interval="1m", auto_adjust=False)
        if not intra.empty:
            ts = intra.index[-1].tz_convert(IST)
            return {"price": float(intra["Close"].iloc[-1]),
                    "source": "Yahoo 1-min bar", "time": ts.to_pydatetime(), "trade_date": pd.Timestamp(ts.date())}
    except Exception:
        pass
    try:
        d = t.history(period="5d", interval="1d", auto_adjust=False)
        if not d.empty:
            return {"price": float(d["Close"].iloc[-1]),
                    "source": "Yahoo daily bar", "time": now_ist(), "trade_date": pd.Timestamp(d.index[-1]).tz_localize(None).normalize()}
    except Exception:
        pass
    return None


def get_price_frame(ticker, refresh=True):
    """
    Returns dict:
      df          completed daily closes (Date, Close)
      live        live quote dict or None
      refreshed   True if a fresh download succeeded just now
      market      'OPEN' / 'CLOSED'
      last_date   date of last completed close
    """
    if refresh:
        df, ok = update_history(ticker)
    else:
        df, ok = load_local(ticker), False

    status, _ = market_status()
    today = now_ist().date()
    # while the market is open, today's row is an unfinished candle -> not a "close"
    if status == "OPEN" and not df.empty and df["Date"].iloc[-1].date() == today:
        df = df.iloc[:-1].reset_index(drop=True)

    live = get_live_quote(ticker) if refresh else None
    return {"df": df, "live": live, "refreshed": ok, "market": status,
            "last_date": df["Date"].iloc[-1] if not df.empty else None}


def load_sentiment(ticker):
    """Sentiment for ONE company only (the old code merged all 12 companies by
    date, which duplicated every price row 12x and corrupted the model)."""
    path = os.path.join(SENTIMENT_DIR, "SentiScore.xlsx")
    if not os.path.exists(path):
        return None
    s = pd.read_excel(path)
    col = "Composite_Score" if "Composite_Score" in s.columns else "VADER_Score"
    s = s[s["Company"] == SENTIMENT_NAME.get(ticker, ticker)]
    s = s.assign(Date=pd.to_datetime(s["Date"], errors="coerce"),
                 Sentiment=pd.to_numeric(s[col], errors="coerce")).dropna(subset=["Date", "Sentiment"])
    return s[["Date", "Sentiment"]] if len(s) else None


def next_trading_day(date):
    d = pd.to_datetime(date) + timedelta(days=1)
    holidays = set()
    holidays_path = os.path.join(SENTIMENT_DIR, "nse_holidays.csv")
    if os.path.exists(holidays_path):
        try:
            holiday_df = pd.read_csv(holidays_path)
            holidays = set(pd.to_datetime(holiday_df.iloc[:, 0], errors="coerce").dropna().dt.date)
        except Exception:
            holidays = set()
    while d.weekday() >= 5 or d.date() in holidays:
        d += timedelta(days=1)
    return d
