\# Adversarial Testing Findings



\## Test B — Tail truncation

\*\*Method:\*\* Stopped server. Directly deleted the most recent row (seq=6) from

custody\_events in data/truetrace.db via sqlite3. Restarted server, re-exported

bundle, ran standalone verifier from a separate directory.



\*\*Result:\*\* FAIL

"signed checkpoint does not match the custody-chain head; the chain may be truncated"

Exit code: 1



\*\*Verdict:\*\* HOLDS. Checkpoint mechanism correctly detected the truncation and

correctly identified the failure mode (not a generic error).

