"""
Feature 2: SMART CONTRACT VERIFICATION
---------------------------------------
Simulates an Ethereum smart contract that automatically VALIDATES and
APPROVES (or REJECTS) every prediction before it is allowed to be stored
permanently, plus writes the decision to an immutable, hash-chained
ledger (the same tamper-evident design used by real blockchains).

WHY A SIMULATION AND NOT A REAL DEPLOYED CONTRACT BY DEFAULT
Deploying to a real Ethereum network needs a wallet, test-ETH, an RPC
endpoint (Infura/Alchemy) or a local node (Ganache) - none of which are
guaranteed to exist on a random classroom PC. So the DEFAULT engine
below is a pure-Python state machine that behaves exactly like a
contract's `verifyPrediction()` function: fixed rules, deterministic
output, and a public append-only ledger. It always works, on any device,
with zero setup.


`PredictionContract.sol` in this same folder is a real Solidity version
of the same logic. You can paste it into Remix (https://remix.ethereum.org,
runs entirely in the browser, nothing to install) and deploy it to the
free "Remix VM" to demonstrate an actual on-chain deployment and take
screenshots for your report. Both versions implement the same rule, so
you can honestly say "this is the contract logic, simulated locally for
the live demo and also deployed on Remix for verification."
"""

import os
import hashlib
import pandas as pd
from datetime import datetime

from config import BLOCKCHAIN_DIR

CONTRACT_LEDGER = os.path.join(BLOCKCHAIN_DIR, "smart_contract_ledger.csv")

# --- Contract "constructor" parameters (mirrors PredictionContract.sol) ---
MAX_ERROR_PCT = 5.0          # a prediction must be within 5% of actual to auto-approve
MIN_REPUTATION = 0.5         # the submitting node must have at least this reputation
GAS_PER_CALL = 21000         # simulated gas cost, purely illustrative


def _last_hash() -> str:
    if not os.path.exists(CONTRACT_LEDGER):
        return "GENESIS"
    df = pd.read_csv(CONTRACT_LEDGER)
    if df.empty:
        return "GENESIS"
    return df.iloc[-1]["Block_Hash"]


def _payload_hash(stock: str, predicted_price: float, actual_price: float,
                   reputation_score: float) -> str:
    """
    Content hash of the SUBMISSION ITSELF (stock/predicted/actual/reputation
    only - no timestamp, no status, no tx index). Two calls with identical
    inputs always produce the same payload hash, which is exactly what lets
    us recognise "this exact prediction was already submitted before."
    """
    payload = f"{stock}|{predicted_price}|{actual_price}|{reputation_score}"
    return hashlib.sha256(payload.encode()).hexdigest()


def _seen_payload_hashes() -> set:
    """Replay guard: every payload hash already committed to the ledger."""
    if not os.path.exists(CONTRACT_LEDGER):
        return set()
    df = pd.read_csv(CONTRACT_LEDGER)
    if df.empty or "Payload_Hash" not in df.columns:
        return set()
    return set(df["Payload_Hash"].dropna().tolist())


def submit_and_verify(stock: str, predicted_price: float, actual_price: float,
                       reputation_score: float) -> dict:
    """
    Simulates calling the smart contract's verifyPrediction(stock, predicted,
    actual, reputation) function. Returns the contract's decision AND writes
    an immutable record to smart_contract_ledger.csv.

    REPLAY PROTECTION: before doing anything else, the contract computes a
    hash of the submission itself (stock+predicted+actual+reputation) and
    checks it against every payload hash already committed to the ledger.
    If it has been seen before, the submission is rejected as a replay and
    is never re-approved, no matter how many times it is resent.
    """
    payload_hash = _payload_hash(stock, predicted_price, actual_price, reputation_score)

    if payload_hash in _seen_payload_hashes():
        error_pct = 0.0 if not actual_price else abs(actual_price - predicted_price) / actual_price * 100
        status = "REJECTED_REPLAY"
    else:
        error_pct = 0.0 if not actual_price else abs(actual_price - predicted_price) / actual_price * 100
        approved = (error_pct <= MAX_ERROR_PCT) and (reputation_score >= MIN_REPUTATION)
        status = "APPROVED" if approved else "REJECTED_NEEDS_REVIEW"

    prev_hash = _last_hash()
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    tx_index = 0
    if os.path.exists(CONTRACT_LEDGER):
        tx_index = len(pd.read_csv(CONTRACT_LEDGER))

    data_hash = hashlib.sha256(f"{payload_hash}|{status}".encode()).hexdigest()
    block_hash = hashlib.sha256(f"{tx_index}{timestamp}{data_hash}{prev_hash}".encode()).hexdigest()

    record = {
        "TxIndex": tx_index,
        "Timestamp": timestamp,
        "Stock": stock,
        "Predicted": round(predicted_price, 2),
        "Actual": round(actual_price, 2),
        "Error_Pct": round(error_pct, 2),
        "Reputation_At_Submit": reputation_score,
        "Contract_Function": "verifyPrediction()",
        "Status": status,
        "Gas_Used": GAS_PER_CALL,
        "Payload_Hash": payload_hash,
        "Prev_Hash": prev_hash,
        "Block_Hash": block_hash,
    }

    if os.path.exists(CONTRACT_LEDGER):
        df = pd.read_csv(CONTRACT_LEDGER)
        # Use concat (not df.loc[len(df)] = record) so that a NEW column
        # like Payload_Hash - which won't exist yet on an older ledger
        # file - is added correctly instead of being silently dropped.
        df = pd.concat([df, pd.DataFrame([record])], ignore_index=True)
    else:
        df = pd.DataFrame([record])
    df.to_csv(CONTRACT_LEDGER, index=False)

    return record
