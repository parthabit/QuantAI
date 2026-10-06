"""
config.py
---------
Central, portable path configuration for the whole project.

WHY THIS FILE EXISTS
Every script in this project used to guess its folder in a slightly
different way. That is what causes "works on my PC only" bugs. Every
NEW module added for the blockchain features imports its paths from
HERE, so the whole project can be copied to any computer (Windows,
Mac, Linux, a USB stick, a classmate's laptop) and it will still find
its own files, because everything is computed from the location of
this file - never from the "current folder" the terminal happens to
be in.

Nothing in your original files was removed. This is a brand-new file.
"""

import os

# BASE_DIR = the folder this config.py file lives in (the project root).
# os.path.abspath(__file__) always points at THIS file's real location,
# no matter which computer, which drive letter, or which folder the
# terminal was opened in. That is what makes every path below portable.
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# ---- Folders used by the ORIGINAL project (unchanged names/purpose) ----
DATA_DIR = os.path.join(BASE_DIR, "data")                 # stock price Excel files
SENTIMENT_DIR = os.path.join(BASE_DIR, "sentiment")       # SentiScore.xlsx + LM dictionary
REPORTS_DIR = os.path.join(BASE_DIR, "reports")           # prediction + performance reports
PLOTS_DIR = os.path.join(BASE_DIR, "plots")                # PNG charts

# ---- Folders used by the NEW blockchain feature modules ----
BLOCKCHAIN_DIR = os.path.join(BASE_DIR, "blockchain_data")          # all new ledgers/logs
IPFS_STORE_DIR = os.path.join(BLOCKCHAIN_DIR, "ipfs_store")         # simulated IPFS content store
COMPARISON_DIR = os.path.join(BASE_DIR, "comparison_reports")       # ARIMA/LSTM/BiLSTM comparison output

# Security key / message files used by generate_keys.py, auto_encrypt.py, auto_decrypt.py
PRIVATE_KEY_PATH = os.path.join(BASE_DIR, "friend_private.pem")
PUBLIC_KEY_PATH = os.path.join(BASE_DIR, "friend_public.pem")
MESSAGE_PATH = os.path.join(BASE_DIR, "message.txt")
SECURE_PACKAGE_PATH = os.path.join(BASE_DIR, "secure_package.dat")

# Make sure every folder exists the moment config.py is imported,
# so no script ever crashes with "folder not found".
for _folder in (DATA_DIR, SENTIMENT_DIR, REPORTS_DIR, PLOTS_DIR,
                BLOCKCHAIN_DIR, IPFS_STORE_DIR, COMPARISON_DIR):
    os.makedirs(_folder, exist_ok=True)
