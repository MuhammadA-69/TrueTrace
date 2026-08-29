from __future__ import annotations

import json
import tempfile
import zipfile
from pathlib import Path

from .crypto import sign_payload
from .database import connect
from .reporting import build_case_report
from .services import active_key, evidence_path, get_case, safe_filename, utc_now
from .storage import decrypted_chunks


def trust_store() -> dict:
    with connect() as connection:
        rows = connection.execute(
            """
            SELECT id, public_key, valid_from, valid_until, revoked_at, status
            FROM actor_keys WHERE actor_id = 'registry-root' ORDER BY valid_from
            """
        ).fetchall()
    return {
        "schema": "truetrace-trust-store/v1",
        "institution": "TrueTrace demonstration trust registry",
        "root_keys": [dict(row) for row in rows],
    }


def latest_receipt(case_id: str) -> dict:
    with connect() as connection:
        row = connection.execute(
            """
            SELECT payload_json, signature, key_id FROM case_checkpoints
            WHERE case_id = ? ORDER BY checkpoint_number DESC LIMIT 1
            """,
            (case_id,),
        ).fetchone()
    if not row:
        raise ValueError("Case has no signed checkpoint yet")
    return {
        "schema": "truetrace-receipt-envelope/v1",
        "checkpoint": json.loads(row["payload_json"]),
        "signature": row["signature"],
        "key_id": row["key_id"],
    }


def _key_ledger(connection, case_id: str) -> dict:
    root_key = active_key(connection, "registry-root")
    key_rows = connection.execute(
        """
        SELECT DISTINCT k.id, k.actor_id, a.name AS actor_name, a.role, k.public_key,
               k.valid_from, k.valid_until, k.revoked_at, k.revocation_reason, k.status
        FROM actor_keys k
        JOIN actors a ON a.id = k.actor_id
        WHERE k.id IN (
            SELECT manifest_key_id FROM evidence_items WHERE case_id = ?
            UNION SELECT key_id FROM custody_events WHERE case_id = ?
            UNION SELECT key_id FROM case_checkpoints WHERE case_id = ?
        )
        ORDER BY k.actor_id, k.valid_from
        """,
        (case_id, case_id, case_id),
    ).fetchall()
    payload = {
        "schema": "truetrace-key-ledger/v1",
        "case_id": case_id,
        "exported_at": utc_now(),
        "keys": [dict(row) for row in key_rows],
        "signed_by_key_id": root_key["id"],
    }
    return {
        "payload": payload,
        "signature": sign_payload("registry-root", root_key["id"], payload),
    }


def export_case_bundle(case_id: str) -> Path:
    case = get_case(case_id)
    if not case:
        raise ValueError("Case not found")
    if not case["evidence"]:
        raise ValueError("Collect at least one evidence item before exporting a bundle")

    temporary = tempfile.NamedTemporaryFile(prefix="truetrace-", suffix=".zip", delete=False)
    temporary.close()
    output_path = Path(temporary.name)
    with connect() as connection, zipfile.ZipFile(output_path, "w", compression=zipfile.ZIP_STORED) as archive:
        key_ledger = _key_ledger(connection, case_id)
        receipt = latest_receipt(case_id)
        event_rows = connection.execute(
            "SELECT payload_json, signature FROM custody_events WHERE case_id = ? ORDER BY seq",
            (case_id,),
        ).fetchall()
        evidence_index = []
        for index, evidence in enumerate(reversed(case["evidence"]), start=1):
            item_path = f"evidence/{index:03d}-{safe_filename(evidence['public_label'])}.bin"
            manifest_path = f"manifests/{evidence['id']}.json"
            with archive.open(item_path, "w", force_zip64=True) as destination:
                for chunk in decrypted_chunks(
                    evidence_path(evidence),
                    evidence["id"],
                    evidence["wrapped_data_key"],
                    evidence["key_wrap_nonce"],
                ):
                    destination.write(chunk)
            archive.writestr(
                manifest_path,
                json.dumps(
                    {
                        "manifest": json.loads(evidence["manifest_json"]),
                        "signature": evidence["manifest_signature"],
                    },
                    indent=2,
                    sort_keys=True,
                ),
            )
            evidence_index.append(
                {
                    "evidence_id": evidence["id"],
                    "public_label": evidence["public_label"],
                    "evidence_path": item_path,
                    "manifest_path": manifest_path,
                }
            )

        events = [
            {"payload": json.loads(row["payload_json"]), "signature": row["signature"]}
            for row in event_rows
        ]
        archive.writestr("custody/events.json", json.dumps(events, indent=2, sort_keys=True))
        archive.writestr("trust/key-ledger.json", json.dumps(key_ledger, indent=2, sort_keys=True))
        archive.writestr("trust/checkpoint-receipt.json", json.dumps(receipt, indent=2, sort_keys=True))
        archive.writestr("reports/integrity-report.pdf", build_case_report(case_id))
        archive.writestr(
            "bundle.json",
            json.dumps(
                {
                    "schema": "truetrace-evidence-bundle/v1",
                    "case": {
                        "id": case["id"],
                        "reference": case["reference"],
                        "title": case["title"],
                    },
                    "evidence": evidence_index,
                    "custody_path": "custody/events.json",
                    "key_ledger_path": "trust/key-ledger.json",
                    "checkpoint_path": "trust/checkpoint-receipt.json",
                    "privacy_note": "The panel report excludes original filenames, source notes and evidence contents.",
                },
                indent=2,
                sort_keys=True,
            ),
        )
    return output_path
