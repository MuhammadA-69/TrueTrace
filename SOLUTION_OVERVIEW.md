# TrueTrace solution overview

## Executive summary

TrueTrace is a local-first prototype for ICSC 2026 Universities Track H: **Proving Digital Evidence Has Not Been Changed**. It seals a file when it is collected, records every later handoff as a signed custody event, detects changes to the file or its recorded history, and produces material that a non-technical panel can understand.

The strongest part of the design is independent verification. An exported case bundle can be checked with the standalone command-line verifier on another computer, using public keys and a separately held checkpoint receipt. A judge or reviewer does not have to trust the TrueTrace server's own “pass” result.

TrueTrace is a working prototype, not a claim of production readiness. It uses synthetic evidence only and runs from ordinary local files that can be stored in GitHub.

## Why TrueTrace matters

Digital evidence can be genuine and still become difficult to use if nobody can prove that it remained unchanged. Files are commonly copied through flash drives, email, messaging applications and shared computers. Months or years later, investigators may be unable to answer basic questions: whether the file matches the collected copy, who handled it, what each person did, whether part of the custody history was removed, or whether the signing key was valid at the time.

TrueTrace makes those answers portable and independently verifiable. This matters because it can:

- reduce disputes about whether evidence was altered after collection;
- protect investigators and institutions against unsupported accusations of mishandling;
- give panels a readable custody record instead of scattered paper notes;
- allow an outside party to verify the result without trusting the investigator's server;
- protect evidence subjects by separating private contents from panel-safe integrity metadata; and
- keep collection working when field connectivity is unavailable.

The value is therefore not merely “hashing a file.” It is creating a defensible process from collection to independent review.

## Who would use it and how

Potential users include university disciplinary teams, financial-fraud investigators, cybersecurity incident responders, internal auditors, regulators, law-enforcement evidence teams and organisations handling CCTV, server logs, transaction records, phone extractions or message exports.

A typical use is:

1. An authorised officer collects a file in the field, even without an external network connection.
2. TrueTrace immediately hashes, encrypts and signs the file on the local node.
3. Every later verification, transfer or handling action becomes a signed custody event.
4. A supervisor reviews the evidence register and chain-of-custody timeline.
5. An altered copy fails verification and identifies the affected chunk or record.
6. A panel receives a redacted plain-language report rather than unnecessary private contents.
7. An independent reviewer checks the exported bundle using only public verification material and a separately held receipt.

For example, a university investigating fraudulent access to its payment system could protect a synthetic message export and server log, record every handoff, demonstrate a deliberate one-byte alteration, and give its disciplinary panel an understandable integrity report.

## Why the solution can stand out

Many basic integrity prototypes stop at uploading a file and comparing one hash. TrueTrace addresses the real conditions named in Track H:

- **Independent trust:** the separate verifier prevents “our server says our evidence is valid” from being the final argument.
- **Truncation defence:** signed checkpoints, event counts and separately held receipts expose a shortened history.
- **Long case lifecycles:** rotation and revocation allow staff and keys to change while valid historical signatures remain checkable.
- **Offline collection:** evidence is protected at collection rather than waiting for connectivity.
- **Large-file handling:** streaming hashing and encryption avoid loading an entire extraction into memory.
- **Privacy:** report readers can verify integrity without receiving unrelated personal details.
- **Courtroom clarity:** the report translates technical checks into a conclusion a non-technical panel can follow.
- **Honest boundaries:** the system proves consistency since collection, not truthfulness before collection or automatic legal admissibility.

The strongest demonstration is not the dashboard alone. It is collecting a synthetic file, passing verification, changing one byte, showing the failure, exporting the bundle and then verifying it on a second computer that has no access to the TrueTrace database or private keys. This converts a technical claim into visible proof.

No feature guarantees a competition result. The credible winning case is that TrueTrace is focused, demonstrable, independently checkable, conscious of privacy and honest about failure. Its central proposition is: **TrueTrace makes the integrity of digital evidence portable, independently verifiable and understandable.**

## Why the project changed from TrueFace

The older TrueFace work addressed a different problem: finding fake or impersonating social-media accounts by comparing handles, profile images, biographies, metadata and scam behaviour. That was a useful digital-trust concept, but it does not answer the current Track H challenge.

Track H is not asking whether media is true or whether an account is fake. It asks whether investigators can prove that digital evidence is unchanged after collection and show who handled it. The product was therefore renamed **TrueTrace** and rebuilt around evidence integrity and chain of custody.

The name communicates the new purpose:

- **True**: the protected record can be independently checked.
- **Trace**: every recorded handoff has a signed, linked history.

TrueTrace does not claim a photograph, message or video was truthful before collection. It proves consistency with the signed record created at collection.

## Current Track H requirements and our response

| Current challenge statement | TrueTrace response | Demonstration evidence |
| --- | --- | --- |
| Record evidence from the moment of collection | The local node hashes, encrypts and signs the file immediately | Collect a synthetic file and inspect its manifest and first custody event |
| Make any later change detectable | Chunked SHA-256 hashes protect the content; Ed25519 signatures protect records | Verify the protected file, then verify a one-byte-altered copy |
| Show every person who handled the item and what they did | Each custody event stores the actor, action, time, previous-event hash and signature | Open the chain-of-custody timeline and exported report |
| Produce a simple report for a judge or panel | The report uses panel-safe labels and plain-language results while excluding source notes and original filenames | Download the PDF integrity report |
| Handle collection without network access and synchronize later | Collection is sealed locally; a pending sync entry is sent later and receives a new signed checkpoint | Simulate offline, collect, return online and synchronize |
| Work with very large files | Hashing and encryption are streamed in chunks instead of loading the file into memory | Re-run the documented 2 GiB benchmark with a 150 MiB memory ceiling |
| Remain useful over long cases and staff changes | Signing keys can be rotated or revoked while earlier valid signatures remain verifiable | Run the key-rotation test and verify the older event |
| Protect personal data in evidence | Evidence is encrypted at rest; raw downloads are role-restricted; reports use redacted metadata | Compare the internal case record with the panel-safe report |

## How the system works

```text
Synthetic evidence file
        |
        v
Chunked SHA-256 hashing + AES-256-GCM encryption
        |
        v
Signed evidence manifest
        |
        v
Signed, hash-linked custody event + per-device counter
        |
        v
Institution-signed checkpoint receipt
        |
        +--------------------------+
        |                          |
        v                          v
Local dashboard              Exported case bundle
                                   |
                                   v
                         Standalone verifier + public trust store
```

### Integrity controls

- Chunk hashes locate changed portions of large evidence without loading the whole file into memory.
- Signed manifests bind the file hash, size, chunk information, collector and collection time.
- Hash-linked custody events expose reordering, editing and removal from the middle of the chain.
- Per-device monotonic counters expose repeated or out-of-order events from one collection device.
- Signed checkpoints record the expected event count and current chain head.
- A separately held latest receipt exposes tail truncation, where an attacker removes the last events and presents an older internally consistent bundle.
- The key ledger records activation, retirement and revocation so long-running cases can validate historical signatures correctly.

### Privacy controls

- Protected evidence is encrypted at rest with AES-256-GCM.
- Original filenames, source notes and wrapped encryption keys are excluded from panel-safe API responses.
- The PDF report uses public evidence labels and custody facts without exposing evidence contents.
- Raw evidence and bundle export are restricted to the investigator role in the prototype.
- The included role selector demonstrates intended behaviour; it is not production authentication.

## Independent verification

The standalone verifier is deliberately separate from the web application. It reads the exported ZIP, trust store and optional external checkpoint receipt, then checks:

1. the institution-signed key ledger;
2. key validity at the time of each signature;
3. evidence bytes, file hashes and chunk hashes;
4. manifest and custody-event signatures;
5. custody links and device counters;
6. the signed checkpoint and expected event count; and
7. the external receipt, when supplied.

A clean bundle exits with status `0`. A changed file, broken signature, invalid link, counter problem or checkpoint mismatch exits with status `1`.

## Results so far

- Automated tests: **9 passing**.
- Verified failures: one-byte evidence change and truncated custody history.
- Verified lifecycle behaviour: older signatures remain valid after key rotation.
- Large-file test: a generated 2 GiB stream completed the hashing and encryption path at 46.05 MiB/s with 25.29 MiB incremental peak memory, below the documented 150 MiB ceiling.
- All evaluation material is synthetic. These results demonstrate integrity behaviour, not performance on every computer or operational readiness.

## Current brief compared with the older hackathon notes

The recent organiser email and the attached eight-track challenge statement are the working source of truth. The older `PROJECT_HANDOFF.md` contains preliminary hackathon notes alongside the former impersonation project. Those older notes should be treated as historical and unverified unless the organisers confirm them again.

| Topic | Older handoff notes | Current organiser material | Project decision |
| --- | --- | --- | --- |
| Challenge direction | Social-media impersonation and fake-account detection | Track H: prove digital evidence has not changed | Rebuilt as TrueTrace |
| Track structure | Refers to five specialised tracks | Eight university challenges, Tracks A-H | Use the current eight-track brief |
| Build model | Says solutions must be created during a live event | Selection by 31 August 2026 and upload by 21 September 2026, described as three weeks of build time | Maintain Git history from the Track H build; ask about permissible reuse |
| Event location and format | Mentions a live event at NITDA HQ | Not specified in the recent email | Do not present the older format as a current requirement |
| Team eligibility | Mentions Nigerian citizenship, age 18+ and teams of 2-5 | Not repeated in the recent email | Treat as unconfirmed, not cancelled |
| Required submission | Older notes focus on event presentation | Working prototype demo, technical write-up of no more than four pages, and code link | Prepare all three current deliverables |
| Demo format | Implies a live presentation | Current email does not specify live versus recorded or a duration | Keep the prototype locally runnable and confirm format with organisers |
| Data | Former project discussed real-platform monitoring constraints | Current email requires synthetic, simulated or properly anonymized data | Use synthetic evidence only |

The absence of an older rule from the new email does not prove that the rule was cancelled. It means the team should not rely on it until it is confirmed in writing. `SUBMISSION_ASSUMPTIONS.md` tracks those open questions.

## Recommended demonstration story

1. Explain the real-world problem: evidence is often copied between devices with no reliable custody record.
2. Collect a synthetic message export in TrueTrace.
3. Show that the file is hashed, encrypted and signed immediately.
4. Verify the protected copy successfully.
5. Alter one byte in a copy and show that verification fails.
6. Show the signed chain-of-custody timeline.
7. Simulate offline collection, then synchronize and issue a checkpoint.
8. Download the panel-safe report.
9. Export the case bundle and verify it in a separate terminal with only public verification material.
10. End with the honest boundary: unchanged since collection does not mean truthful before collection.

## Work remaining before submission

- Confirm the demonstration format, duration, upload limits and pre-existing-code policy with the organisers.
- Replace the seeded development case with one clean, deliberate synthetic case for the final demonstration.
- Re-run the benchmark on the laptop that will be used for judging.
- Record both successful and failing verification results in the four-page technical write-up.
- Run a full rehearsal where a team member verifies the bundle on another computer.
- Review the PDF report with a non-technical person and simplify any unclear wording.

## Team structure

Plan for three active builders and one supervisor:

- Builder 1: cryptography, storage, custody and verifier.
- Builder 2: dashboard, report and demo workflow.
- Builder 3: testing, synthetic evidence, benchmark and documentation.
- Supervisor: scope control, review, organiser questions and presentation rehearsal.

Use feature branches and pull requests so that no builder overwrites another person's work.
