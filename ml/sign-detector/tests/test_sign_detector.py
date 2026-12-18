from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
import yaml

ML_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = ML_DIR.parents[1]
MODERATION_DIR = REPO_ROOT / "tools" / "moderation-web"
for p in (str(ML_DIR), str(MODERATION_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from dataset_guard import (  # noqa: E402
    LicenseComplianceError,
    audit_dataset_manifest,
    load_label_map,
    remap_yolo_annotations,
)
from inference_to_report import PrivacyBlurRequiredError, detections_to_moderation_reports  # noqa: E402
from moderation_server import ModerationStore  # noqa: E402


def test_label_map_matches_qcvn41_and_sign_schema():
    qcvn = yaml.safe_load((REPO_ROOT / "spec" / "qcvn41-codes.yaml").read_text(encoding="utf-8"))
    verified_codes = {item["code"] for item in qcvn["codes"]}
    sign_schema = json.loads((REPO_ROOT / "spec" / "sign-feature.schema.json").read_text(encoding="utf-8"))
    allowed_kinds = set(sign_schema["properties"]["properties"]["properties"]["kind"]["enum"])

    lmap = load_label_map()
    assert len(lmap) >= 20
    seen_ids = set()
    for label, entry in lmap.items():
        assert entry["class_id"] not in seen_ids, f"Duplicate class_id for {label}"
        seen_ids.add(entry["class_id"])
        assert entry["kind"] in allowed_kinds, f"Invalid kind {entry['kind']} for {label}"
        assert entry["qcvn_code"] in verified_codes, f"Unverified QCVN code {entry['qcvn_code']} for {label}"


def test_dataset_license_guard_blocks_nc_and_gpl_allows_permissive():
    ok = audit_dataset_manifest(
        [
            ("star092304/Traffic-sign-detection-VietNam", "CC-BY-4.0"),
            ("NghiMe/vietspeedyolo", "MIT"),
        ]
    )
    assert len(ok) == 2

    with pytest.raises(LicenseComplianceError):
        audit_dataset_manifest([("Zalo-AI-2025", "CC-BY-NC-4.0")])

    with pytest.raises(LicenseComplianceError):
        audit_dataset_manifest([("gpl-signs", "GPL-3.0")])

    remapped = remap_yolo_annotations(
        ["0 0.5 0.5 0.1 0.1", "99 0.2 0.2 0.1 0.1"],
        source_id_to_label={0: "R.420"},
    )
    assert remapped == ["10 0.5 0.5 0.1 0.1"]


def test_inference_to_report_enforces_privacy_blur_and_produces_valid_moderation_reports(tmp_path: Path):
    detections = [
        {"label": "P.127_60", "confidence": 0.91},
        {"label": "R.420", "confidence": 0.85},
        {"label": "P.125", "confidence": 0.42},  # dưới ngưỡng 0.70 -> bỏ qua
    ]

    with pytest.raises(PrivacyBlurRequiredError):
        detections_to_moderation_reports(
            detections,
            lon=106.701,
            lat=10.802,
            bearing=90,
            evidence_url="https://panoramax.example/img/1",
            faces_and_plates_blurred=False,
        )

    reports = detections_to_moderation_reports(
        detections,
        lon=106.701,
        lat=10.802,
        bearing=90,
        evidence_url="https://panoramax.example/img/1",
        faces_and_plates_blurred=True,
    )
    assert len(reports) == 2

    store = ModerationStore(db_path=tmp_path / "cv_mod.db")
    for rep in reports:
        code, created = store.create_report(rep)
        assert code == 201
        rc, _ = store.review_report(created["id"], {"reviewer_id": "mod_cv_1", "decision": "approve"})
        assert rc == 200
    geojson = store.export_approved_geojson()
    assert len(geojson["features"]) == 2
