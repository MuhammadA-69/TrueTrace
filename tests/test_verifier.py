from __future__ import annotations

import json
import zipfile
from io import BytesIO

from truetrace.bundles import export_case_bundle, latest_receipt, trust_store
from truetrace.services import collect_evidence
from verifier.verify_bundle import verify_bundle


def build_bundle(case_id, tmp_path):
    collect_evidence(
        case_id,
        BytesIO(b"Synthetic profile capture"),
        "profile.json",
        "application/json",
        "collector-ade",
        "Synthetic test fixture",
        "Evidence item A — profile record",
        "restricted",
    )
    bundle = export_case_bundle(case_id)
    trust_path = tmp_path / "trust-store.json"
    receipt_path = tmp_path / "receipt.json"
    trust_path.write_text(json.dumps(trust_store()), encoding="utf-8")
    receipt_path.write_text(json.dumps(latest_receipt(case_id)), encoding="utf-8")
    return bundle, trust_path, receipt_path


def test_standalone_verifier_accepts_clean_bundle(demo_case_id, tmp_path):
    bundle, trust_path, receipt_path = build_bundle(demo_case_id, tmp_path)
    result = verify_bundle(bundle, trust_path, receipt_path)
    assert result["valid"] is True
    assert result["checks"]["evidence"] == 1


def test_standalone_verifier_rejects_changed_evidence(demo_case_id, tmp_path):
    bundle, trust_path, receipt_path = build_bundle(demo_case_id, tmp_path)
    tampered = tmp_path / "tampered.zip"
    with zipfile.ZipFile(bundle) as source, zipfile.ZipFile(tampered, "w") as destination:
        for info in source.infolist():
            content = source.read(info.filename)
            if info.filename.startswith("evidence/"):
                content = content[:-1] + bytes([content[-1] ^ 1])
            destination.writestr(info.filename, content)
    result = verify_bundle(tampered, trust_path, receipt_path)
    assert result["valid"] is False
    assert any("evidence bytes" in error for error in result["errors"])


def test_standalone_verifier_rejects_truncated_event_list(demo_case_id, tmp_path):
    bundle, trust_path, receipt_path = build_bundle(demo_case_id, tmp_path)
    tampered = tmp_path / "truncated.zip"
    with zipfile.ZipFile(bundle) as source, zipfile.ZipFile(tampered, "w") as destination:
        for info in source.infolist():
            content = source.read(info.filename)
            if info.filename == "custody/events.json":
                events = json.loads(content)
                content = json.dumps(events[:-1]).encode("utf-8")
            destination.writestr(info.filename, content)
    result = verify_bundle(tampered, trust_path, receipt_path)
    assert result["valid"] is False
    assert any("truncated" in error for error in result["errors"])
