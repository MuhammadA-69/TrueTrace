from __future__ import annotations

import hashlib
import json
import re
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import BinaryIO

from .config import settings
from .crypto import canonical_json, create_actor_key, sign_payload, verify_signature
from .database import connect, transaction
from .integrity import HashResult, compare_hashes, hash_file
from .storage import decrypted_chunks, encrypt_stream, hash_encrypted_store


DEMO_ACTORS = (
    ("collector-ade", "Adewale Musa", "Field collector"),
    ("analyst-zainab", "Zainab Bello", "Evidence analyst"),
    ("reviewer-ife", "Ife Okonkwo", "Case reviewer"),
    ("registry-root", "TrueTrace Trust Registry", "Institution trust anchor"),
)


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def safe_filename(filename: str) -> str:
    name = Path(filename or "evidence.bin").name
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("._")
    return cleaned[:160] or "evidence.bin"


def ensure_actor(connection, actor_id: str, name: str | None = None, role: str | None = None) -> None:
    existing = connection.execute("SELECT id FROM actors WHERE id = ?", (actor_id,)).fetchone()
    if not existing:
        connection.execute(
            "INSERT INTO actors (id, name, role, created_at) VALUES (?, ?, ?, ?)",
            (actor_id, name or actor_id, role or "Evidence handler", utc_now()),
        )
    active_key = connection.execute(
        "SELECT id FROM actor_keys WHERE actor_id = ? AND status = 'active'", (actor_id,)
    ).fetchone()
    if not active_key:
        key_id, _, public_key = create_actor_key(actor_id)
        connection.execute(
            """
            INSERT INTO actor_keys (id, actor_id, public_key, valid_from, status)
            VALUES (?, ?, ?, ?, 'active')
            """,
            (key_id, actor_id, public_key, utc_now()),
        )
    device_id = f"device-{actor_id}"
    connection.execute(
        """
        INSERT OR IGNORE INTO devices (id, name, owner_actor_id, last_counter, created_at)
        VALUES (?, ?, ?, 0, ?)
        """,
        (device_id, f"{name or actor_id}'s collection device", actor_id, utc_now()),
    )


def active_key(connection, actor_id: str) -> dict:
    row = connection.execute(
        """
        SELECT * FROM actor_keys
        WHERE actor_id = ? AND status = 'active' AND revoked_at IS NULL
        ORDER BY valid_from DESC LIMIT 1
        """,
        (actor_id,),
    ).fetchone()
    if not row:
        raise ValueError(f"No active signing key for {actor_id}")
    return dict(row)


def rotate_actor_key(actor_id: str, reason: str = "Scheduled rotation") -> dict:
    now = utc_now()
    with transaction() as connection:
        ensure_actor(connection, actor_id)
        current = active_key(connection, actor_id)
        connection.execute(
            "UPDATE actor_keys SET status = 'retired', valid_until = ? WHERE id = ?",
            (now, current["id"]),
        )
        key_id, _, public_key = create_actor_key(actor_id)
        connection.execute(
            """
            INSERT INTO actor_keys (id, actor_id, public_key, valid_from, status, revocation_reason)
            VALUES (?, ?, ?, ?, 'active', ?)
            """,
            (key_id, actor_id, public_key, now, reason),
        )
        return {"actor_id": actor_id, "retired_key_id": current["id"], "active_key_id": key_id}


def revoke_actor_key(actor_id: str, key_id: str, reason: str) -> dict:
    now = utc_now()
    with transaction() as connection:
        row = connection.execute(
            "SELECT * FROM actor_keys WHERE id = ? AND actor_id = ?", (key_id, actor_id)
        ).fetchone()
        if not row:
            raise ValueError("Key not found")
        connection.execute(
            """
            UPDATE actor_keys SET status = 'revoked', revoked_at = ?, valid_until = ?, revocation_reason = ?
            WHERE id = ?
            """,
            (now, now, reason, key_id),
        )
        return {"actor_id": actor_id, "key_id": key_id, "revoked_at": now, "reason": reason}


def seed_demo() -> str:
    with transaction() as connection:
        for actor_id, name, role in DEMO_ACTORS:
            ensure_actor(connection, actor_id, name, role)

        row = connection.execute("SELECT id FROM cases WHERE reference = ?", ("TT-2026-001",)).fetchone()
        if row:
            return row["id"]

        case_id = str(uuid.uuid4())
        connection.execute(
            """
            INSERT INTO cases (id, reference, title, summary, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                case_id,
                "TT-2026-001",
                "Fictional bank support impersonation",
                "Synthetic investigation of a lookalike support account requesting an OTP.",
                "collecting",
                utc_now(),
            ),
        )
        return case_id


def list_actors() -> list[dict]:
    with connect() as connection:
        return [
            dict(row)
            for row in connection.execute(
                "SELECT id, name, role FROM actors WHERE id != 'registry-root' ORDER BY name"
            )
        ]


def list_actor_keys(actor_id: str) -> list[dict]:
    with connect() as connection:
        return [
            dict(row)
            for row in connection.execute(
                """
                SELECT id, actor_id, public_key, valid_from, valid_until, revoked_at,
                       revocation_reason, status
                FROM actor_keys WHERE actor_id = ? ORDER BY valid_from DESC
                """,
                (actor_id,),
            )
        ]


def list_cases() -> list[dict]:
    with connect() as connection:
        rows = connection.execute(
            """
            SELECT c.*,
                   (SELECT COUNT(*) FROM evidence_items e WHERE e.case_id = c.id) AS evidence_count,
                   (SELECT COUNT(*) FROM custody_events ce WHERE ce.case_id = c.id) AS custody_count,
                   (SELECT COUNT(*) FROM evidence_items e WHERE e.case_id = c.id AND e.integrity_status = 'changed') AS changed_count
            FROM cases c
            ORDER BY c.created_at DESC
            """
        ).fetchall()
        return [dict(row) for row in rows]


def get_case(case_id: str) -> dict | None:
    with connect() as connection:
        case = connection.execute("SELECT * FROM cases WHERE id = ?", (case_id,)).fetchone()
        if not case:
            return None
        evidence = connection.execute(
            "SELECT * FROM evidence_items WHERE case_id = ? ORDER BY collected_at DESC", (case_id,)
        ).fetchall()
        events = connection.execute(
            """
            SELECT ce.*, a.name AS actor_name, a.role AS actor_role,
                   e.original_filename AS evidence_name
            FROM custody_events ce
            JOIN actors a ON a.id = ce.actor_id
            LEFT JOIN evidence_items e ON e.id = ce.evidence_id
            WHERE ce.case_id = ? ORDER BY ce.seq DESC
            """,
            (case_id,),
        ).fetchall()
        result = dict(case)
        result["evidence"] = [dict(row) for row in evidence]
        result["events"] = [dict(row) for row in events]
        return result


def create_case(title: str, summary: str, actor_id: str) -> dict:
    case_id = str(uuid.uuid4())
    reference = f"TT-{datetime.now(timezone.utc).year}-{uuid.uuid4().hex[:5].upper()}"
    with transaction() as connection:
        ensure_actor(connection, actor_id)
        connection.execute(
            "INSERT INTO cases (id, reference, title, summary, status, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (case_id, reference, title.strip(), summary.strip(), "collecting", utc_now()),
        )
    return get_case(case_id) or {}


def collect_evidence(
    case_id: str,
    stream: BinaryIO,
    filename: str,
    media_type: str,
    collector_id: str,
    source_note: str,
    public_label: str,
    sensitivity: str,
    captured_offline: bool = False,
) -> dict:
    evidence_id = str(uuid.uuid4())
    clean_name = safe_filename(filename)
    case_dir = settings.evidence_dir / case_id
    case_dir.mkdir(parents=True, exist_ok=True)
    stored_filename = f"{evidence_id}.tte"
    destination = case_dir / stored_filename
    with transaction() as connection:
        ensure_actor(connection, collector_id)
        collector_key = active_key(connection, collector_id)
    encrypted = encrypt_stream(stream, destination, evidence_id, settings.chunk_size)
    digest = encrypted.hashes
    collected_at = utc_now()

    manifest = {
        "schema": "truetrace-evidence-manifest/v1",
        "evidence_id": evidence_id,
        "case_id": case_id,
        "original_filename": clean_name,
        "public_label": public_label.strip(),
        "sensitivity": sensitivity,
        "media_type": media_type or "application/octet-stream",
        "size_bytes": digest.size_bytes,
        "sha256": digest.sha256,
        "chunk_size": digest.chunk_size,
        "chunk_hashes": digest.chunk_hashes,
        "collector_id": collector_id,
        "key_id": collector_key["id"],
        "collected_at": collected_at,
        "source_note": source_note.strip(),
        "captured_offline": captured_offline,
    }
    signature = sign_payload(collector_id, collector_key["id"], manifest)

    try:
        with transaction() as connection:
            if not connection.execute("SELECT id FROM cases WHERE id = ?", (case_id,)).fetchone():
                raise ValueError("Case not found")
            ensure_actor(connection, collector_id)
            connection.execute(
                """
                INSERT INTO evidence_items (
                    id, case_id, original_filename, public_label, sensitivity, stored_filename, media_type, size_bytes,
                    sha256, chunk_size, chunk_hashes_json, manifest_json, manifest_signature,
                    manifest_key_id, collector_id, wrapped_data_key, key_wrap_nonce, encryption_schema,
                    source_note, collected_at, integrity_status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    evidence_id,
                    case_id,
                    clean_name,
                    manifest["public_label"],
                    manifest["sensitivity"],
                    stored_filename,
                    manifest["media_type"],
                    digest.size_bytes,
                    digest.sha256,
                    digest.chunk_size,
                    json.dumps(digest.chunk_hashes),
                    json.dumps(manifest, sort_keys=True),
                    signature,
                    collector_key["id"],
                    collector_id,
                    encrypted.wrapped_data_key,
                    encrypted.key_wrap_nonce,
                    encrypted.schema,
                    manifest["source_note"],
                    collected_at,
                    "verified",
                ),
            )
            _append_custody_event(
                connection,
                case_id,
                evidence_id,
                "collected_offline" if captured_offline else "collected",
                collector_id,
                source_note or "Evidence collected and sealed.",
            )
            if captured_offline:
                connection.execute(
                    """
                    INSERT INTO sync_queue (id, evidence_id, case_id, device_id, queued_at, status)
                    VALUES (?, ?, ?, ?, ?, 'pending')
                    """,
                    (str(uuid.uuid4()), evidence_id, case_id, f"device-{collector_id}", utc_now()),
                )
    except Exception:
        destination.unlink(missing_ok=True)
        raise
    return get_evidence(evidence_id) or {}


def _append_custody_event(
    connection,
    case_id: str,
    evidence_id: str | None,
    action: str,
    actor_id: str,
    notes: str,
) -> dict:
    ensure_actor(connection, actor_id)
    signing_key = active_key(connection, actor_id)
    device_id = f"device-{actor_id}"
    device = connection.execute("SELECT last_counter FROM devices WHERE id = ?", (device_id,)).fetchone()
    device_counter = int(device["last_counter"]) + 1
    connection.execute("UPDATE devices SET last_counter = ? WHERE id = ?", (device_counter, device_id))
    previous = connection.execute(
        "SELECT event_hash FROM custody_events WHERE case_id = ? ORDER BY seq DESC LIMIT 1", (case_id,)
    ).fetchone()
    event_id = str(uuid.uuid4())
    core = {
        "schema": "truetrace-custody-event/v1",
        "event_id": event_id,
        "case_id": case_id,
        "evidence_id": evidence_id,
        "action": action,
        "actor_id": actor_id,
        "key_id": signing_key["id"],
        "device_id": device_id,
        "device_counter": device_counter,
        "notes": notes.strip(),
        "occurred_at": utc_now(),
        "previous_hash": previous["event_hash"] if previous else "GENESIS",
    }
    event_hash = hashlib.sha256(canonical_json(core)).hexdigest()
    signed_payload = {**core, "event_hash": event_hash}
    signature = sign_payload(actor_id, signing_key["id"], signed_payload)
    connection.execute(
        """
        INSERT INTO custody_events (
            id, case_id, evidence_id, action, actor_id, key_id, device_id, device_counter, notes, occurred_at,
            previous_hash, event_hash, payload_json, signature
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            event_id,
            case_id,
            evidence_id,
            action,
            actor_id,
            signing_key["id"],
            device_id,
            device_counter,
            core["notes"],
            core["occurred_at"],
            core["previous_hash"],
            event_hash,
            json.dumps(signed_payload, sort_keys=True),
            signature,
        ),
    )
    _create_checkpoint(connection, case_id)
    return signed_payload


def _create_checkpoint(connection, case_id: str) -> dict:
    ensure_actor(connection, "registry-root", "TrueTrace Trust Registry", "Institution trust anchor")
    root_key = active_key(connection, "registry-root")
    head = connection.execute(
        "SELECT seq, event_hash FROM custody_events WHERE case_id = ? ORDER BY seq DESC LIMIT 1",
        (case_id,),
    ).fetchone()
    event_count = connection.execute(
        "SELECT COUNT(*) AS count FROM custody_events WHERE case_id = ?", (case_id,)
    ).fetchone()["count"]
    previous = connection.execute(
        "SELECT checkpoint_number FROM case_checkpoints WHERE case_id = ? ORDER BY checkpoint_number DESC LIMIT 1",
        (case_id,),
    ).fetchone()
    checkpoint_number = (previous["checkpoint_number"] if previous else 0) + 1
    checkpoint_id = str(uuid.uuid4())
    payload = {
        "schema": "truetrace-checkpoint/v1",
        "checkpoint_id": checkpoint_id,
        "case_id": case_id,
        "checkpoint_number": checkpoint_number,
        "last_event_seq": head["seq"],
        "last_event_hash": head["event_hash"],
        "event_count": event_count,
        "signed_at": utc_now(),
        "key_id": root_key["id"],
    }
    signature = sign_payload("registry-root", root_key["id"], payload)
    connection.execute(
        """
        INSERT INTO case_checkpoints (
            id, case_id, checkpoint_number, last_event_seq, last_event_hash,
            event_count, signed_at, key_id, payload_json, signature
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            checkpoint_id,
            case_id,
            checkpoint_number,
            head["seq"],
            head["event_hash"],
            event_count,
            payload["signed_at"],
            root_key["id"],
            json.dumps(payload, sort_keys=True),
            signature,
        ),
    )
    return payload


def append_custody_event(evidence_id: str, action: str, actor_id: str, notes: str) -> dict:
    with transaction() as connection:
        evidence = connection.execute(
            "SELECT case_id FROM evidence_items WHERE id = ?", (evidence_id,)
        ).fetchone()
        if not evidence:
            raise ValueError("Evidence not found")
        return _append_custody_event(
            connection, evidence["case_id"], evidence_id, action, actor_id, notes
        )


def list_sync_queue() -> list[dict]:
    with connect() as connection:
        return [
            dict(row)
            for row in connection.execute(
                """
                SELECT q.id, q.evidence_id, q.case_id, q.queued_at, q.status, e.public_label
                FROM sync_queue q JOIN evidence_items e ON e.id = q.evidence_id
                WHERE q.status = 'pending' ORDER BY q.queued_at
                """
            )
        ]


def synchronize_pending(actor_id: str = "analyst-zainab") -> dict:
    synced = 0
    with transaction() as connection:
        rows = connection.execute(
            "SELECT * FROM sync_queue WHERE status = 'pending' ORDER BY queued_at"
        ).fetchall()
        for row in rows:
            _append_custody_event(
                connection,
                row["case_id"],
                row["evidence_id"],
                "synchronized",
                actor_id,
                "Offline collection synchronized; server receipt and checkpoint issued.",
            )
            connection.execute(
                "UPDATE sync_queue SET status = 'synced', synced_at = ? WHERE id = ?",
                (utc_now(), row["id"]),
            )
            synced += 1
    return {"synced": synced, "pending": len(list_sync_queue())}


def get_evidence(evidence_id: str) -> dict | None:
    with connect() as connection:
        row = connection.execute(
            """
            SELECT e.*, a.name AS collector_name, k.public_key AS collector_public_key,
                   k.status AS collector_key_status, k.valid_from AS collector_key_valid_from,
                   k.valid_until AS collector_key_valid_until, k.revoked_at AS collector_key_revoked_at
            FROM evidence_items e
            JOIN actors a ON a.id = e.collector_id
            JOIN actor_keys k ON k.id = e.manifest_key_id
            WHERE e.id = ?
            """,
            (evidence_id,),
        ).fetchone()
        return dict(row) if row else None


def safe_evidence_view(evidence: dict) -> dict:
    allowed = (
        "id",
        "case_id",
        "public_label",
        "sensitivity",
        "media_type",
        "size_bytes",
        "sha256",
        "chunk_size",
        "collector_id",
        "collector_name",
        "collected_at",
        "integrity_status",
    )
    return {key: evidence.get(key) for key in allowed}


def safe_case_view(case: dict, panel_view: bool = False) -> dict:
    result = {key: case[key] for key in ("id", "reference", "title", "summary", "status", "created_at")}
    result["evidence"] = [safe_evidence_view(item) for item in case["evidence"]]
    result["events"] = [
        {
            "id": event["id"],
            "evidence_id": event["evidence_id"],
            "action": event["action"],
            "actor_name": event["actor_name"],
            "actor_role": event["actor_role"],
            "occurred_at": event["occurred_at"],
            "notes": "Action recorded in the protected custody log." if panel_view else event["notes"],
        }
        for event in case["events"]
    ]
    return result


def evidence_path(evidence: dict) -> Path:
    return settings.evidence_dir / evidence["case_id"] / evidence["stored_filename"]


def verify_custody_chain(case_id: str) -> dict:
    errors: list[dict] = []
    previous_hash = "GENESIS"
    checked = 0
    device_counters: dict[str, int] = {}
    with connect() as connection:
        rows = connection.execute(
            """
            SELECT ce.*, k.public_key, k.valid_from, k.valid_until, k.revoked_at
            FROM custody_events ce
            JOIN actor_keys k ON k.id = ce.key_id
            WHERE ce.case_id = ? ORDER BY ce.seq
            """,
            (case_id,),
        ).fetchall()
        for row in rows:
            checked += 1
            payload = json.loads(row["payload_json"])
            core = dict(payload)
            claimed_hash = core.pop("event_hash", "")
            computed_hash = hashlib.sha256(canonical_json(core)).hexdigest()
            field_matches = all(
                str(row[column] or "") == str(payload.get(key) or "")
                for column, key in (
                    ("id", "event_id"),
                    ("case_id", "case_id"),
                    ("evidence_id", "evidence_id"),
                    ("action", "action"),
                    ("actor_id", "actor_id"),
                    ("key_id", "key_id"),
                    ("device_id", "device_id"),
                    ("device_counter", "device_counter"),
                    ("notes", "notes"),
                    ("occurred_at", "occurred_at"),
                    ("previous_hash", "previous_hash"),
                    ("event_hash", "event_hash"),
                )
            )
            last_device_counter = device_counters.get(row["device_id"], 0)
            counter_valid = row["device_counter"] > last_device_counter
            device_counters[row["device_id"]] = row["device_counter"]
            time_valid = row["occurred_at"] >= row["valid_from"] and (
                row["valid_until"] is None or row["occurred_at"] <= row["valid_until"]
            )
            valid = (
                row["previous_hash"] == previous_hash
                and row["event_hash"] == claimed_hash == computed_hash
                and field_matches
                and counter_valid
                and time_valid
                and verify_signature(row["public_key"], payload, row["signature"])
            )
            if not valid:
                errors.append({"event_id": row["id"], "sequence": row["seq"], "action": row["action"]})
            previous_hash = row["event_hash"]
        checkpoint = connection.execute(
            """
            SELECT cp.*, k.public_key FROM case_checkpoints cp
            JOIN actor_keys k ON k.id = cp.key_id
            WHERE cp.case_id = ? ORDER BY cp.checkpoint_number DESC LIMIT 1
            """,
            (case_id,),
        ).fetchone()
        checkpoint_valid = False
        if checkpoint:
            payload = json.loads(checkpoint["payload_json"])
            checkpoint_valid = (
                verify_signature(checkpoint["public_key"], payload, checkpoint["signature"])
                and payload["last_event_hash"] == previous_hash
                and payload["event_count"] == checked
                and payload["checkpoint_number"] == checkpoint["checkpoint_number"]
            )
            if not checkpoint_valid:
                errors.append({"checkpoint_id": checkpoint["id"], "reason": "checkpoint_mismatch"})
        elif checked:
            errors.append({"reason": "missing_checkpoint"})
    return {
        "valid": not errors,
        "events_checked": checked,
        "checkpoint_valid": checkpoint_valid,
        "checkpoint_number": checkpoint["checkpoint_number"] if checkpoint else None,
        "errors": errors,
    }


def verify_evidence(evidence_id: str, comparison_path: Path | None = None, actor_id: str = "analyst-zainab") -> dict:
    evidence = get_evidence(evidence_id)
    if not evidence:
        raise ValueError("Evidence not found")
    manifest = json.loads(evidence["manifest_json"])
    manifest_valid = verify_signature(
        evidence["collector_public_key"], manifest, evidence["manifest_signature"]
    )
    manifest_key_time_valid = manifest["collected_at"] >= evidence["collector_key_valid_from"] and (
        evidence["collector_key_valid_until"] is None
        or manifest["collected_at"] <= evidence["collector_key_valid_until"]
    )
    expected = HashResult(
        sha256=evidence["sha256"],
        size_bytes=evidence["size_bytes"],
        chunk_size=evidence["chunk_size"],
        chunk_hashes=json.loads(evidence["chunk_hashes_json"]),
    )
    path = comparison_path or evidence_path(evidence)
    actual = (
        hash_file(path, expected.chunk_size)
        if comparison_path
        else hash_encrypted_store(
            path,
            evidence["id"],
            evidence["wrapped_data_key"],
            evidence["key_wrap_nonce"],
            expected.chunk_size,
        )
    )
    file_check = compare_hashes(expected, actual)
    custody_check = verify_custody_chain(evidence["case_id"])
    unchanged = bool(
        manifest_valid and manifest_key_time_valid and file_check["unchanged"] and custody_check["valid"]
    )

    if comparison_path is None:
        with transaction() as connection:
            connection.execute(
                "UPDATE evidence_items SET integrity_status = ? WHERE id = ?",
                ("verified" if unchanged else "changed", evidence_id),
            )
            _append_custody_event(
                connection,
                evidence["case_id"],
                evidence_id,
                "verified" if unchanged else "verification_failed",
                actor_id,
                "Stored evidence passed all integrity checks."
                if unchanged
                else "Integrity verification detected a change or broken record.",
            )
    return {
        "unchanged": unchanged,
        "manifest_valid": manifest_valid,
        "manifest_key_time_valid": manifest_key_time_valid,
        "file": file_check,
        "custody": custody_check,
        "checked_filename": path.name,
    }


def reset_demo_data() -> str:
    if settings.database_path.exists():
        settings.database_path.unlink()
    if settings.evidence_dir.exists():
        shutil.rmtree(settings.evidence_dir)
    settings.ensure_directories()
    from .database import initialize_database

    initialize_database()
    return seed_demo()
