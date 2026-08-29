#!/usr/bin/env python3
"""Independent TrueTrace evidence-bundle verifier.

This tool reads only a ZIP bundle, a separately supplied trust store, and an
optional separately held checkpoint receipt. It never contacts the TrueTrace
application or its database.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import sys
import zipfile
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey


def canonical_json(value: dict) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")


def verify_signature(public_key_b64: str, payload: dict, signature_b64: str) -> bool:
    try:
        key = Ed25519PublicKey.from_public_bytes(base64.b64decode(public_key_b64))
        key.verify(base64.b64decode(signature_b64), canonical_json(payload))
        return True
    except (InvalidSignature, ValueError):
        return False


def key_valid_at(key: dict, occurred_at: str) -> bool:
    return occurred_at >= key["valid_from"] and (
        key.get("valid_until") is None or occurred_at <= key["valid_until"]
    )


def json_from_zip(archive: zipfile.ZipFile, path: str):
    return json.loads(archive.read(path))


def verify_bundle(bundle_path: Path, trust_store_path: Path, external_receipt_path: Path | None = None) -> dict:
    errors: list[str] = []
    checks = {"evidence": 0, "custody_events": 0, "signatures": 0, "checkpoints": 0}
    trust_store = json.loads(trust_store_path.read_text(encoding="utf-8"))
    trusted_roots = {key["id"]: key for key in trust_store.get("root_keys", [])}
    if not trusted_roots:
        return {"valid": False, "errors": ["The supplied trust store contains no root keys."], "checks": checks}

    with zipfile.ZipFile(bundle_path) as archive:
        names = set(archive.namelist())
        if "bundle.json" not in names:
            return {"valid": False, "errors": ["bundle.json is missing."], "checks": checks}
        index = json_from_zip(archive, "bundle.json")
        ledger_envelope = json_from_zip(archive, index["key_ledger_path"])
        ledger = ledger_envelope["payload"]
        ledger_root_id = ledger.get("signed_by_key_id")
        root = trusted_roots.get(ledger_root_id)
        if not root or not verify_signature(root["public_key"], ledger, ledger_envelope["signature"]):
            errors.append("The key ledger is not signed by a supplied trusted root key.")
        else:
            checks["signatures"] += 1
        keys = {key["id"]: key for key in ledger.get("keys", [])}

        for item in index.get("evidence", []):
            try:
                envelope = json_from_zip(archive, item["manifest_path"])
                manifest = envelope["manifest"]
                signing_key = keys.get(manifest["key_id"])
                if not signing_key:
                    errors.append(f"{item['public_label']}: manifest key is missing from the ledger.")
                    continue
                if not key_valid_at(signing_key, manifest["collected_at"]):
                    errors.append(f"{item['public_label']}: signing key was not valid at collection time.")
                if not verify_signature(signing_key["public_key"], manifest, envelope["signature"]):
                    errors.append(f"{item['public_label']}: manifest signature is invalid.")
                else:
                    checks["signatures"] += 1

                whole = hashlib.sha256()
                chunk_hashes: list[str] = []
                size = 0
                with archive.open(item["evidence_path"]) as evidence_stream:
                    while block := evidence_stream.read(manifest["chunk_size"]):
                        size += len(block)
                        whole.update(block)
                        chunk_hashes.append(hashlib.sha256(block).hexdigest())
                if whole.hexdigest() != manifest["sha256"] or size != manifest["size_bytes"]:
                    errors.append(f"{item['public_label']}: evidence bytes do not match the signed manifest.")
                if chunk_hashes != manifest["chunk_hashes"]:
                    errors.append(f"{item['public_label']}: one or more chunk hashes do not match.")
                checks["evidence"] += 1
            except (KeyError, json.JSONDecodeError, zipfile.BadZipFile) as error:
                errors.append(f"{item.get('public_label', 'Evidence item')}: unreadable record ({error}).")

        events = json_from_zip(archive, index["custody_path"])
        previous_hash = "GENESIS"
        device_counters: dict[str, int] = {}
        for position, envelope in enumerate(events, start=1):
            payload = envelope["payload"]
            claimed_hash = payload.get("event_hash", "")
            core = dict(payload)
            core.pop("event_hash", None)
            computed_hash = hashlib.sha256(canonical_json(core)).hexdigest()
            signing_key = keys.get(payload.get("key_id"))
            counter = int(payload.get("device_counter", 0))
            last_counter = device_counters.get(payload.get("device_id", ""), 0)
            valid = (
                signing_key is not None
                and key_valid_at(signing_key, payload["occurred_at"])
                and payload.get("previous_hash") == previous_hash
                and claimed_hash == computed_hash
                and counter > last_counter
                and verify_signature(signing_key["public_key"], payload, envelope["signature"])
            )
            if not valid:
                errors.append(f"Custody event {position} failed its chain, counter, key-lifecycle or signature check.")
            else:
                checks["signatures"] += 1
            previous_hash = claimed_hash
            device_counters[payload.get("device_id", "")] = counter
            checks["custody_events"] += 1

        receipt = json_from_zip(archive, index["checkpoint_path"])
        checkpoint = receipt["checkpoint"]
        checkpoint_root = trusted_roots.get(receipt.get("key_id"))
        checkpoint_valid = (
            checkpoint_root is not None
            and verify_signature(checkpoint_root["public_key"], checkpoint, receipt["signature"])
            and checkpoint.get("event_count") == len(events)
            and checkpoint.get("last_event_hash") == previous_hash
            and checkpoint.get("case_id") == index["case"]["id"]
        )
        if not checkpoint_valid:
            errors.append("The signed checkpoint does not match the custody-chain head; the chain may be truncated.")
        else:
            checks["checkpoints"] += 1
            checks["signatures"] += 1

        if external_receipt_path:
            external = json.loads(external_receipt_path.read_text(encoding="utf-8"))
            external_checkpoint = external["checkpoint"]
            external_root = trusted_roots.get(external.get("key_id"))
            external_valid = external_root is not None and verify_signature(
                external_root["public_key"], external_checkpoint, external["signature"]
            )
            if not external_valid:
                errors.append("The separately supplied checkpoint receipt has an invalid signature.")
            elif (
                external_checkpoint["case_id"] != checkpoint["case_id"]
                or external_checkpoint["checkpoint_number"] != checkpoint["checkpoint_number"]
                or external_checkpoint["last_event_hash"] != checkpoint["last_event_hash"]
                or external_checkpoint["event_count"] != checkpoint["event_count"]
            ):
                errors.append("The bundle is older than or different from the separately held checkpoint receipt.")
            else:
                checks["checkpoints"] += 1
                checks["signatures"] += 1

    return {"valid": not errors, "errors": errors, "checks": checks}


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify a TrueTrace evidence bundle without contacting TrueTrace.")
    parser.add_argument("bundle", type=Path, help="Exported .zip evidence bundle")
    parser.add_argument("--trust-store", required=True, type=Path, help="Separately supplied trusted root-key JSON")
    parser.add_argument("--receipt", type=Path, help="Optional separately held latest checkpoint receipt")
    parser.add_argument("--json", action="store_true", help="Print machine-readable JSON")
    arguments = parser.parse_args()
    result = verify_bundle(arguments.bundle, arguments.trust_store, arguments.receipt)
    if arguments.json:
        print(json.dumps(result, indent=2))
    elif result["valid"]:
        print("PASS — evidence bytes, signatures, custody chain and checkpoint are consistent.")
        print(
            f"Checked {result['checks']['evidence']} evidence item(s), "
            f"{result['checks']['custody_events']} custody event(s), and "
            f"{result['checks']['signatures']} signature(s)."
        )
    else:
        print("FAIL — the bundle cannot be accepted as unchanged.")
        for error in result["errors"]:
            print(f"- {error}")
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    sys.exit(main())

