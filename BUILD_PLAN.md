# Three-builder delivery plan

The working assumption is three active builders and one supervisor/reviewer.

## Builder 1 — integrity and storage

Own hashing, encryption, manifests, custody events, counters, key lifecycle and checkpoints. Pair-review verifier changes with Builder 2.

## Builder 2 — verifier and adversarial testing

Own bundle format, standalone verifier, clean/tampered fixtures, truncation tests, large-file benchmark and demo attack scripts.

## Builder 3 — workflow and communication

Own case UI, offline/sync flow, role behaviour, redacted report, documentation and demo capture. Pair-review privacy boundaries with Builder 1.

## Supervisor

Review threat model, test claims, four-page write-up and demo story. The supervisor is not on the critical implementation path.

## Shared gates

- No feature is complete without a test or repeatable demonstration.
- No result enters the write-up unless reproduced from the repository.
- No real personal data enters source control, screenshots or demo files.
- The declaration form is submitted before optional feature work.

