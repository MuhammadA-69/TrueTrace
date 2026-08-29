<p align="center">
  <img src="static/truetrace-mark.svg" alt="TrueTrace connected TT logo" width="144">
</p>

<h1 align="center">TrueTrace</h1>

<p align="center"><strong>Every file. Every handoff. Verifiable.</strong></p>

<p align="center">
  <a href="https://github.com/MuhammadA-69/TrueTrace/actions/workflows/tests.yml"><img alt="Tests" src="https://github.com/MuhammadA-69/TrueTrace/actions/workflows/tests.yml/badge.svg"></a>
  <img alt="Python 3.11 or newer" src="https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white">
  <img alt="FastAPI 0.116.1" src="https://img.shields.io/badge/FastAPI-0.116.1-009688?logo=fastapi&logoColor=white">
  <img alt="ICSC Track H" src="https://img.shields.io/badge/ICSC-Track%20H-2563EB">
  <img alt="Local prototype" src="https://img.shields.io/badge/Status-Local%20prototype-334155">
  <a href="LICENSE"><img alt="MIT License" src="https://img.shields.io/badge/License-MIT-0F766E"></a>
</p>

<p align="center">
  <a href="SOLUTION_OVERVIEW.md"><strong>Solution overview</strong></a>
  ·
  <a href="#quick-start"><strong>Quick start</strong></a>
  ·
  <a href="#independent-verification"><strong>Independent verifier</strong></a>
  ·
  <a href="CONTRIBUTING.md"><strong>Contributing</strong></a>
</p>

TrueTrace is an offline-capable, tamper-evident evidence collection and chain-of-custody prototype for ICSC 2026 Universities Track H. It seals evidence at collection, records signed custody events, detects altered files and shortened histories, and produces a panel-safe report. A separate verifier checks exported bundles without access to the TrueTrace server or database.

All bundled samples are synthetic. Do not use real personal data in the hackathon demonstration.

For the challenge mapping and the comparison with the older TrueFace direction, read [SOLUTION_OVERVIEW.md](SOLUTION_OVERVIEW.md). Team members should follow [CONTRIBUTING.md](CONTRIBUTING.md).

## What works

- Chunked SHA-256 hashing without loading the entire file into memory
- Chunk-by-chunk AES-256-GCM encryption at rest
- Ed25519-signed evidence manifests and custody events
- Per-device monotonic event counters
- Institution-signed checkpoints that expose tail truncation
- Signing-key rotation and revocation while preserving valid historical signatures
- Local-first collection during an external network outage, followed by explicit synchronization
- Role-separated raw evidence download and panel-safe metadata/reporting
- Exported ZIP evidence bundle, trust store and independently held checkpoint receipt
- Standalone command-line verifier with process exit codes
- Light and dark interface themes; the preference stays on the local device

## Quick start

Requires Python 3.11 or newer.

```bash
python -m venv .venv

# Windows
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python run.py

# macOS/Linux
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python run.py
```

Open `http://127.0.0.1:8000`.

Runtime evidence, private keys and the SQLite database are written under `data/` and excluded from Git.

## Test a GitHub clone on another PC

GitHub stores the source code; it does not run this FastAPI application for you. A teammate can test it locally with:

```bash
git clone https://github.com/MuhammadA-69/TrueTrace.git
cd TrueTrace
python -m venv .venv

# Windows PowerShell
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python run.py

# macOS/Linux (use these instead of the Windows commands)
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python run.py
```

They then open `http://127.0.0.1:8000` in their browser. The first launch creates a fresh local SQLite database and synthetic Track H case; no shared database, private key or hosted service is needed. To test independent verification, export a bundle from the dashboard and run the command in the [Independent verification](#independent-verification) section on the same or a second computer.

## Demonstration path

1. Open the seeded synthetic impersonation case.
2. Select **Collect evidence**, use a safe panel label, and add a synthetic sample.
3. Verify the protected copy. It should pass.
4. Create an altered copy and choose it in the verification dialog. It should fail and identify the changed chunk.
5. Select **Simulate offline**, collect another sample, then return online and synchronize it. The collection event is sealed before synchronization, while the later event receives a new checkpoint.
6. Export the verifier bundle, trust store and latest receipt.
7. Run the standalone verifier from a different directory or machine.

## Independent verification

```bash
python verifier/verify_bundle.py case-bundle.zip \
  --trust-store trust-store.json \
  --receipt latest-checkpoint.json
```

The verifier never contacts TrueTrace. A clean bundle returns exit code `0`. A modified file, invalid signature, broken custody link, non-monotonic device counter or checkpoint mismatch returns exit code `1`.

The separately held receipt matters: without an independently obtained latest checkpoint, a verifier can prove internal consistency but cannot know that an attacker substituted an older, once-valid bundle.

## Tests and large-file benchmark

```bash
python -m pytest -q
python scripts/benchmark_large_file.py --size-gb 2 --max-memory-mb 150
```

The benchmark sends a generated 2 GiB stream through the full chunked encryption and hashing path and writes ciphertext to the operating system's null sink. This isolates processing memory and cryptographic throughput from disk capacity and disk speed. See [BENCHMARKS.md](BENCHMARKS.md).

## Security boundary

TrueTrace proves that bytes and custody records remain consistent with the signed record created at collection. It does **not** prove that the underlying scene, screenshot or message was truthful before collection. The included actor selector is a role-behaviour demonstration, not production authentication; a deployment must use institutional identity and protected hardware or operating-system key stores.

## Repository map

```text
.github/       Test workflow and pull-request template
truetrace/     API, storage encryption, signatures, custody and bundle export
templates/     Local investigator dashboard
static/        UI, offline shell and theme handling
verifier/      Standalone third-party verifier
scripts/       Reproducible benchmark tools
samples/       Synthetic demo material
tests/         Integrity, truncation, rotation, privacy and verifier tests
```
