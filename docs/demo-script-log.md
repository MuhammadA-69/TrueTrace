\# TrueTrace Demo Script — Verified Walkthrough



\## Environment

\- Local instance, run.py, http://127.0.0.1:8000

\- Python venv, dependencies per requirements-dev.txt

\- 9/9 tests passed before this run (python -m pytest -q)



\## Steps performed



1\. Opened seeded synthetic impersonation case: Synthetic Case 1 ID TT-2026-6E6E3

2\. Collected evidence — panel label: "Safe Label -- Screenshots", sample: Screenshot 2026-07-10 112504.png

3\. Verified protected copy: PASS

4\. Created altered copy — \[cropped image, renamed to: Screenshot 2026-07-10 112504 - Copy.png], verified: FAIL, flagged as different file

5\. Simulated offline, collected: Screenshot 2026-08-10 141420.png, returned online, synchronized — event sealed pre-sync, new checkpoint issued post-sync

6\. Exported bundle: TT-2026-6E6E3-evidence-bundle.zip, trust-store.json, checkpoint-receipt.json

7\. Ran standalone verifier from \~/Downloads (separate directory):



PASS — evidence bytes, signatures, custody chain and checkpoint are consistent.

Checked 3 evidence item(s), 6 custody event(s), and 12 signature(s).

Exit code: 0



\## Result

All 7 steps behaved as documented in README.md. No discrepancies found.

