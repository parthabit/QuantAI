#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import math
import os
import re
import sqlite3
import sys
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

import numpy as np
import pandas as pd

# --------------------------------------------------------------------------
# PATHS
# --------------------------------------------------------------------------
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SENT_DIR = os.path.join(BASE_DIR, "sentiment")
os.makedirs(SENT_DIR, exist_ok=True)

DB_PATH = os.path.join(SENT_DIR, "news.db")
RAW_CSV_PATH = os.path.join(SENT_DIR, "headlines_raw.csv")
OUTPUT_FILE = os.path.join(SENT_DIR, "SentiScore.xlsx")
INDEX_FILE = os.path.join(SENT_DIR, "SentiScore_Index.xlsx")
LEDGER_PATH = os.path.join(SENT_DIR, "sentiment_ledger.jsonl")
LM_DICT_PATH = os.path.join(SENT_DIR, "Loughran-McDonald_MasterDictionary_1993-2024.csv")
# Optional one-column CSV of NSE holidays (YYYY-MM-DD). See load_holidays().
HOLIDAYS_PATH = os.path.join(SENT_DIR, "nse_holidays.csv")

IST = timezone(timedelta(hours=5, minutes=30))   # India has no DST -> fixed offset is exact
MARKET_CLOSE_IST = (15, 30)                      # NSE regular session close

log = logging.getLogger("sentiment")


# --------------------------------------------------------------------------
# UNIVERSE
# --------------------------------------------------------------------------
# ticker -> yfinance symbol, display name, search queries, match aliases.
#
# ALIAS DESIGN RULE: match aliases must be UNAMBIGUOUS. "Persistent" and
# "Oracle" on their own match unrelated articles, so those require the full
# company name.
COMPANY_ALIASES: dict[str, dict] = {
    "TCS": {
        "yf": "TCS.NS", "name": "Tata Consultancy Services",
        "search": ['"Tata Consultancy Services"', '"TCS" share price NSE'],
        "match": ["tata consultancy", r"\btcs\b"],
    },
    "INFY": {
        "yf": "INFY.NS", "name": "Infosys",
        "search": ['"Infosys"'],
        "match": ["infosys", r"\binfy\b"],
    },
    "WIPRO": {
        "yf": "WIPRO.NS", "name": "Wipro",
        "search": ['"Wipro"'],
        "match": ["wipro"],
    },
    "HCLTECH": {
        "yf": "HCLTECH.NS", "name": "HCLTech",
        "search": ['"HCLTech" OR "HCL Technologies"'],
        "match": ["hcltech", "hcl tech", "hcl technologies"],
    },
    "TECHM": {
        "yf": "TECHM.NS", "name": "Tech Mahindra",
        "search": ['"Tech Mahindra"'],
        "match": ["tech mahindra", r"\btechm\b"],
    },
    "LTIM": {
        "yf": "LTIM.NS", "name": "LTIMindtree",
        "search": ['"LTIMindtree" OR "LTI Mindtree"'],
        "match": ["ltimindtree", "lti mindtree", r"\bltim\b", "larsen & toubro infotech"],
    },
    "PERSISTENT": {
        "yf": "PERSISTENT.NS", "name": "Persistent Systems",
        "search": ['"Persistent Systems"'],
        "match": ["persistent systems"],           # "persistent" alone is a common word
    },
    "OFSS": {
        "yf": "OFSS.NS", "name": "Oracle Financial Services Software",
        "search": ['"Oracle Financial Services Software"'],
        "match": ["oracle financial services", r"\bofss\b"],   # "oracle" alone = Oracle Corp US
    },
    "POLICYBZR": {
        "yf": "POLICYBZR.NS", "name": "PB Fintech (Policybazaar)",
        "search": ['"PB Fintech" OR "Policybazaar"'],
        "match": ["pb fintech", "policybazaar", "policy bazaar", r"\bpolicybzr\b"],
    },
    "QUICKHEAL": {
        "yf": "QUICKHEAL.NS", "name": "Quick Heal Technologies",
        "search": ['"Quick Heal Technologies"'],
        "match": ["quick heal", "quickheal"],
    },
    "SASKEN": {
        "yf": "SASKEN.NS", "name": "Sasken Technologies",
        "search": ['"Sasken"'],
        "match": ["sasken"],
    },
    "BSOFT": {
        "yf": "BSOFT.NS", "name": "Birlasoft",
        "search": ['"Birlasoft"'],
        "match": ["birlasoft", "birla soft", r"\bbsoft\b"],
    },
}
STOCKS = list(COMPANY_ALIASES.keys())

# --------------------------------------------------------------------------
# FEEDS
# --------------------------------------------------------------------------
# Two kinds of feed:
#
#   kind="search"     The URL takes a {query} placeholder and is fetched once
#                     PER COMPANY. Google News works this way.
#
#   kind="broadcast"  A fixed section feed with no query parameter. Fetched
#                     ONCE PER RUN, then every item is matched against all
#                     tickers' aliases. Moneycontrol and Economic Times work
#                     this way. Fetching these per-ticker would pull the same
#                     document 12x per run for no benefit.
#
# ----------------------------------------------------------------------
# !! VERIFY THESE URLS BEFORE TRUSTING ANY OUTPUT: run --check-feeds. !!
#
# The Google News endpoint is confirmed working - it produced all 899
# headlines currently in your store. The Moneycontrol and Economic Times
# URLs below are the documented public RSS endpoints for those sites, but
# they could NOT be reached from the environment this script was written in,
# so treat them as UNVERIFIED until --check-feeds says otherwise. Publishers
# retire RSS endpoints without notice - that is exactly how the Yahoo feed
# below rotted, and how v1 ended up silently collecting nothing from it.
#
# A feed that returns 0 entries is logged and skipped, never fatal. If
# --check-feeds reports 0 for one of these, set enabled=False and find the
# current URL on the publisher's own RSS index page rather than guessing.
# ----------------------------------------------------------------------
FEEDS = [
    {
        "id": "google_news",
        "kind": "search",
        "enabled": True,
        "verified": True,          # confirmed: source of all 899 stored headlines
        "url": "https://news.google.com/rss/search?q={query}&hl=en-IN&gl=IN&ceid=IN:en",
        "weight": 1.0,
    },
    {
        "id": "moneycontrol",
        "kind": "broadcast",
        "enabled": True,
        "verified": False,         # <-- UNVERIFIED. Run --check-feeds.
        "url": "https://www.moneycontrol.com/rss/business.xml",
        "weight": 1.10,
        "publisher": "Moneycontrol",
        "domain": "moneycontrol.com",
    },
    {
        "id": "moneycontrol_markets",
        "kind": "broadcast",
        "enabled": True,
        "verified": False,         # <-- UNVERIFIED. Run --check-feeds.
        "url": "https://www.moneycontrol.com/rss/marketreports.xml",
        "weight": 1.10,
        "publisher": "Moneycontrol",
        "domain": "moneycontrol.com",
    },
    {
        "id": "economic_times",
        "kind": "broadcast",
        "enabled": True,
        "verified": False,         # <-- UNVERIFIED. Run --check-feeds.
        "url": "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms",
        "weight": 1.15,
        "publisher": "The Economic Times",
        "domain": "economictimes.indiatimes.com",
    },
    {
        "id": "economic_times_tech",
        "kind": "broadcast",
        "enabled": True,
        "verified": False,         # <-- UNVERIFIED. Run --check-feeds.
        "url": "https://economictimes.indiatimes.com/tech/rssfeeds/13357270.cms",
        "weight": 1.15,
        "publisher": "The Economic Times",
        "domain": "economictimes.indiatimes.com",
    },
    {
        # DEPRECATED. Yahoo retired this endpoint; it returns an empty or
        # invalid feed. Kept only so you can confirm that for yourself.
        "id": "yahoo_headline",
        "kind": "search",
        "enabled": False,
        "verified": False,
        "url": "https://feeds.finance.yahoo.com/rss/2.0/headline?s={yf}&region=IN&lang=en-IN",
        "weight": 0.8,
    },
]

# Which feed_id maps to which reporting column in the spreadsheet.
FEED_COUNT_COLUMNS = {
    "N_GoogleNews": ("google_news",),
    "N_Moneycontrol": ("moneycontrol", "moneycontrol_markets"),
    "N_EconomicTimes": ("economic_times", "economic_times_tech"),
}

# Per-publisher credibility weights; unlisted domains default to 1.0.
# These are EDITORIAL CHOICES, not measured values - state that in your report.
SOURCE_WEIGHTS = {
    "reuters.com": 1.30, "bloomberg.com": 1.30, "livemint.com": 1.15,
    "economictimes.indiatimes.com": 1.15, "business-standard.com": 1.15,
    "moneycontrol.com": 1.10, "thehindubusinessline.com": 1.10,
    "financialexpress.com": 1.05, "cnbctv18.com": 1.05, "ndtvprofit.com": 1.05,
    "businesstoday.in": 1.00, "marketwatch.com": 1.00, "cnbc.com": 1.00,
    "zeebiz.com": 0.85, "timesofindia.indiatimes.com": 0.85,
    "indiatoday.in": 0.85, "goodreturns.in": 0.80, "tradingview.com": 0.80,
    "marketsmojo.com": 0.75, "whalesbook.com": 0.75, "scanx.trade": 0.75,
}

# Publishers counted by N_Financial_Headlines: outlets whose primary beat is
# business/markets. This is a JUDGEMENT CALL about editorial focus, not a
# quality ranking - a general-news outlet can still break a good story.
FINANCIAL_DOMAINS = {
    "reuters.com", "bloomberg.com", "livemint.com",
    "economictimes.indiatimes.com", "business-standard.com", "moneycontrol.com",
    "thehindubusinessline.com", "financialexpress.com", "cnbctv18.com",
    "ndtvprofit.com", "businesstoday.in", "marketwatch.com", "cnbc.com",
    "zeebiz.com", "tradingview.com", "marketsmojo.com", "whalesbook.com",
    "scanx.trade", "goodreturns.in",
}

# Google News reports the publisher as a display string, not a domain. Without
# this map every row resolves to "news.google.com" and SOURCE_WEIGHTS never
# fires - which is exactly what happened to all 899 headlines in your store.
# Keys are lowercased display names as they appear in the feed.
PUBLISHER_DOMAINS = {
    "moneycontrol": "moneycontrol.com",
    "moneycontrol.com": "moneycontrol.com",
    "the economic times": "economictimes.indiatimes.com",
    "economic times": "economictimes.indiatimes.com",
    "et now": "economictimes.indiatimes.com",
    "business standard": "business-standard.com",
    "livemint": "livemint.com",
    "livemint.com": "livemint.com",
    "mint": "livemint.com",
    "ndtv profit": "ndtvprofit.com",
    "cnbc tv18": "cnbctv18.com",
    "cnbctv18": "cnbctv18.com",
    "cnbctv18.com": "cnbctv18.com",
    "business today": "businesstoday.in",
    "the times of india": "timesofindia.indiatimes.com",
    "times of india": "timesofindia.indiatimes.com",
    "the hindu businessline": "thehindubusinessline.com",
    "businessline": "thehindubusinessline.com",
    "the financial express": "financialexpress.com",
    "financial express": "financialexpress.com",
    "reuters": "reuters.com",
    "bloomberg": "bloomberg.com",
    "zee business": "zeebiz.com",
    "india today": "indiatoday.in",
    "marketwatch": "marketwatch.com",
    "tradingview": "tradingview.com",
    "marketsmojo": "marketsmojo.com",
    "whalesbook": "whalesbook.com",
    "scanx.trade": "scanx.trade",
    "goodreturns": "goodreturns.in",
    "cnbc": "cnbc.com",
    # long tail seen in the current store
    "business upturn": "businessupturn.com",
    "upstox": "upstox.com",
    "news18": "news18.com",
    "latestly": "latestly.com",
    "the hindu": "thehindu.com",
    "inshorts": "inshorts.com",
    "equitymaster": "equitymaster.com",
    "fortune india": "fortuneindia.com",
    "india infoline": "indiainfoline.com",
    "indiatimes": "indiatimes.com",
    "tipranks": "tipranks.com",
    "deccan chronicle": "deccanchronicle.com",
    "telecompaper": "telecompaper.com",
    "linkedin": "linkedin.com",
}
# DELIBERATELY PARTIAL. 161 distinct publisher names appear in the current
# store; mapping every one would mean guessing domains, and a wrong domain
# silently applies the wrong credibility weight. Unmapped publishers resolve
# to domain "" and weight 1.0 (neutral) - they are still counted correctly in
# N_Sources and Top_Source, which key on the NAME, not the domain.
# To add one, confirm the real domain first, then put it here.

# Ensemble weights. FinBERT is finance-domain-tuned so it carries the most.
W_FINBERT, W_VADER, W_LM = 0.50, 0.30, 0.20

NEGATORS = {
    "no", "not", "none", "never", "neither", "nor", "nobody", "nothing",
    "cannot", "cant", "wont", "dont", "doesnt", "didnt", "isnt", "arent",
    "wasnt", "werent", "without", "lacks", "lacking", "fails", "failed",
}


# ==========================================================================
# 1. LEXICON / MODEL LOADING
# ==========================================================================
def load_lm_dictionary(path: str) -> dict:
    """Loughran-McDonald master dictionary.

    Real column layout (verified against the 1993-2024 CSV in this project):
    Word, Seq_num, Word Count, ..., Negative, Positive, Uncertainty, Litigious,
    Strong_Modal, Weak_Modal, Constraining, Complexity, Syllables, Source.
    A non-zero value is the YEAR the word entered that category, so `> 0` is
    the correct membership test.
    """
    empty = {k: set() for k in ("pos", "neg", "unc", "lit", "con")}
    if not os.path.exists(path):
        log.warning("LM dictionary not found at %s -> LM_Score will be 0.0 everywhere.", path)
        return empty
    try:
        df = pd.read_csv(path, usecols=lambda c: c in (
            "Word", "Negative", "Positive", "Uncertainty", "Litigious", "Constraining"))
        df["Word"] = df["Word"].astype(str).str.lower()
        out = {
            "pos": set(df.loc[df["Positive"] > 0, "Word"]),
            "neg": set(df.loc[df["Negative"] > 0, "Word"]),
            "unc": set(df.loc[df["Uncertainty"] > 0, "Word"]),
            "lit": set(df.loc[df["Litigious"] > 0, "Word"]),
            "con": set(df.loc[df["Constraining"] > 0, "Word"]),
        }
        log.info("LM dictionary: %d positive / %d negative terms.",
                 len(out["pos"]), len(out["neg"]))
        return out
    except Exception as exc:                                    # noqa: BLE001
        log.error("Could not read LM dictionary (%s) -> LM_Score will be 0.0.", exc)
        return empty


def load_vader():
    import nltk
    from nltk.sentiment.vader import SentimentIntensityAnalyzer
    try:
        nltk.data.find("sentiment/vader_lexicon.zip")
    except LookupError:
        nltk.download("vader_lexicon", quiet=True)
    an = SentimentIntensityAnalyzer()
    # Finance terms VADER does not know. VADER's own per-token scale is
    # roughly -4..+4; these values are deliberately moderate.
    an.lexicon.update({
        "beat": 1.6, "beats": 1.6, "outperform": 2.0, "upgrade": 2.2, "upgrades": 2.2,
        "bullish": 2.4, "rally": 1.8, "surge": 2.0, "soars": 2.4, "buyback": 1.4,
        "dividend": 1.0, "bags": 1.6, "wins": 1.8, "deal": 0.8,
        "miss": -1.6, "misses": -1.6, "downgrade": -2.2, "downgrades": -2.2,
        "bearish": -2.4, "slump": -2.0, "plunge": -2.4, "tumbles": -2.2,
        "layoffs": -2.0, "attrition": -1.2, "probe": -1.6, "lawsuit": -1.8,
        "resigns": -1.2, "exits": -0.8, "downsizing": -1.8, "writedown": -2.0,
    })
    return an


def load_finbert():
    """ProsusAI/finbert as a 3-way probability distribution.

    `top_k=None` is the modern replacement for the deprecated
    `return_all_scores=True`. Older transformers releases only understand the
    latter, so both are attempted and the output shape is handled defensively
    rather than assumed.
    """
    from transformers import pipeline
    try:
        return pipeline("text-classification", model="ProsusAI/finbert",
                        framework="pt", top_k=None)
    except TypeError:
        return pipeline("text-classification", model="ProsusAI/finbert",
                        framework="pt", return_all_scores=True)


# ==========================================================================
# 2. TEXT UTILITIES
# ==========================================================================
_GOOGLE_SUFFIX = re.compile(r"\s+[-–—]\s+[^-–—]{2,40}$")
_WORD_RE = re.compile(r"[a-z][a-z'\-]+")


def strip_publisher(title: str) -> tuple[str, str]:
    """Google News formats titles as 'Real headline - Publisher Name'.

    Feeding the publisher into a sentiment model is noise. Returns
    (clean_title, publisher_or_empty).
    """
    m = _GOOGLE_SUFFIX.search(title or "")
    if m:
        return title[:m.start()].strip(), m.group(0).lstrip(" -–—").strip()
    return (title or "").strip(), ""


def normalise(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").replace("\xa0", " ")).strip()


def dedup_key(title: str) -> str:
    """Near-duplicate key: the distinct long tokens, sorted.

    Catches the same wire story republished under lightly edited headlines
    ("Infosys Q1 profit rises 8%" vs "Infosys Q1 profit up 8% YoY").
    """
    toks = sorted({w for w in _WORD_RE.findall(title.lower()) if len(w) > 3})
    return hashlib.sha1(" ".join(toks[:10]).encode()).hexdigest()[:16]


def content_id(ticker: str, title: str) -> str:
    """Stable primary key so re-runs update rather than duplicate."""
    base = f"{ticker}|{re.sub(r'[^a-z0-9]', '', title.lower())}"
    return hashlib.sha256(base.encode()).hexdigest()[:32]


_DOMAIN_STRIP = re.compile(r"^(www|m|amp)\.")


def resolve_publisher(source_name: str, link: str, feed: dict | None = None) -> tuple[str, str]:
    """Work out who actually published a headline. Returns (display, domain).

    THE BUG THIS FIXES: Google News RSS `link` values are
    news.google.com/rss/articles/CBMi... redirect stubs. Taking netloc off
    them yields "news.google.com" for every single item, which is why
    SOURCE_WEIGHTS matched 0 of the 899 headlines already in your store.
    The real publisher only ever appears in the entry's `source` field or as
    the " - Publisher" suffix on the title.

    Resolution order:
      1. A broadcast feed knows its own publisher - trust that.
      2. Map the display name through PUBLISHER_DOMAINS.
      3. If the display name already looks like a domain, use it.
      4. Fall back to the link's netloc, but ONLY if it is not the Google
         redirect host - otherwise return "" so callers can tell it is
         genuinely unknown rather than silently mis-attributing it.
    """
    if feed and feed.get("domain"):
        return feed.get("publisher") or feed["domain"], feed["domain"]

    name = (source_name or "").strip()
    key = name.lower()
    if key in PUBLISHER_DOMAINS:
        return name, PUBLISHER_DOMAINS[key]

    # e.g. source_name already given as "livemint.com" / "scanx.trade"
    if "." in key and " " not in key:
        return name, _DOMAIN_STRIP.sub("", key)

    netloc = _DOMAIN_STRIP.sub("", (urlparse(link or "").netloc or "").lower())
    if netloc and "news.google." not in netloc:
        return name or netloc, netloc

    # Known publisher name, unknown domain: keep the name, leave domain blank
    # so it weights at 1.0 rather than being mistaken for Google itself.
    return name, ""


def is_relevant(title: str, summary: str, ticker: str) -> tuple[bool, str]:
    """Word-boundary alias match. Returns (matched, which_alias)."""
    hay = f"{title} {summary}".lower()
    for alias in COMPANY_ALIASES[ticker]["match"]:
        pattern = alias if alias.startswith("\\b") else r"\b" + re.escape(alias) + r"\b"
        if re.search(pattern, hay):
            return True, alias
    return False, ""


# ==========================================================================
# 3. TRADING-DAY ALIGNMENT
# ==========================================================================
def load_holidays() -> set:
    """Optional NSE holiday list.

    Deliberately NOT hard-coded: NSE holidays change every year and inventing
    a list would be worse than having none. Drop a one-column CSV named `date`
    at sentiment/nse_holidays.csv, or install pandas_market_calendars and
    verify its NSE calendar against the official NSE circular before trusting
    it. Without this file, only weekends are skipped.
    """
    if not os.path.exists(HOLIDAYS_PATH):
        return set()
    try:
        df = pd.read_csv(HOLIDAYS_PATH)
        col = "date" if "date" in df.columns else df.columns[0]
        return set(pd.to_datetime(df[col], errors="coerce").dropna().dt.date)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("Could not read %s (%s) - weekends only.", HOLIDAYS_PATH, exc)
        return set()


def trading_date(published_utc: datetime, holidays: set) -> str:
    """Map a publish timestamp to the session it can first influence.

    News at 21:00 IST on Friday cannot move Friday's close, so it is attributed
    to Monday. This is the most common look-ahead-bias bug in news-sentiment
    pipelines, and v1 had it.
    """
    ist = published_utc.astimezone(IST)
    d = ist.date()
    if (ist.hour, ist.minute) >= MARKET_CLOSE_IST:
        d += timedelta(days=1)
    while d.weekday() >= 5 or d in holidays:      # 5=Sat, 6=Sun
        d += timedelta(days=1)
    return d.isoformat()


# ==========================================================================
# 4. SCORERS
# ==========================================================================
def score_lm(text: str, lm: dict) -> dict:
    """Loughran-McDonald counts with a 3-word negation window."""
    words = _WORD_RE.findall(text.lower())
    pos = neg = 0
    for i, w in enumerate(words):
        negated = any(p.replace("'", "") in NEGATORS for p in words[max(0, i - 3):i])
        if w in lm["pos"]:
            if negated:
                neg += 1
            else:
                pos += 1
        elif w in lm["neg"]:
            if negated:
                pos += 1
            else:
                neg += 1
    total = pos + neg
    return {
        "lm_pos": pos, "lm_neg": neg,
        "lm_unc": sum(1 for w in words if w in lm["unc"]),
        "lm_lit": sum(1 for w in words if w in lm["lit"]),
        "lm_words": len(words),
        # Polarity in [-1,1]; exactly 0.0 when no LM terms are present at all.
        "lm_score": (pos - neg) / total if total else 0.0,
        "lm_coverage": total / len(words) if words else 0.0,
    }


def score_vader(text: str, vader) -> dict:
    s = vader.polarity_scores(text)
    return {"v_neg": s["neg"], "v_neu": s["neu"], "v_pos": s["pos"],
            "vader_score": s["compound"]}


def score_finbert_batch(texts: list[str], fb, batch_size: int = 16) -> list[dict]:
    """Continuous score = p(positive) - p(negative), in [-1, 1].

    Handles both output shapes - list[list[dict]] (all scores) and list[dict]
    (single top label) - so it degrades gracefully across transformers versions.
    """
    blank = {"fb_pos": 0.0, "fb_neu": 1.0, "fb_neg": 0.0,
             "fb_label": "neutral", "fb_score": 0.0, "fb_conf": 0.0}
    if fb is None or not texts:
        return [dict(blank) for _ in texts]
    try:
        raw = fb(texts, truncation=True, max_length=512, batch_size=batch_size)
    except Exception as exc:                                    # noqa: BLE001
        log.error("FinBERT inference failed (%s) - FinBERT scores set to 0.", exc)
        return [dict(blank) for _ in texts]

    out = []
    for item in raw:
        probs = {"positive": 0.0, "neutral": 0.0, "negative": 0.0}
        if isinstance(item, dict):
            item = [item]
        for d in item:
            lbl = str(d.get("label", "")).lower()
            if lbl in probs:
                probs[lbl] = float(d.get("score", 0.0))
        label = max(probs, key=probs.get)
        out.append({
            "fb_pos": probs["positive"], "fb_neu": probs["neutral"],
            "fb_neg": probs["negative"], "fb_label": label,
            "fb_score": probs["positive"] - probs["negative"],
            "fb_conf": probs[label],
        })
    return out


# ==========================================================================
# 5. SCRAPING
# ==========================================================================
USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")


def fetch_feed(url: str, retries: int = 3, pause: float = 1.5):
    """feedparser with retries. Never raises - returns [] on total failure."""
    import feedparser
    for attempt in range(1, retries + 1):
        try:
            parsed = feedparser.parse(url, agent=USER_AGENT)
            entries = getattr(parsed, "entries", []) or []
            if entries:
                return entries
            log.debug("Empty feed (status=%s, try %d/%d): %s",
                      getattr(parsed, "status", None), attempt, retries, url)
        except Exception as exc:                                # noqa: BLE001
            log.debug("Feed error (try %d/%d): %s | %s", attempt, retries, exc, url)
        time.sleep(pause * attempt)
    return []


def entry_published_utc(entry):
    """published_parsed / updated_parsed are time.struct_time already in UTC."""
    for key in ("published_parsed", "updated_parsed"):
        st = entry.get(key)
        if st:
            try:
                return datetime(*st[:6], tzinfo=timezone.utc)
            except Exception:                                   # noqa: BLE001
                continue
    return None


def build_row(e, ticker: str, alias: str, feed: dict, now_utc: datetime,
              holidays: set) -> dict | None:
    """Turn one feed entry into a stored headline row for one ticker.

    Returns None if the entry has no usable title. The caller handles
    recency and duplicate-id filtering.
    """
    raw_title = normalise(e.get("title", ""))
    if not raw_title:
        return None
    title, pub_from_title = strip_publisher(raw_title)
    summary = normalise(re.sub(r"<[^>]+>", " ", e.get("summary", "")))[:600]

    pub = entry_published_utc(e)
    if pub is None:
        # Undated item: keep it, FLAG it, stamp it now. Do not silently
        # pretend it is today's news like v1 did.
        pub, dated = now_utc, 0
    else:
        dated = 1

    link = e.get("link", "") or ""
    src = ""
    if isinstance(e.get("source"), dict):
        src = e["source"].get("title", "") or ""
    src = src or pub_from_title
    display, domain = resolve_publisher(src, link, feed)

    meta = COMPANY_ALIASES[ticker]
    return {
        "id": content_id(ticker, title), "ticker": ticker, "company": meta["name"],
        "yf_symbol": meta["yf"], "title": title, "summary": summary,
        "url": link, "source_name": display, "source_domain": domain,
        "feed_id": feed["id"], "feed_weight": feed["weight"],
        "matched_alias": alias, "has_real_date": dated,
        "published_utc": pub.isoformat(),
        "published_ist": pub.astimezone(IST).isoformat(),
        "trading_date": trading_date(pub, holidays),
        "fetched_utc": now_utc.isoformat(),
        "dedup_key": dedup_key(title),
        # Headline length in characters, measured AFTER the " - Publisher"
        # suffix is stripped, so it reflects the actual editorial headline.
        "char_len": len(title),
        "word_len": len(title.split()),
    }


def check_feeds(days: int = 3) -> int:
    """Hit every declared feed once and report what actually comes back.

    Run this before trusting any output. The Moneycontrol / Economic Times
    URLs shipped in FEEDS could not be validated when this script was
    written; this is how you find out whether they are live on your network.
    """
    from urllib.parse import quote_plus

    probe = COMPANY_ALIASES["TCS"]
    log.info("%-24s %-10s %-9s %s", "FEED", "KIND", "ENTRIES", "URL")
    log.info("-" * 100)
    dead = 0
    for feed in FEEDS:
        if feed["kind"] == "search":
            url = feed["url"].format(
                query=quote_plus(f'{probe["search"][0]} when:{days}d'), yf=probe["yf"])
        else:
            url = feed["url"]
        n = len(fetch_feed(url, retries=2))
        status = "OK" if n else "*** 0 ENTRIES ***"
        if not n:
            dead += 1
        log.info("%-24s %-10s %-9s %s  %s",
                 feed["id"], feed["kind"], n, url[:58], status)
    log.info("-" * 100)
    if dead:
        log.warning("%d feed(s) returned nothing. Set enabled=False for those, or "
                    "find the current URL on the publisher's RSS index page. "
                    "Do not leave a dead feed enabled and assume it is working - "
                    "that is how v1 silently collected zero Yahoo headlines.", dead)
    return dead


def collect_headlines(tickers: list[str], days: int, holidays: set,
                      delay: float = 1.0) -> list[dict]:
    """Fetch from every enabled feed and return relevant, in-window headlines.

    Search feeds are queried once per company. Broadcast feeds (Moneycontrol,
    Economic Times) are fetched ONCE and then matched against every ticker,
    so a single item naming two companies yields a row for each.
    """
    from urllib.parse import quote_plus

    now_utc = datetime.now(timezone.utc)
    cutoff = now_utc - timedelta(days=days)
    rows: list[dict] = []
    seen_ids: set[str] = set()
    per_ticker: dict[str, int] = {t: 0 for t in tickers}

    def keep(row: dict) -> bool:
        """Recency + global de-duplication by content id."""
        if row is None:
            return False
        if datetime.fromisoformat(row["published_utc"]) < cutoff:
            return False
        if row["id"] in seen_ids:
            return False
        seen_ids.add(row["id"])
        rows.append(row)
        per_ticker[row["ticker"]] = per_ticker.get(row["ticker"], 0) + 1
        return True

    search_feeds = [f for f in FEEDS if f["enabled"] and f["kind"] == "search"]
    broadcast_feeds = [f for f in FEEDS if f["enabled"] and f["kind"] == "broadcast"]

    # ---- 1. per-company search feeds ----
    for ticker in tickers:
        meta = COMPANY_ALIASES[ticker]
        for feed in search_feeds:
            for q in meta["search"]:
                # `when:Nd` bounds Google News results by recency. If your
                # result counts look wrong, verify this operator is still honoured.
                query = quote_plus(f"{q} when:{days}d")
                url = feed["url"].format(query=query, yf=meta["yf"])
                for e in fetch_feed(url):
                    title, _ = strip_publisher(normalise(e.get("title", "")))
                    summary = normalise(re.sub(r"<[^>]+>", " ", e.get("summary", "")))
                    ok, alias = is_relevant(title, summary, ticker)
                    if ok:
                        keep(build_row(e, ticker, alias, feed, now_utc, holidays))
                time.sleep(delay)      # be polite; avoid rate limiting

    # ---- 2. broadcast feeds: fetch once, fan out across all tickers ----
    for feed in broadcast_feeds:
        entries = fetch_feed(feed["url"])
        if not entries:
            log.warning("Feed '%s' returned 0 entries - check the URL with "
                        "--check-feeds.", feed["id"])
            time.sleep(delay)
            continue
        matched = 0
        for e in entries:
            title, _ = strip_publisher(normalise(e.get("title", "")))
            summary = normalise(re.sub(r"<[^>]+>", " ", e.get("summary", "")))
            for ticker in tickers:
                ok, alias = is_relevant(title, summary, ticker)
                if ok and keep(build_row(e, ticker, alias, feed, now_utc, holidays)):
                    matched += 1
        log.info("  feed %-22s %4d entries -> %3d relevant",
                 feed["id"], len(entries), matched)
        time.sleep(delay)

    for ticker in tickers:
        log.info("  %-11s %-38s %3d headlines",
                 ticker, COMPANY_ALIASES[ticker]["name"], per_ticker.get(ticker, 0))
    return rows


# ==========================================================================
# 6. STORAGE
# ==========================================================================
HEADLINE_COLUMNS = [
    "id", "ticker", "company", "yf_symbol", "title", "summary", "url",
    "source_name", "source_domain", "feed_id", "feed_weight", "matched_alias",
    "has_real_date", "published_utc", "published_ist", "trading_date",
    "fetched_utc", "dedup_key", "dup_group", "dup_size", "char_len", "word_len",
    "v_neg", "v_neu", "v_pos", "vader_score",
    "lm_pos", "lm_neg", "lm_unc", "lm_lit", "lm_words", "lm_score", "lm_coverage",
    "fb_pos", "fb_neu", "fb_neg", "fb_label", "fb_score", "fb_conf",
    "composite", "weight",
]

NUMERIC_HEADLINE_COLS = [
    "feed_weight", "has_real_date", "dup_size", "char_len", "word_len",
    "v_neg", "v_neu", "v_pos",
    "vader_score", "lm_pos", "lm_neg", "lm_unc", "lm_lit", "lm_words",
    "lm_score", "lm_coverage", "fb_pos", "fb_neu", "fb_neg", "fb_score",
    "fb_conf", "composite", "weight",
]


def init_db(path: str) -> sqlite3.Connection:
    con = sqlite3.connect(path)
    cols = ",\n  ".join('"%s" %s' % (c, "TEXT PRIMARY KEY" if c == "id" else "TEXT")
                        for c in HEADLINE_COLUMNS)
    con.execute("CREATE TABLE IF NOT EXISTS headlines (\n  %s\n)" % cols)
    existing = {row[1] for row in con.execute("PRAGMA table_info(headlines)")}
    for column in HEADLINE_COLUMNS:
        if column not in existing:
            con.execute('ALTER TABLE headlines ADD COLUMN "%s" TEXT' % column)
    con.execute("CREATE INDEX IF NOT EXISTS ix_td ON headlines(trading_date, ticker)")
    con.commit()
    return con


def import_csv_headlines(con: sqlite3.Connection, path: str) -> int:
    if not os.path.exists(path):
        return 0
    frame = pd.read_csv(path, dtype=str, keep_default_na=False)
    for column in HEADLINE_COLUMNS:
        if column not in frame.columns:
            frame[column] = None
    frame = frame[HEADLINE_COLUMNS]
    placeholders = ",".join("?" * len(HEADLINE_COLUMNS))
    columns = ",".join('"%s"' % column for column in HEADLINE_COLUMNS)
    before = con.total_changes
    con.executemany(
        "INSERT OR IGNORE INTO headlines (%s) VALUES (%s)" % (columns, placeholders),
        frame.itertuples(index=False, name=None),
    )
    con.commit()
    return con.total_changes - before


def upsert_headlines(con: sqlite3.Connection, rows: list[dict]) -> int:
    if not rows:
        return 0
    ph = ",".join("?" * len(HEADLINE_COLUMNS))
    cols = ",".join('"%s"' % c for c in HEADLINE_COLUMNS)
    data = [tuple(None if r.get(c) is None else str(r.get(c)) for c in HEADLINE_COLUMNS)
            for r in rows]
    con.executemany("INSERT OR REPLACE INTO headlines (%s) VALUES (%s)" % (cols, ph), data)
    con.commit()
    return len(data)


def read_headlines(con: sqlite3.Connection) -> pd.DataFrame:
    df = pd.read_sql_query("SELECT * FROM headlines", con)
    for c in NUMERIC_HEADLINE_COLS:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    return df



class HeadlineStore:
    """SQLite-backed headline store with an automatic CSV fallback.

    WHY THE FALLBACK: this project lives in a OneDrive-synced folder. Cloud
    sync layers (and network / virtual filesystems generally) do not support
    the byte-range locking SQLite needs, and raise
    `sqlite3.OperationalError: disk I/O error` on the very first CREATE TABLE.
    That is a real, reproducible failure - not a hypothetical. So: try SQLite,
    and if the filesystem refuses, degrade to a CSV store keyed on `id`.
    The rest of the pipeline cannot tell the difference.
    """

    def __init__(self, db_path: str, csv_path: str):
        self.csv_path = csv_path
        self.con = None
        try:
            self.con = init_db(db_path)
            imported = import_csv_headlines(self.con, csv_path)
            self.mode = "sqlite"
            if imported:
                log.info("Imported %d CSV-only headlines into SQLite.", imported)
        except Exception as exc:                                # noqa: BLE001
            log.warning("SQLite unavailable or migration failed (%s). Falling back to CSV store: %s",
                        exc, os.path.basename(csv_path))
            self.mode = "csv"

    def upsert(self, rows: list[dict]) -> int:
        if not rows:
            return 0
        if self.mode == "sqlite":
            try:
                return upsert_headlines(self.con, rows)
            except Exception as exc:                            # noqa: BLE001
                log.warning("SQLite write failed (%s) - switching to CSV store.", exc)
                self.mode = "csv"
        new = pd.DataFrame(rows)
        for c in HEADLINE_COLUMNS:
            if c not in new.columns:
                new[c] = None
        new = new[HEADLINE_COLUMNS]
        if os.path.exists(self.csv_path):
            try:
                old = pd.read_csv(self.csv_path, dtype=str)
                new = pd.concat([old, new], ignore_index=True)
            except Exception as exc:                            # noqa: BLE001
                log.warning("Could not read existing %s (%s) - overwriting.",
                            self.csv_path, exc)
        new = new.drop_duplicates(subset=["id"], keep="last")
        new.to_csv(self.csv_path, index=False, encoding="utf-8")
        return len(rows)

    def read(self) -> pd.DataFrame:
        if self.mode == "sqlite":
            try:
                return read_headlines(self.con)
            except Exception as exc:                            # noqa: BLE001
                log.warning("SQLite read failed (%s) - switching to CSV store.", exc)
                self.mode = "csv"
        if not os.path.exists(self.csv_path):
            return pd.DataFrame(columns=HEADLINE_COLUMNS)
        df = pd.read_csv(self.csv_path, dtype=str)
        for c in NUMERIC_HEADLINE_COLS:
            if c in df.columns:
                df[c] = pd.to_numeric(df[c], errors="coerce")
        return df


# ==========================================================================
# 7. AGGREGATION
# ==========================================================================
# THE OUTPUT CONTRACT.
# ---------------------------------------------------------------------
# One row per (Date, Company). The first nine columns are the existing
# fields and are NOT to be renamed or reordered - FINAL YEAR PROJ.py and the
# v1-era notebooks read them positionally in places. Everything after
# Source_Type is additive.
OUTPUT_COLUMNS = [
    # ---- existing fields, unchanged ----
    "Date",                   # trading day the news can first act on (no time part)
    "Company",                # NSE ticker; join key with the price data
    "VADER_Score",            # weighted mean VADER compound,      [-1, 1]
    "LM_Score",               # weighted mean Loughran-McDonald,   [-1, 1]
    "FinBERT_Score",          # weighted mean p(pos) - p(neg),     [-1, 1]
    "Composite_Score",        # 0.50*FinBERT + 0.30*VADER + 0.20*LM
    "N_Headlines",            # total headlines behind the row; 0 for legacy rows
    "Composite_Lag1",         # previous session's composite, same company (causal)
    "Source_Type",            # "scraped" (auditable) | "legacy" (inherited)

    # ---- headline length ----
    "Avg_Headline_Length",    # mean characters, publisher suffix already stripped
    "Avg_Headline_Words",     # mean whitespace-delimited tokens

    # ---- source / publisher provenance ----
    "N_Sources",              # distinct publishers covering the company that day
    "Top_Source",             # publisher contributing the most headlines
    "N_Financial_Headlines",  # subset from business/markets outlets (FINANCIAL_DOMAINS)

    # ---- per-feed counts ----
    "N_GoogleNews",
    "N_Moneycontrol",
    "N_EconomicTimes",

    # ---- duplication ----
    "N_Unique_Stories",       # distinct near-duplicate clusters (Jaccard >= DUP_JACCARD)
    "N_Duplicates",           # N_Headlines - N_Unique_Stories
    "Dup_Ratio",              # N_Duplicates / N_Headlines; 0 when no headlines
]

# Emitted only with --full-columns. Deliberately excludes Neu_Ratio and
# Sentiment_Momentum, which are exact functions of columns already present.
DIAGNOSTIC_COLUMNS = [
    "Pos_Ratio", "Neg_Ratio", "Dispersion", "Model_Agreement", "VADER_Std",
    "FinBERT_Std", "FinBERT_Conf", "LM_Coverage", "Dated_Ratio", "Confidence",
]

# Additive columns that are counts: a legacy row genuinely has zero of each,
# so 0 is the honest fill, not a guess.
_COUNT_FILL_ZERO = [
    "N_Sources", "N_Financial_Headlines", "N_GoogleNews", "N_Moneycontrol",
    "N_EconomicTimes", "N_Unique_Stories", "N_Duplicates",
]
# These are averages/ratios with no meaningful value when there are no
# headlines. NaN says "unknown"; 0 would be a lie (a 0-character headline).
_MEAN_FILL_NAN = ["Avg_Headline_Length", "Avg_Headline_Words"]


def aggregate(df: pd.DataFrame) -> pd.DataFrame:
    """Weighted daily x company aggregates, one row per (Date, Company).

    History-dependent features (Composite_Lag1) are NOT computed here - they
    are computed in finalise(), after this frame has been merged with any
    pre-existing spreadsheet. Computing them here, as v2 did, gives a wrong
    lag at the join boundary.
    """
    if df.empty:
        return pd.DataFrame()

    df = df.copy()
    # .dt.normalize() strips any time component so the (Date, Company) key is
    # stable and midnight-vs-timestamp cannot spawn duplicate rows later.
    df["Date"] = pd.to_datetime(df["trading_date"], errors="coerce").dt.normalize()
    df = df.dropna(subset=["Date"])
    if df.empty:
        return pd.DataFrame()

    recs = []
    for (date, ticker), g in df.groupby(["Date", "ticker"], sort=True):
        w = g["weight"].fillna(1.0).to_numpy(float)
        wsum = w.sum() if w.sum() > 0 else 1.0

        def wmean(col, _g=g, _w=w, _s=wsum):
            v = _g[col].fillna(0.0).to_numpy(float)
            return float(np.sum(v * _w) / _s)

        comp = g["composite"].fillna(0.0).to_numpy(float)
        n = len(g)
        # Cross-model agreement: 1.0 = all three models agree on direction.
        stack = np.vstack([np.sign(g["vader_score"].fillna(0).to_numpy(float)),
                           np.sign(g["lm_score"].fillna(0).to_numpy(float)),
                           np.sign(g["fb_score"].fillna(0).to_numpy(float))])
        agreement = float(np.mean(np.abs(stack.mean(axis=0))))

        # ---- duplication ----
        # dup_group is the Jaccard cluster id assigned by cluster_duplicates();
        # dedup_key is the older exact-token-set hash, used as a fallback for
        # rows stored before clustering existed.
        n_unique = (int(g["dup_group"].nunique()) if "dup_group" in g.columns
                    and g["dup_group"].notna().any()
                    else int(g["dedup_key"].nunique()))
        n_dupes = max(0, n - n_unique)

        # ---- publisher provenance ----
        # N_Sources counts distinct publisher NAMES, not domains. The name is
        # what the feed actually reports and is always exact; the domain is a
        # lookup that is deliberately incomplete (see PUBLISHER_DOMAINS), so
        # counting domains would collapse every unmapped outlet into one
        # blank bucket and badly understate source diversity.
        domains = g["source_domain"].fillna("").astype(str).str.strip().str.lower()
        names = g["source_name"].fillna("").astype(str).str.strip()
        real_names = names[names != ""]
        top_source = real_names.value_counts().idxmax() if not real_names.empty else ""

        # ---- per-feed counts ----
        feed_ids = g["feed_id"].fillna("").astype(str)
        feed_counts = {col: int(feed_ids.isin(ids).sum())
                       for col, ids in FEED_COUNT_COLUMNS.items()}

        # ---- headline length (publisher suffix already stripped upstream) ----
        # NB: DataFrame.get() on a MISSING column returns None, not an empty
        # Series, and pd.to_numeric(None) collapses to a scalar nan - so test
        # for the column explicitly rather than relying on .get().
        titles = g["title"].fillna("").astype(str) if "title" in g.columns \
            else pd.Series([""] * n, index=g.index)
        char_len = (pd.to_numeric(g["char_len"], errors="coerce")
                    if "char_len" in g.columns else titles.str.len())
        if char_len.isna().all():
            char_len = titles.str.len()
        word_len = (pd.to_numeric(g["word_len"], errors="coerce")
                    if "word_len" in g.columns else pd.Series(np.nan, index=g.index))
        if word_len.isna().all():
            # Rows stored before word_len existed: recover it from the title
            # rather than reporting a column of NaN.
            word_len = titles.str.split().str.len()

        dispersion = float(np.std(comp)) if n > 1 else 0.0

        recs.append({
            # --- existing fields (DO NOT rename) ---
            "Date": date,
            "Company": ticker,
            "VADER_Score": wmean("vader_score"),
            "LM_Score": wmean("lm_score"),
            "FinBERT_Score": wmean("fb_score"),
            "Composite_Score": wmean("composite"),
            "N_Headlines": n,
            "Source_Type": "scraped",
            # Composite_Lag1 is added in finalise(), post-merge.

            # --- headline length ---
            "Avg_Headline_Length": float(char_len.mean()) if char_len.notna().any() else np.nan,
            "Avg_Headline_Words": float(word_len.mean()) if word_len.notna().any() else np.nan,

            # --- source provenance ---
            "N_Sources": int(real_names.nunique()),
            "Top_Source": top_source,
            "N_Financial_Headlines": int(domains.isin(FINANCIAL_DOMAINS).sum()),

            # --- per-feed counts ---
            **feed_counts,

            # --- duplication ---
            "N_Unique_Stories": n_unique,
            "N_Duplicates": n_dupes,
            "Dup_Ratio": (n_dupes / n) if n else 0.0,

            # --- diagnostics; kept only with --full-columns ---
            "Pos_Ratio": float((comp > 0.05).mean()),
            "Neg_Ratio": float((comp < -0.05).mean()),
            # Neu_Ratio omitted on purpose: == 1 - Pos_Ratio - Neg_Ratio.
            "Dispersion": dispersion,
            "Model_Agreement": agreement,
            "VADER_Std": float(g["vader_score"].std(ddof=0)) if n > 1 else 0.0,
            "FinBERT_Std": float(g["fb_score"].std(ddof=0)) if n > 1 else 0.0,
            "FinBERT_Conf": float(g["fb_conf"].fillna(0).mean()),
            "LM_Coverage": float(g["lm_coverage"].fillna(0).mean()),
            "Dated_Ratio": float(g["has_real_date"].fillna(0).mean()),
            # Confidence: more distinct stories + more model agreement + less spread.
            "Confidence": float(np.clip(
                min(1.0, n_unique / 5.0) * agreement * (1.0 - min(1.0, dispersion)),
                0.0, 1.0)),
        })

    return pd.DataFrame(recs).sort_values(["Date", "Company"]).reset_index(drop=True)


def merge_with_existing(daily: pd.DataFrame, path: str) -> pd.DataFrame:
    """Fold newly aggregated rows into whatever the spreadsheet already holds.

    Pre-existing rows this run has no headlines for (your 2024-2026 history)
    are preserved. On a (Date, Company) collision the NEW row wins, because it
    is the one with a live audit trail behind it.
    """
    if not os.path.exists(path):
        return daily
    try:
        old = pd.read_excel(path)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("Could not read existing %s (%s) - writing fresh.", path, exc)
        return daily

    if old.empty or "Date" not in old.columns or "Company" not in old.columns:
        log.warning("Existing %s has no usable Date/Company columns - writing fresh.",
                    os.path.basename(path))
        return daily

    old["Date"] = pd.to_datetime(old["Date"], errors="coerce").dt.normalize()
    old = old.dropna(subset=["Date", "Company"])
    old["Company"] = old["Company"].astype(str).str.strip()

    # Rows the old sheet never labelled: infer from whether real evidence
    # (N_Headlines) was ever recorded for them.
    if "Source_Type" not in old.columns:
        has_evidence = (pd.to_numeric(old["N_Headlines"], errors="coerce").notna()
                        if "N_Headlines" in old.columns else False)
        old["Source_Type"] = np.where(has_evidence, "scraped", "legacy")

    return pd.concat([old, daily], ignore_index=True) if not daily.empty else old


def finalise(daily: pd.DataFrame, full_columns: bool = False) -> pd.DataFrame:
    """Deduplicate, backfill, add the causal lag, and enforce the schema.

    Runs on the MERGED frame so every history-dependent value is computed over
    the whole timeline, not just the slice this run happened to scrape.
    """
    if daily.empty:
        return pd.DataFrame(columns=OUTPUT_COLUMNS)

    out = daily.copy()
    out["Date"] = pd.to_datetime(out["Date"], errors="coerce").dt.normalize()
    out["Company"] = out["Company"].astype(str).str.strip()
    out = out.dropna(subset=["Date", "Company"])

    # ---- 1. de-duplicate on the real key ----
    # Date is normalised to datetime FIRST. v1 dropped duplicates while Date
    # was still a mix of str and Timestamp, so "2026-07-04" != Timestamp(...)
    # and both rows survived - that is where the 12 twin rows came from.
    before = len(out)
    out = (out.sort_values(["Date", "Company"])
              .drop_duplicates(subset=["Date", "Company"], keep="last")
              .reset_index(drop=True))
    removed = before - len(out)
    if removed:
        log.info("Removed %d duplicate (Date, Company) row(s).", removed)

    # ---- 2. guarantee the numeric contract columns exist ----
    for col in ("VADER_Score", "LM_Score", "FinBERT_Score",
                "Composite_Score", "N_Headlines"):
        if col not in out.columns:
            out[col] = np.nan
        out[col] = pd.to_numeric(out[col], errors="coerce")

    # ---- 3. backfill Composite_Score using the SAME documented blend ----
    # Only where missing; scraped rows keep their headline-weighted value,
    # which is not identical to a blend of the three column means.
    missing = out["Composite_Score"].isna()
    if missing.any():
        out.loc[missing, "Composite_Score"] = (
            W_FINBERT * out.loc[missing, "FinBERT_Score"].fillna(0.0)
            + W_VADER * out.loc[missing, "VADER_Score"].fillna(0.0)
            + W_LM * out.loc[missing, "LM_Score"].fillna(0.0)
        )
        log.info("Backfilled Composite_Score for %d row(s) from the 0.50/0.30/0.20 "
                 "FinBERT/VADER/LM blend.", int(missing.sum()))

    # ---- 4. Source_Type ----
    if "Source_Type" not in out.columns:
        out["Source_Type"] = np.nan
    out["Source_Type"] = out["Source_Type"].where(
        out["Source_Type"].isin(["scraped", "legacy"]),
        np.where(out["N_Headlines"].notna(), "scraped", "legacy"))

    # Legacy rows have no headlines behind them. 0 states that honestly; NaN
    # would silently become 0 in most downstream scalers anyway.
    out["N_Headlines"] = out["N_Headlines"].fillna(0).astype(int)

    # ---- 5. additive columns: 0 for counts, NaN for averages ----
    for col in _COUNT_FILL_ZERO:
        if col not in out.columns:
            out[col] = 0
        out[col] = pd.to_numeric(out[col], errors="coerce").fillna(0).astype(int)
    for col in _MEAN_FILL_NAN:
        if col not in out.columns:
            out[col] = np.nan
        out[col] = pd.to_numeric(out[col], errors="coerce")
    if "Top_Source" not in out.columns:
        out["Top_Source"] = ""
    out["Top_Source"] = out["Top_Source"].fillna("").astype(str)
    # Recompute rather than fill: keeps it consistent if either input changed.
    out["Dup_Ratio"] = np.where(out["N_Headlines"] > 0,
                                out["N_Duplicates"] / out["N_Headlines"].replace(0, 1),
                                0.0)

    # ---- 6. causal lag, computed across the FULL merged history ----
    out = out.sort_values(["Company", "Date"]).reset_index(drop=True)
    out["Composite_Lag1"] = out.groupby("Company")["Composite_Score"].shift(1)

    # ---- 7. enforce the schema ----
    cols = list(OUTPUT_COLUMNS)
    if full_columns:
        cols += [c for c in DIAGNOSTIC_COLUMNS if c in out.columns]
    for c in cols:
        if c not in out.columns:
            out[c] = np.nan

    return out[cols].sort_values(["Date", "Company"]).reset_index(drop=True)


def build_index(daily: pd.DataFrame) -> pd.DataFrame:
    """One row per date: the IT-sector aggregate.

    This file exists because FINAL YEAR PROJ.py merges sentiment on Date ALONE.
    With 12 companies per date, that merge fans every price row out 12x and
    silently corrupts the training set. Either merge on ['Date','Company']
    (correct) or merge THIS file (safe).
    """
    if daily.empty:
        return pd.DataFrame()
    d = daily.copy()
    if "N_Headlines" in d:
        d["_w"] = pd.to_numeric(d["N_Headlines"], errors="coerce").fillna(1).clip(lower=1)
    else:
        d["_w"] = 1.0
    rows = []
    for date, g in d.groupby("Date", sort=True):
        w = np.asarray(g["_w"], dtype=float)
        rows.append({
            "Date": date,
            "VADER_Score": float(np.average(g["VADER_Score"].fillna(0), weights=w)),
            "LM_Score": float(np.average(g["LM_Score"].fillna(0), weights=w)),
            "FinBERT_Score": float(np.average(g["FinBERT_Score"].fillna(0), weights=w)),
            "Composite_Score": float(np.average(g["Composite_Score"].fillna(0), weights=w))
            if "Composite_Score" in g.columns else 0.0,
            "N_Headlines": int(g["_w"].sum()),
            "N_Companies_Covered": int(g["Company"].nunique()),
            "Breadth": float((g["VADER_Score"].fillna(0) > 0).mean()),
            "Cross_Sec_Dispersion": float(g["VADER_Score"].fillna(0).std(ddof=0)),
        })
    return pd.DataFrame(rows)


def safe_int(value, default=0) -> int:
    if pd.isna(value):
        return default
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def safe_float(value, default=0.0) -> float:
    if pd.isna(value):
        return default
    try:
        out = float(value)
        return default if math.isnan(out) else out
    except (TypeError, ValueError):
        return default


# ==========================================================================
# 8. HASH CHAIN  (the data-integrity half of "blockchain-secured")
# ==========================================================================
def merkle_root(leaves: list[str]) -> str:
    """Standard binary Merkle root; an odd trailing node is duplicated."""
    if not leaves:
        return hashlib.sha256(b"").hexdigest()
    lvl = [hashlib.sha256(x.encode()).hexdigest() for x in sorted(leaves)]
    while len(lvl) > 1:
        if len(lvl) % 2:
            lvl.append(lvl[-1])
        lvl = [hashlib.sha256((lvl[i] + lvl[i + 1]).encode()).hexdigest()
               for i in range(0, len(lvl), 2)]
    return lvl[0]


def build_ledger(daily: pd.DataFrame, headlines: pd.DataFrame, path: str) -> int:
    """Rebuild the whole chain deterministically from the stored data.

    Deterministic rebuild is the point: if any stored headline or score is
    altered, that day's Merkle root changes, so every subsequent block hash
    changes and tampering is detectable. Anchor the final `hash` (or each
    `merkle_root`) on-chain if you want external notarisation.
    """
    if daily.empty:
        return 0

    leaves_by_key = defaultdict(list)
    if not headlines.empty:
        hl = headlines.copy()
        hl["Date"] = pd.to_datetime(hl["trading_date"], errors="coerce")
        for _, r in hl.dropna(subset=["Date"]).iterrows():
            key = (r["Date"].date().isoformat(), r["ticker"])
            leaves_by_key[key].append("%s:%.8f" % (r["id"], float(r.get("composite") or 0.0)))

    prev = "0" * 64
    ordered = daily.sort_values(["Date", "Company"]).reset_index(drop=True)
    with open(path, "w", encoding="utf-8") as fh:
        for i, r in ordered.iterrows():
            key = (pd.Timestamp(r["Date"]).date().isoformat(), str(r["Company"]))
            payload = {
                "index": int(i), "date": key[0], "company": key[1],
                "n_headlines": safe_int(r.get("N_Headlines"), 0),
                "vader": round(safe_float(r.get("VADER_Score"), 0.0), 8),
                "lm": round(safe_float(r.get("LM_Score"), 0.0), 8),
                "finbert": round(safe_float(r.get("FinBERT_Score"), 0.0), 8),
                "composite": round(safe_float(r.get("Composite_Score"), 0.0), 8),
                "merkle_root": merkle_root(leaves_by_key.get(key, [])),
                "prev_hash": prev,
            }
            body = json.dumps(payload, sort_keys=True, separators=(",", ":"))
            h = hashlib.sha256(body.encode()).hexdigest()
            payload["hash"] = h
            fh.write(json.dumps(payload, sort_keys=True) + "\n")
            prev = h
    return len(ordered)


def verify_ledger(path: str) -> bool:
    if not os.path.exists(path):
        log.error("No ledger at %s", path)
        return False
    prev, n = "0" * 64, 0
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            blk = json.loads(line)
            stored = blk.pop("hash")
            if blk["prev_hash"] != prev:
                log.error("Chain broken at block %s (prev_hash mismatch).", blk["index"])
                return False
            body = json.dumps(blk, sort_keys=True, separators=(",", ":"))
            if hashlib.sha256(body.encode()).hexdigest() != stored:
                log.error("Block %s has been tampered with.", blk["index"])
                return False
            prev, n = stored, n + 1
    log.info("Ledger OK: %d blocks, tip=%s...", n, prev[:16])
    return True


# ==========================================================================
# 9. PIPELINE
# ==========================================================================
DUP_JACCARD = 0.55      # token-overlap threshold for "same story"


def cluster_duplicates(rows: list[dict]) -> None:
    """Group near-identical stories within the same (ticker, trading_date).

    An exact token-set hash is too brittle: "Infosys Q1 profit rises 8%, beats
    estimates" and "Q1 profit of Infosys rises 8% YoY" are the same story but
    hash differently. Greedy Jaccard clustering catches them. Cost is O(k^2)
    per company-day, where k is a handful of headlines - negligible.

    Mutates each row in place, setting `dup_group` and `dup_size`.
    """
    buckets = defaultdict(list)
    for r in rows:
        buckets[(r.get("ticker"), r.get("trading_date"))].append(r)

    for (ticker, td), grp in buckets.items():
        toks = [{w for w in _WORD_RE.findall((r.get("title") or "").lower()) if len(w) > 3}
                for r in grp]
        centroids: list[set] = []
        assign: list[int] = []
        for t in toks:
            placed = False
            for ci, c in enumerate(centroids):
                union = len(t | c)
                if union and len(t & c) / union >= DUP_JACCARD:
                    assign.append(ci)
                    centroids[ci] = c | t
                    placed = True
                    break
            if not placed:
                centroids.append(set(t))
                assign.append(len(centroids) - 1)
        sizes = defaultdict(int)
        for ci in assign:
            sizes[ci] += 1
        for r, ci in zip(grp, assign):
            r["dup_group"] = "%s|%s|%d" % (ticker, td, ci)
            r["dup_size"] = sizes[ci]


def repair_publishers(rows: list[dict]) -> int:
    """Re-resolve source_domain for rows stored before resolve_publisher().

    Those rows all carry source_domain="news.google.com" (the redirect host),
    so their credibility weight was 1.0 regardless of who published them, and
    N_Sources / N_Financial_Headlines would count them as a single source
    called "Google News". Purely local - no network, no re-scoring.
    Returns the number of rows changed.
    """
    fixed = 0
    for r in rows:
        dom = (r.get("source_domain") or "").strip().lower()
        if dom and "news.google." not in dom:
            continue
        display, domain = resolve_publisher(r.get("source_name") or "",
                                            r.get("url") or "", None)
        if domain != dom:
            r["source_domain"] = domain
            if display:
                r["source_name"] = display
            fixed += 1
    return fixed


def score_rows(rows: list[dict], lm: dict, vader, fb) -> list[dict]:
    """Attach VADER + LM + FinBERT + composite + weight to each headline."""
    if not rows:
        return rows
    texts = [("%s. %s" % (r.get("title") or "", r.get("summary") or "")).strip()
             for r in rows]

    log.info("Scoring %d headlines (FinBERT %s)...", len(rows), "on" if fb else "off")
    fb_scores = score_finbert_batch(texts, fb)

    cluster_duplicates(rows)

    for r, txt, fbs in zip(rows, texts, fb_scores):
        r.update(score_vader(txt, vader))
        r.update(score_lm(txt, lm))
        r.update(fbs)
        r["composite"] = (W_FINBERT * r["fb_score"]
                          + W_VADER * r["vader_score"]
                          + W_LM * r["lm_score"])
        # Syndicated duplicates must not dominate the daily mean. Ten copies of
        # one PTI story contribute sqrt(10)~3.2 units of evidence, not 10.
        dup_penalty = 1.0 / math.sqrt(max(1, int(r.get("dup_size") or 1)))
        # An unresolved publisher ("") weights at 1.0 - neutral, not penalised.
        # Before resolve_publisher() this lookup ALWAYS missed, because every
        # source_domain was "news.google.com". See the v4 notes, item (i).
        r["weight"] = (SOURCE_WEIGHTS.get(r.get("source_domain") or "", 1.0)
                       * float(r.get("feed_weight") or 1.0) * dup_penalty)
        # Backfill length fields for rows re-scored from an older store.
        title = r.get("title") or ""
        if not r.get("char_len"):
            r["char_len"] = len(title)
        if not r.get("word_len"):
            r["word_len"] = len(title.split())
    return rows


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="News collection + sentiment scoring.")
    p.add_argument("--stocks", nargs="*", default=STOCKS, help="Subset of tickers.")
    p.add_argument("--days", type=int, default=3, help="News recency window in days.")
    p.add_argument("--no-finbert", action="store_true", help="Skip the transformer model.")
    p.add_argument("--rebuild", action="store_true", help="Re-aggregate from DB; no network.")
    p.add_argument("--rescore", action="store_true", help="Re-score every stored headline.")
    p.add_argument("--verify-chain", action="store_true", help="Verify the ledger and exit.")
    p.add_argument("--delay", type=float, default=1.0, help="Seconds between feed requests.")
    p.add_argument("--check-feeds", action="store_true",
                   help="Probe every declared feed URL, report entry counts, and exit. "
                        "Run this first - the Moneycontrol/ET URLs are UNVERIFIED.")
    p.add_argument("--repair-sources", action="store_true",
                   help="Re-resolve publisher domains for already-stored headlines "
                        "(fixes the news.google.com attribution bug). No network.")
    p.add_argument("--full-columns", action="store_true",
                   help="Also write the diagnostic columns (see DIAGNOSTIC_COLUMNS).")
    p.add_argument("--clean-only", action="store_true",
                   help="Dedupe and re-shape the existing SentiScore.xlsx in place; "
                        "no network, no scoring.")
    p.add_argument("-v", "--verbose", action="store_true")
    args = p.parse_args(argv)

    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(levelname)-7s %(message)s")

    if args.verify_chain:
        return 0 if verify_ledger(LEDGER_PATH) else 1

    if args.check_feeds:
        return 0 if check_feeds(args.days) == 0 else 1

    # ---- clean-only: reshape the spreadsheet, touch nothing else ----
    if args.clean_only:
        if not os.path.exists(OUTPUT_FILE):
            log.error("No %s to clean.", OUTPUT_FILE)
            return 1
        raw = pd.read_excel(OUTPUT_FILE)
        log.info("Read %d rows x %d columns from %s",
                 len(raw), raw.shape[1], os.path.basename(OUTPUT_FILE))
        backup = OUTPUT_FILE.replace(".xlsx", "_backup.xlsx")
        if not os.path.exists(backup):
            raw.to_excel(backup, index=False)
            log.info("Backed up the original to %s", os.path.basename(backup))
        cleaned = finalise(merge_with_existing(pd.DataFrame(), OUTPUT_FILE),
                           full_columns=args.full_columns)
        cleaned.to_excel(OUTPUT_FILE, index=False)
        build_index(cleaned).to_excel(INDEX_FILE, index=False)
        log.info("Wrote %d rows x %d columns.", len(cleaned), cleaned.shape[1])
        log.info("Source_Type counts: %s", cleaned["Source_Type"].value_counts().to_dict())
        return 0

    unknown = [s for s in args.stocks if s not in COMPANY_ALIASES]
    if unknown:
        log.error("Unknown tickers: %s", unknown)
        return 2

    store = HeadlineStore(DB_PATH, RAW_CSV_PATH)
    holidays = load_holidays()
    log.info("NSE holiday overrides loaded: %d", len(holidays))

    # ---- repair-sources: fix publisher attribution in place, then exit ----
    if args.repair_sources:
        hist = store.read()
        if hist.empty:
            log.error("Headline store is empty - nothing to repair.")
            return 1
        recs = hist.to_dict("records")
        fixed = repair_publishers(recs)
        if fixed:
            store.upsert(recs)
        log.info("Re-resolved the publisher for %d of %d stored headlines.",
                 fixed, len(recs))
        doms = pd.DataFrame(recs)["source_domain"].fillna("")
        log.info("Distinct publisher domains now: %d (was 1)",
                 doms[doms != ""].nunique())
        log.info("Now run --rescore to put the whole history on the corrected "
                 "credibility weights, or --rebuild to just re-aggregate.")
        return 0

    lm = load_lm_dictionary(LM_DICT_PATH)
    vader = load_vader()
    fb = None
    if not args.no_finbert:
        try:
            log.info("Loading FinBERT (first run downloads ~440MB)...")
            fb = load_finbert()
        except Exception as exc:                                # noqa: BLE001
            log.error("FinBERT unavailable (%s). Continuing with VADER+LM only.", exc)

    # ---- collect ----
    if not (args.rebuild or args.rescore):
        log.info("Collecting news (window=%dd) for %d companies...",
                 args.days, len(args.stocks))
        rows = collect_headlines(args.stocks, args.days, holidays, args.delay)
        if not rows:
            log.warning("No relevant headlines found. Check network access to "
                        "news.google.com, or widen --days.")
        else:
            rows = score_rows(rows, lm, vader, fb)
            log.info("Stored/updated %d headlines (%s).", store.upsert(rows), store.mode)

    # ---- optional full re-score of stored history ----
    if args.rescore:
        hist = store.read()
        if not hist.empty:
            rows = hist.to_dict("records")
            for r in rows:
                r["summary"] = r.get("summary") or ""
            # Fix attribution BEFORE re-scoring, so the corrected credibility
            # weights actually feed into the new composite values.
            fixed = repair_publishers(rows)
            if fixed:
                log.info("Re-resolved the publisher for %d stored headlines.", fixed)
            rows = score_rows(rows, lm, vader, fb)
            log.info("Re-scored %d stored headlines.", store.upsert(rows))

    # ---- aggregate + persist ----
    headlines = store.read()
    if headlines.empty:
        log.error("Headline store is empty - nothing to aggregate.")
        return 1

    if store.mode == "sqlite":
        headlines.to_csv(RAW_CSV_PATH, index=False, encoding="utf-8")

    # aggregate -> merge with the existing sheet -> dedupe / backfill / lag / trim.
    # This ORDER MATTERS: finalise() must see the FULL timeline, otherwise
    # Composite_Lag1 is wrong wherever new rows meet old ones.
    daily = finalise(
        merge_with_existing(aggregate(headlines), OUTPUT_FILE),
        full_columns=args.full_columns,
    )
    if daily.empty:
        log.error("Nothing to write after aggregation.")
        return 1

    daily.to_excel(OUTPUT_FILE, index=False)
    build_index(daily).to_excel(INDEX_FILE, index=False)
    n_blocks = build_ledger(daily, headlines, LEDGER_PATH)

    counts = daily["Source_Type"].value_counts().to_dict()
    scraped = daily[daily["Source_Type"] == "scraped"]
    log.info("-" * 62)
    log.info("Headlines in store : %d  (%s)", len(headlines), store.mode)
    log.info("Daily rows         : %d x %d cols -> %s",
             len(daily), daily.shape[1], os.path.basename(OUTPUT_FILE))
    log.info("  scraped / legacy : %d / %d",
             counts.get("scraped", 0), counts.get("legacy", 0))
    log.info("Duplicate check    : %d duplicate (Date, Company) rows",
             int(daily.duplicated(["Date", "Company"]).sum()))
    if not scraped.empty:
        log.info("Avg headline len   : %.1f chars / %.1f words",
                 scraped["Avg_Headline_Length"].mean(),
                 scraped["Avg_Headline_Words"].mean())
        log.info("Feed mix           : google=%d moneycontrol=%d et=%d",
                 int(scraped["N_GoogleNews"].sum()),
                 int(scraped["N_Moneycontrol"].sum()),
                 int(scraped["N_EconomicTimes"].sum()))
        log.info("Financial outlets  : %d of %d headlines",
                 int(scraped["N_Financial_Headlines"].sum()),
                 int(scraped["N_Headlines"].sum()))
        log.info("Duplication        : %d dup of %d headlines (%.1f%%)",
                 int(scraped["N_Duplicates"].sum()), int(scraped["N_Headlines"].sum()),
                 100.0 * scraped["N_Duplicates"].sum() / max(1, scraped["N_Headlines"].sum()))
    log.info("Index rows         : %s", os.path.basename(INDEX_FILE))
    log.info("Ledger blocks      : %d -> %s", n_blocks, os.path.basename(LEDGER_PATH))
    verify_ledger(LEDGER_PATH)
    return 0


if __name__ == "__main__":
    sys.exit(main())
