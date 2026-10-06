"""
blockchain_integration.py
--------------------------
Single entry point that wires the six new blockchain features together.
FINAL YEAR PROJ.py only needs to import ONE function from this file:

    from blockchain_modules.blockchain_integration import run_blockchain_layer

...and call it once per stock, right after its existing blockchain
ledger logging step. Everything else (reputation, smart contract, IPFS,
trust intelligence, tamper recovery, manipulation detection) happens
inside this one function and prints a clean summary block.
"""

from blockchain_modules import reputation_engine
from blockchain_modules import smart_contract
from blockchain_modules import ipfs_storage
from blockchain_modules import trust_intelligence
from blockchain_modules import recovery_system
from blockchain_modules import manipulation_detector


def run_blockchain_layer(friendly_name, ticker, df_merged, trust_score,
                          actual_price, today_price, next_price, block_record):
    """
    Runs all six blockchain features for the current stock/run and prints
    a summary. Designed to never crash the main prediction pipeline: any
    single feature failing just prints a warning and the rest continue.
    """
    print("\n" + "=" * 50)
    print("   BLOCKCHAIN INTELLIGENCE LAYER")
    print("=" * 50)

    # 5. Tamper-Aware Prediction Recovery System (run FIRST - verify the
    #    ledger is trustworthy before adding anything new to it).
    try:
        recovery_status = recovery_system.run_recovery_check()
        print(f"[Recovery]     Ledger status : {recovery_status['status']}")
        if recovery_status["recovered"]:
            print(f"               Auto-restored blocks: {recovery_status['tampered_blocks']}")
    except Exception as e:
        print(f"[Recovery]     ⚠️ skipped ({e})")

    # 1. Dynamic Reputation Engine
    try:
        rep_record = reputation_engine.update_reputation(friendly_name, today_price, actual_price)
        reputation_score = rep_record["Reputation_Score"]
        print(f"[Reputation]   {friendly_name} node reputation : {reputation_score} "
              f"(validations so far: {rep_record['Total_Validations']})")
    except Exception as e:
        reputation_score = 0.5
        print(f"[Reputation]   ⚠️ failed, using default 0.5 ({e})")

    # 2. Smart Contract Verification
    try:
        contract_record = smart_contract.submit_and_verify(
            friendly_name, next_price, actual_price, reputation_score
        )
        print(f"[SmartContract] verifyPrediction() -> {contract_record['Status']} "
              f"(error {contract_record['Error_Pct']}%, gas {contract_record['Gas_Used']})")
    except Exception as e:
        contract_record = {}
        print(f"[SmartContract] ⚠️ failed ({e})")

    # 4. Self-Evolving Blockchain Trust Intelligence
    try:
        trust_record = trust_intelligence.update_trust_intelligence(
            friendly_name, actual_price, today_price, reputation_score
        )
        print(f"[TrustIntel]   Evolving trust score : {trust_record['Trust_Intelligence_Score']} "
              f"(weights -> consistency {trust_record['Weight_Consistency']}, "
              f"anomaly {trust_record['Weight_Anomaly']}, reputation {trust_record['Weight_Reputation']})")
    except Exception as e:
        trust_record = {}
        print(f"[TrustIntel]   ⚠️ failed ({e})")

    # 6. Real-Time Blockchain Market Manipulation Detector
    try:
        alerts = manipulation_detector.detect(friendly_name, df_merged, trust_score)
        if alerts:
            print(f"[Manipulation] ⚠️ {len(alerts)} alert(s) raised:")
            for a in alerts:
                print(f"               - [{a['severity']}] {a['type']}: {a['details']}")
        else:
            print("[Manipulation] No suspicious activity detected.")
    except Exception as e:
        alerts = []
        print(f"[Manipulation] ⚠️ failed ({e})")

    # 3. IPFS Decentralized Storage (store everything gathered above together)
    try:
        ipfs_payload = {
            "stock": friendly_name,
            "ticker": ticker,
            "block_record": block_record,
            "reputation": reputation_score,
            "smart_contract": contract_record,
            "trust_intelligence": trust_record,
            "manipulation_alerts": alerts,
        }
        ipfs_record = ipfs_storage.store_on_ipfs(ipfs_payload, filename_hint=friendly_name)
        print(f"[IPFS]         Stored ({ipfs_record['Mode']}) -> CID: {ipfs_record['CID'][:20]}...")
    except Exception as e:
        print(f"[IPFS]         ⚠️ failed ({e})")

    print("=" * 50)
