\# Adversarial Testing Findings



\## Test C — Key rotation boundary



\*\*Method:\*\* Rotated collector-ade's signing key via

POST /api/actors/collector-ade/keys/rotate. Retired key: key-9861a9af...

New active key: key-a3be7971... Collected a second evidence item post-rotation,

so the case contained one item signed under the old key and one under the new

key. Exported the full bundle and ran the standalone verifier.



\*\*Result:\*\* PASS

"evidence bytes, signatures, custody chain and checkpoint are consistent"

Checked 2 evidence item(s), 3 custody event(s), and 8 signature(s).

Exit code: 0



\*\*Verdict:\*\* HOLDS. Pre-rotation and post-rotation evidence both verified

correctly against their respective keys in the same bundle. Key rotation

does not break historical signature validity.

