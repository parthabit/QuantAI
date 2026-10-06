# Securing your project against tampering & replay attacks

This covers your two test cases:

- **Prediction-Record Tampering** — modification of a stored prediction, checked via SHA-256.
- **Replay Attack** — reusing an old, already-submitted prediction.

## 1. Tampering — already defended, now proven

`blockchain_modules/recovery_system.py` already re-computes every block's
hash from `(index, timestamp, data, prev_hash)` and compares it to what's
stored. Any edit anywhere in the chain breaks that block's hash *and*
every block after it (because each block links to the previous block's
hash). If a mismatch is found, it auto-restores from
`blockchain_data/ledger_backup.csv`.

Run the demo:
```
cd Finalyear_project_code
python attacks/test_tampering_attack.py
```
It edits one field in `reports/blockchain_ledger.csv` on disk (simulating
an attacker), then re-runs your own integrity check and shows the
tampered block index and the auto-recovery. This required **no changes**
to your code — it was already working. Good evidence for your report.

## 2. Replay — was NOT defended, now fixed

I found that `blockchain_modules/smart_contract.py` had **no replay
protection**: `submit_and_verify()` would happily accept the exact same
`(stock, predicted, actual, reputation)` payload any number of times,
each time writing a new "APPROVED" block. That's a real vulnerability —
useful as a finding, not something to hide.

**The fix**, already applied to `smart_contract.py`:
- Every submission is hashed on its content alone: `SHA256(stock|predicted|actual|reputation)` — this is `Payload_Hash`, separate from the block hash.
- Before approving anything, the contract checks this payload hash against every payload hash already committed to the ledger.
- If it's seen before, the submission is written with `Status = REJECTED_REPLAY` instead of being approved again.
- A new `Payload_Hash` column was added to `smart_contract_ledger.csv` to support this (existing rows before the fix don't have one, which is expected — the guard only recognises repeats of payloads *submitted after the fix*, exactly like a real system that starts logging nonces at time of deployment).

Run the demo (against the now-patched code):
```
python attacks/test_replay_attack.py
```
Run it **twice in a row**:
- 1st run: the payload gets hashed and approved (this is a *new* payload hash as far as the patched ledger is concerned) — TxIndex N, Status APPROVED.
- 2nd run: same payload, now genuinely a repeat — TxIndex N+1, Status **REJECTED_REPLAY**.

That two-run sequence is exactly what to screenshot: it shows the guard has no effect on a legitimate new prediction, but blocks a true resubmission.

## 2b. Running both attacks in one go

Instead of running the two scripts separately, you can run everything with a single command:
```
python attacks/run_all_attacks.py
```
This runs the tampering demo, then the replay demo twice in a row (first run establishes the payload as "new," second run is the genuine replay and gets rejected) — printing clearly labeled sections for each, in the right order, so you get one continuous console log to screenshot for your report.

## 3. Demonstrating this in your report / viva

For each attack, include:
1. **Before state** — the console banner showing the ledger/contract status is clean/normal.
2. **The attack step** — what was changed or resent, and how (console output already prints this).
3. **Detection** — the exact status/severity your code reports (`TAMPERED`/`RECOVERED`, `REJECTED_REPLAY`).
4. **Audit trail** — open `blockchain_data/recovery_log.csv` (tampering) or the tail of `blockchain_data/smart_contract_ledger.csv` (replay) to show the permanent record of the event.

A simple table works well in the report:

| Attack | Vulnerable before? | Detected by | Result |
|---|---|---|---|
| Prediction-Record Tampering | No — already defended | SHA-256 hash-chain re-verification (`recovery_system.py`) | Detected, auto-restored from backup |
| Replay Attack | **Yes** — no defense existed | New payload-hash replay guard added to `smart_contract.py` | Detected, rejected as `REJECTED_REPLAY` |

Framing it this way (one attack your design already stopped, one you found and then fixed) is a stronger project story than claiming everything was airtight from the start — examiners generally respond well to "we tested it, found a gap, and closed it."

## 4. A couple of things worth mentioning as future work (optional, strengthens the report)

- **Timestamp/nonce-based replay windows**: the current guard blocks *exact* payload repeats forever. A more advanced version could allow the same prediction to legitimately reappear (e.g. two different stocks happening to have identical numbers) by including a submitting-node ID or session nonce in the hash.
- **Digital signatures**: right now anyone who can call `submit_and_verify()` can submit on behalf of any "reputation" score. Signing submissions with `generate_keys.py`'s existing key pair (already in your project) and verifying the signature before accepting would stop a party from forging another node's identity — a natural next feature to mention as "future work" in your report.
