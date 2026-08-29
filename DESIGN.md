# TrueTrace design

This document records decisions the team should be able to explain and defend. It is not a substitute for the competition write-up.

## Product statement

TrueTrace records digital evidence at collection and makes later file changes, custody-chain edits and tail truncation detectable by an independent verifier.

The name is deliberate: **Trace** refers to the traceable history of a file. The project evolved from the team's earlier TrueFace digital-trust research, but facial or impersonation detection is not part of the Track H core.

## Scope

The prototype must demonstrate:

- evidence sealed at collection;
- every custody action linked to an identified handler and signing key;
- an altered file failing verification;
- an understandable, privacy-safe panel report;
- collection while the external network is unavailable and later synchronization; and
- third-party verification without trusting the TrueTrace application.

It does not authenticate the truth of content before collection, identify a suspect, perform takedowns, or use real personal data.

## System boundary

```text
Collector node (localhost, works without internet)
  -> encrypted evidence store + SQLite outbox
  -> synchronization event and signed institutional checkpoint
  -> authorized evidence bundle export
  -> independent verifier + separately supplied trust store/receipt
```

The local server is part of the collector node. Losing external connectivity does not stop hashing, encryption or signing. Synchronization is a later custody event, not the moment evidence becomes protected.

## Integrity records

### Evidence manifest

Each manifest contains the case and evidence IDs, original filename, panel-safe label, media type, byte count, whole-file SHA-256, ordered chunk hashes, collector, signing-key ID, collection time and offline status. Canonical JSON is signed with Ed25519.

### Custody chain

Every event includes the previous event hash, actor, key ID, device ID, monotonically increasing device counter, action, note and time. The event hash covers the canonical payload, and the actor signs the payload plus its hash.

### Checkpoints and truncation

A hash chain alone cannot reveal that the final events were removed. After each event in this prototype, the institution issues a signed checkpoint containing the case ID, checkpoint number, event count and current chain-head hash. An independently held latest receipt lets a verifier reject an older or shortened bundle.

In production, checkpoints could be issued in batches and published to an institution-controlled, append-only receipt service. No blockchain is required.

## Key lifecycle

Actors may have multiple key records. Each record has a validity interval and may be active, retired or revoked. Events include the exact key ID used. Rotation closes the previous key's validity interval and creates a new active key. Historical signatures remain verifiable if their signed event time falls within the old key's interval; new events cannot use the retired or revoked key.

The prototype stores private keys in an excluded local directory. A production build must use operating-system or hardware-backed key storage and institutional authentication.

## Privacy separation

Raw evidence, private filenames, collection notes and encryption-key material are never returned by ordinary case APIs. Raw downloads and full bundle exports are restricted to evidence-handler roles. Panel reports use only safe evidence labels, hashes, handler identity, action type and time; they omit evidence contents, original filenames and free-text source notes.

Evidence bytes are encrypted at rest using independently authenticated AES-256-GCM chunks. A random data key is wrapped by the local storage master key. This permits streaming operation and bounds memory even for large inputs.

## Independent verifier trust model

The verifier accepts:

1. an exported evidence ZIP;
2. a root-key trust store obtained separately; and
3. optionally, the latest checkpoint receipt held separately from the bundle.

It verifies the signed key ledger, key validity intervals, evidence manifests, evidence bytes, chunk hashes, custody signatures, previous-hash links, device counters and checkpoint. It performs no network calls.

The trust store is the explicit trust anchor. A public key placed inside the same untrusted bundle would not be sufficient.

## Interface system

The UI uses a white-first, near-monochrome professional system:

- white canvas and near-black primary actions;
- Inter at weight 600 with negative tracking as the available display-font substitute;
- 8 px controls, 12 px content cards and 16 px modal containers;
- light-gray status cards rather than decorative illustration;
- a pill-group workspace navigation;
- product data—the evidence register and custody timeline—as the visual focus; and
- a dark footer as the closing surface.

Dark mode is an explicit user option. It changes tokens, not layout or information hierarchy, and is stored only as a device preference.

## Known limitations

- Demo actor selection illustrates authorization behaviour but is not secure authentication.
- Offline device time is signed but not independently trusted until synchronization; reports must show that window honestly.
- A stolen private key may produce apparently valid signatures until revocation is distributed. Checkpoints limit—but do not eliminate—that risk.
- SHA-256 collision risk is negligible for this prototype, but hashing cannot prove that collected content was truthful.
- The generated large-file benchmark measures processing and memory, not slow-disk or removable-media behaviour.

