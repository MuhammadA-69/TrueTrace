from __future__ import annotations

from io import BytesIO

from truetrace.database import connect, transaction
from truetrace.services import (
    append_custody_event,
    collect_evidence,
    evidence_path,
    get_evidence,
    list_actor_keys,
    list_sync_queue,
    rotate_actor_key,
    synchronize_pending,
    verify_custody_chain,
    verify_evidence,
)


SYNTHETIC_BYTES = b"Synthetic message export: the fictional support account requested an OTP."


def collect(case_id: str):
    return collect_evidence(
        case_id,
        BytesIO(SYNTHETIC_BYTES),
        "private-victim-name.txt",
        "text/plain",
        "collector-ade",
        "Contains synthetic third-party details that must not appear in the panel report.",
        "Evidence item A — message export",
        "restricted",
    )


def test_encrypted_store_and_clean_verification(demo_case_id):
    evidence = collect(demo_case_id)
    encrypted = evidence_path(evidence).read_bytes()
    assert SYNTHETIC_BYTES not in encrypted
    result = verify_evidence(evidence["id"])
    assert result["unchanged"] is True
    assert result["manifest_valid"] is True
    assert result["custody"]["checkpoint_valid"] is True


def test_comparison_file_detects_one_byte_change(demo_case_id, tmp_path):
    evidence = collect(demo_case_id)
    changed = tmp_path / "changed.txt"
    changed.write_bytes(SYNTHETIC_BYTES[:-1] + b"X")
    result = verify_evidence(evidence["id"], changed)
    assert result["unchanged"] is False
    assert result["file"]["changed_chunks"] == [0]


def test_signed_checkpoint_detects_tail_truncation(demo_case_id):
    evidence = collect(demo_case_id)
    append_custody_event(evidence["id"], "transferred", "analyst-zainab", "Accepted into analysis queue.")
    assert verify_custody_chain(demo_case_id)["valid"] is True
    with transaction() as connection:
        connection.execute(
            "DELETE FROM custody_events WHERE seq = (SELECT MAX(seq) FROM custody_events WHERE case_id = ?)",
            (demo_case_id,),
        )
    result = verify_custody_chain(demo_case_id)
    assert result["valid"] is False
    assert any(error.get("reason") == "checkpoint_mismatch" for error in result["errors"])


def test_key_rotation_preserves_old_signatures_and_uses_new_key(demo_case_id):
    evidence = collect(demo_case_id)
    original_key_id = evidence["manifest_key_id"]
    rotation = rotate_actor_key("collector-ade", "Annual key rotation")
    assert rotation["retired_key_id"] == original_key_id
    assert verify_evidence(evidence["id"])["unchanged"] is True
    keys = list_actor_keys("collector-ade")
    assert {key["status"] for key in keys} == {"active", "retired"}


def test_public_views_do_not_expose_storage_keys(demo_case_id):
    evidence = collect(demo_case_id)
    from truetrace.services import safe_evidence_view

    public = safe_evidence_view(get_evidence(evidence["id"]))
    assert "wrapped_data_key" not in public
    assert "source_note" not in public
    assert "original_filename" not in public


def test_offline_collection_is_sealed_before_later_sync(demo_case_id):
    evidence = collect_evidence(
        demo_case_id,
        BytesIO(SYNTHETIC_BYTES),
        "offline-export.txt",
        "text/plain",
        "collector-ade",
        "Collected while the external network was unavailable.",
        "Evidence item B — offline capture",
        "restricted",
        captured_offline=True,
    )
    assert verify_evidence(evidence["id"])["unchanged"] is True
    assert len(list_sync_queue()) == 1
    result = synchronize_pending()
    assert result == {"synced": 1, "pending": 0}
    assert verify_custody_chain(demo_case_id)["valid"] is True
