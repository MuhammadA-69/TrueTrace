\# Adversarial Testing Findings



\## Test A/D — Actor impersonation (no forgery needed)



\*\*Method:\*\* Collected evidence as collector-ade via API. Submitted a custody

event to /api/evidence/{id}/custody with actor\_id="reviewer-ife" — no

credentials, session, or token involved, just the actor\_id field in the

request body.



\*\*Result:\*\* 201 Created. Server auto-generated a key for reviewer-ife and

signed a fully valid custody event attributed to her, for an action she

never performed.



Exported the resulting bundle and ran the standalone verifier:

PASS — evidence bytes, signatures, custody chain and checkpoint are consistent.

Checked 1 evidence item(s), 2 custody event(s), and 6 signature(s).

Exit code: 0



\*\*Verdict:\*\* BREAKS. There is no authentication layer above the signing

service. Any client can act as any actor by naming their actor\_id in a

request. The cryptographic chain (Ed25519 signatures, monotonic counters,

checkpoints) is internally consistent but does not establish that the

claimed actor actually performed the action. The verifier confirms

consistency, not identity — it cannot detect this class of attack by design.



\*\*Related concern:\*\* actor private keys are stored unencrypted on disk

(NoEncryption() in truetrace/crypto.py, create\_actor\_key), with no

OS keystore or access control. Combined with the missing auth layer, this

means anyone with API access — not even filesystem access — can generate

signed events as any actor, on demand.

