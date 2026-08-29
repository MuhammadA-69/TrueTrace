# Independent verifier

This folder can be copied away from the TrueTrace server. The verifier reads an
exported ZIP bundle and a separately supplied institutional trust store. It does
not call the dashboard, API, or database.

```bash
python verifier/verify_bundle.py case-bundle.zip --trust-store trust-store.json
```

For the strongest truncation check, keep the latest checkpoint receipt outside
the evidence bundle and supply it independently:

```bash
python verifier/verify_bundle.py case-bundle.zip \
  --trust-store trust-store.json \
  --receipt latest-checkpoint.json
```

Exit code `0` means every required check passed. Exit code `1` means the bundle
must not be accepted as unchanged.

