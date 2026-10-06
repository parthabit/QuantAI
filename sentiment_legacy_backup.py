import os
import re
import pandas as pd
import numpy as np
import feedparser
from datetime import datetime
import nltk
from nltk.sentiment.vader import SentimentIntensityAnalyzer
from transformers import pipeline

# Ensure lexicon is downloaded
try:
    nltk.data.find('sentiment/vader_lexicon.zip')
except LookupError:
    nltk.download('vader_lexicon')

# PATH CONFIGURATION
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUTPUT_FILE = os.path.join(BASE_DIR, "sentiment","SentiScore.xlsx")
LM_DICT_PATH = os.path.join(BASE_DIR, "sentiment", "Loughran-McDonald_MasterDictionary_1993-2024.csv")
STOCKS = ["TCS", "INFY", "WIPRO", "HCLTECH", "TECHM", "LTIM", "PERSISTENT", "OFSS", "POLICYBZR", "QUICKHEAL", "SASKEN", "BSOFT"]
RSS_SOURCES = [
    "https://news.google.com/rss/search?q={ticker}+stock+india",
    "https://feeds.finance.yahoo.com/rss/2.0/headline?s={ticker}.NS&region=IN&lang=en-IN"
]

# INITIALIZE
vader = SentimentIntensityAnalyzer()
finbert = pipeline("sentiment-analysis", model="ProsusAI/finbert", framework="pt")

if os.path.exists(LM_DICT_PATH):
    lm_df = pd.read_csv(LM_DICT_PATH)
    LM_POS = set(lm_df[lm_df["Positive"] > 0]["Word"].str.lower())
    LM_NEG = set(lm_df[lm_df["Negative"] > 0]["Word"].str.lower())
else:
    print(f"⚠️ LM dictionary not found at {LM_DICT_PATH}")
    print("   LM_Score will be 0 for all headlines until you add the CSV (see README).")
    LM_POS = set()
    LM_NEG = set()
# -------------------------------------------------------------------------

def get_sentiment(text):
    text_clean = re.sub(r"[^a-z\s]", "", text.lower())
    words = text_clean.split()
    pos = sum(1 for w in words if w in LM_POS)
    neg = sum(1 for w in words if w in LM_NEG)
    lm_score = (pos - neg) / max(pos + neg, 1)
    vader_score = vader.polarity_scores(text)["compound"]
    res = finbert(text[:512])[0]
    fb_score = 1 if res["label"] == "positive" else -1 if res["label"] == "negative" else 0
    return vader_score, lm_score, fb_score

# SCRAPE
today = datetime.now().strftime("%Y-%m-%d")
new_records = []

for company in STOCKS:
    all_headlines = []
    for source in RSS_SOURCES:
        feed = feedparser.parse(source.format(ticker=company))
        all_headlines.extend([entry.title for entry in feed.entries])

    relevant_headlines = [h for h in set(all_headlines) if company.lower() in h.lower()]

    if relevant_headlines:
        v, l, f = zip(*[get_sentiment(h) for h in relevant_headlines])
        new_records.append({
            "Date": today, "Company": company,
            "VADER_Score": np.mean(v), "LM_Score": np.mean(l), "FinBERT_Score": np.mean(f)
        })

# SAVE/UPDATE EXCEL
if new_records:
    df_new = pd.DataFrame(new_records)

    if os.path.exists(OUTPUT_FILE):
        df_old = pd.read_excel(OUTPUT_FILE)

        # Combine existing + new (new data will be at the bottom)
        df_final = pd.concat([df_old, df_new], ignore_index=True)

        # This keeps the last entry for any Date+Company pair.
        # So if you run it twice on the same day, the second run overwrites the first.
        df_final = df_final.drop_duplicates(subset=["Date", "Company"], keep="last")

        # Sort by date so your Excel file stays in chronological order
        df_final["Date"] = pd.to_datetime(df_final["Date"])
        df_final = df_final.sort_values(by="Date")

        df_final.to_excel(OUTPUT_FILE, index=False)
    else:
        df_new.to_excel(OUTPUT_FILE, index=False)

    print(f"Successfully appended/updated scores for {len(new_records)} companies.")
else:
    print("No new headlines found.")
