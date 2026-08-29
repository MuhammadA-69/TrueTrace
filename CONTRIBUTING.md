# Contributing to TrueTrace

TrueTrace is being developed by a small hackathon team. Keep `main` stable and make each change on a short-lived feature branch.

## First-time setup

```bash
git clone https://github.com/OWNER/TrueTrace.git
cd TrueTrace
python -m venv .venv
```

Windows:

```powershell
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest -q
```

macOS or Linux:

```bash
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m pytest -q
```

## Daily workflow

Start from an up-to-date `main` branch:

```bash
git switch main
git pull --ff-only
git switch -c feature/short-description
```

Make one focused change, then run the tests:

```bash
python -m pytest -q
git status
git add path/to/changed-file
git commit -m "Add concise description"
git push -u origin feature/short-description
```

Open a pull request into `main`, explain what changed and how it was tested, and ask at least one teammate to review it. After merging, remove the feature branch.

## Rules for this repository

- Do not push directly to `main` after branch protection is enabled.
- Do not commit `.env`, `.venv`, the `data/` runtime directory, private keys, database files or real personal data.
- Use only synthetic, simulated or properly anonymized demonstration material.
- Never weaken a failing integrity test just to make the suite pass.
- Document limitations and failure cases honestly.
- Pull before starting work and use separate branches for unrelated changes.
- Resolve merge conflicts together when two people changed the same security-sensitive file.

## Suggested branch names

- `feature/report-redaction`
- `feature/verifier-output`
- `test/offline-sync`
- `docs/demo-script`
- `fix/checkpoint-validation`

## Pull request checklist

- [ ] The change has a single clear purpose.
- [ ] No secrets, runtime evidence or personal data were added.
- [ ] `python -m pytest -q` passes.
- [ ] New behaviour has a test or a written reason why one is not needed.
- [ ] Documentation was updated when the workflow changed.
- [ ] Security and privacy limitations remain accurate.

