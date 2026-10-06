"""
blockchain_modules
-------------------
The six new blockchain features requested for the project, split into
one simple file per feature so each can be read, graded, and explained
on its own:

    reputation_engine.py      -> Dynamic Reputation Engine
    smart_contract.py         -> Smart Contract Verification
    ipfs_storage.py           -> IPFS Decentralized Storage
    trust_intelligence.py     -> Self-Evolving Blockchain Trust Intelligence
    recovery_system.py        -> Tamper-Aware Prediction Recovery System
    manipulation_detector.py  -> Real-Time Blockchain Market Manipulation Detector

blockchain_integration.py wires all six together behind ONE function
(run_blockchain_layer) so the main project file only needs one import
and one function call.

All persistence uses plain CSV/JSON files under the blockchain_data/
folder (see config.py) so you can open every ledger directly in Excel.
"""
