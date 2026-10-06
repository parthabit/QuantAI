"""
Feature 3: IPFS DECENTRALIZED STORAGE
----------------------------------------
Stores every prediction report/log as a content-addressed file, the way
IPFS (InterPlanetary File System) does: the file's own SHA-256 hash
becomes its identifier (a "CID"), so if even one byte of the file
changes, its ID changes too - that is what makes it tamper-evident.

TWO MODES (auto-selected, no setup required):
  1. REAL IPFS  - if you have IPFS Desktop / an IPFS daemon running
     locally on http://127.0.0.1:5001 AND the optional `ipfshttpclient`
     package installed, this file will store data on your real local
     IPFS node and return a real CID.
  2. SIMULATED IPFS (default, always works) - if no daemon is found, we
     store the same JSON file locally under blockchain_data/ipfs_store/
     named by its content hash, and log it to ipfs_index.csv. This
     reproduces IPFS's core idea (content-addressing) with zero
     installation, so the project runs on any computer out of the box.

Either way, the rest of the project calls the same two functions:
    store_on_ipfs(record, filename_hint)
    retrieve_from_ipfs(cid)
"""

import os
import json
import hashlib
import pandas as pd
from datetime import datetime

from config import IPFS_STORE_DIR, BLOCKCHAIN_DIR

IPFS_INDEX = os.path.join(BLOCKCHAIN_DIR, "ipfs_index.csv")


def _simulated_cid(raw_bytes: bytes) -> str:
    """Builds an IPFS-style identifier: 'Qm' + sha256 hash (simulated, not a real CIDv0)."""
    return "Qm" + hashlib.sha256(raw_bytes).hexdigest()[:44]


def _try_real_ipfs(raw_bytes: bytes):
    """Attempt to use a real local IPFS daemon. Returns a real CID, or None if unavailable."""
    try:
        import ipfshttpclient  # optional dependency, only used if installed
        client = ipfshttpclient.connect(timeout=2)
        res = client.add_bytes(raw_bytes)
        return res  # real CID string from the local IPFS node
    except Exception:
        return None


def store_on_ipfs(record: dict, filename_hint: str = "report") -> dict:
    """
    Store `record` (any JSON-serialisable dict) as a content-addressed file.
    Returns a dict with the CID, mode used, and local path (for the
    simulated mode) so the caller can log/print it.
    """
    payload = json.dumps(record, indent=2, default=str).encode("utf-8")

    real_cid = _try_real_ipfs(payload)
    if real_cid:
        cid, mode = real_cid, "REAL_IPFS"
        local_path = ""
    else:
        cid, mode = _simulated_cid(payload), "SIMULATED"
        local_path = os.path.join(IPFS_STORE_DIR, f"{cid}.json")
        with open(local_path, "wb") as f:
            f.write(payload)

    index_row = {
        "CID": cid,
        "Mode": mode,
        "Timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "Filename_Hint": filename_hint,
        "Size_Bytes": len(payload),
        "Local_Path": local_path,
    }

    if os.path.exists(IPFS_INDEX):
        df = pd.read_csv(IPFS_INDEX)
        df.loc[len(df)] = index_row
    else:
        df = pd.DataFrame([index_row])
    df.to_csv(IPFS_INDEX, index=False)

    return index_row


def retrieve_from_ipfs(cid: str):
    """
    Retrieve and integrity-check a previously stored record by its CID.
    Returns the parsed dict, or None if the CID is unknown or the file's
    hash no longer matches its CID (i.e. it has been tampered with).
    """
    local_path = os.path.join(IPFS_STORE_DIR, f"{cid}.json")
    if not os.path.exists(local_path):
        return None

    with open(local_path, "rb") as f:
        raw_bytes = f.read()

    if _simulated_cid(raw_bytes) != cid:
        return None  # tampered - hash no longer matches the CID

    return json.loads(raw_bytes.decode("utf-8"))
