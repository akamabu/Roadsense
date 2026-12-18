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


def _write_checkerboard_ppm(path: Path, width: int = 48, height: int = 48) -> bytes:
    buf = bytearray(width * height * 3)
    for y in range(height):
        for x in range(width):
            val = 250 if ((x // 2 + y // 2) % 2 == 0) else 10
            off = (y * width + x) * 3
            buf[off] = val
            buf[off + 1] = val
            buf[off + 2] = val
    raw = f"P6\n{width} {height}\n255\n".encode("ascii") + bytes(buf)
    path.write_bytes(raw)
    return bytes(buf)


def _patch_variance(rgb: bytes, width: int, x1: int, y1: int, x2: int, y2: int) -> float:
    vals = []
    for y in range(y1, y2):
        for x in range(x1, x2):
            vals.append(rgb[(y * width + x) * 3])
    mean = sum(vals) / len(vals)
    return sum((v - mean) ** 2 for v in vals) / len(vals)


def test_dashcam_srt_interpolation_blur_dedup_and_moderation_e2e(tmp_path: Path):
    from dashcam_to_osm import (
        JsonReplayDetector,
        SpatialDeduplicator,
        blur_sensitive_regions,
        interpolate_gps,
        parse_dashcam_srt,
        process_dashcam_clip,
    )

    srt_text = """1
00:00:00,000 --> 00:00:02,000
GPS(21.000000, 105.785000) 54 km/h

2
00:00:02,000 --> 00:00:04,000
N21.000180 E105.785000 54 km/h
"""
    samples = parse_dashcam_srt(srt_text)
    assert len(samples) == 2
    assert abs(samples[0].bearing_deg - 0.0) < 2.0

    mid = interpolate_gps(samples, 2.0)
    assert 21.00008 < mid.lat < 21.00010
    assert abs(mid.lon - 105.785000) < 1e-6

    # Kiểm tra làm mờ thực sự giảm phương sai trong vùng biển số, giữ nguyên góc ngoài
    in_ppm = tmp_path / "frame_blur.ppm"
    out_ppm = tmp_path / "blurred_frame.ppm"
    orig_rgb = _write_checkerboard_ppm(in_ppm, 48, 48)
    assert blur_sensitive_regions(in_ppm, out_ppm, [(12, 12, 36, 36)], radius=6)
    blurred_raw = out_ppm.read_bytes()
    header_end = blurred_raw.index(b"\n255\n") + 5
    blurred_rgb = blurred_raw[header_end:]
    assert _patch_variance(blurred_rgb, 48, 16, 16, 32, 32) < _patch_variance(orig_rgb, 48, 16, 16, 32, 32) * 0.25
    assert blurred_rgb[0:24] == orig_rgb[0:24]

    # Khi Pillow có mặt (trên máy dev), kiểm thử luôn trên ảnh PNG thật
    try:
        from PIL import Image

        in_png = tmp_path / "frame.png"
        out_png = tmp_path / "frame_blurred.png"
        img = Image.frombytes("RGB", (48, 48), orig_rgb)
        img.save(in_png)
        assert blur_sensitive_regions(in_png, out_png, [(12, 12, 36, 36)], radius=6)
        with Image.open(out_png) as b_img:
            b_bytes = b_img.convert("RGB").tobytes()
        assert _patch_variance(b_bytes, 48, 16, 16, 32, 32) < _patch_variance(orig_rgb, 48, 16, 16, 32, 32) * 0.25
    except ImportError:
        pass

    # Kiểm thử khử trùng lặp không gian 30 m
    dedup = SpatialDeduplicator(radius_m=30.0, bearing_tol_deg=45.0)
    dedup.add({"kind": "speed_limit", "value": 60.0, "lon": 105.785, "lat": 21.0000, "bearing": 0}, 0.78)
    dedup.add({"kind": "speed_limit", "value": 60.0, "lon": 105.785, "lat": 21.0001, "bearing": 2}, 0.94)
    dedup.add({"kind": "speed_limit", "value": 60.0, "lon": 105.785, "lat": 21.0010, "bearing": 0}, 0.85)
    dedup_list = dedup.reports()
    assert len(dedup_list) == 2
    assert abs(dedup_list[0]["lat"] - 21.0001) < 1e-6

    # Chạy pipeline hoàn chỉnh qua JsonReplayDetector -> ModerationStore -> GeoJSON hợp lệ schema
    srt_file = tmp_path / "clip.srt"
    srt_file.write_text(
        """1
00:00:00,000 --> 00:00:01,000
GPS(21.000000, 105.785000) 50 km/h

2
00:00:01,000 --> 00:00:02,000
GPS(21.000120, 105.785000) 50 km/h

3
00:00:04,000 --> 00:00:05,000
GPS(21.000700, 105.785000) 52 km/h
""",
        encoding="utf-8",
    )
    for name in ("f1.ppm", "f2.ppm", "f3.ppm"):
        _write_checkerboard_ppm(tmp_path / name, 32, 32)

    detector = JsonReplayDetector(
        {
            "f1": {"detections": [{"label": "P.127_60", "confidence": 0.81}], "privacy_boxes": [[8, 8, 24, 24]]},
            "f2": {"detections": [{"label": "P.127_60", "confidence": 0.95}], "privacy_boxes": [[8, 8, 24, 24]]},
            "f3": {"detections": [{"label": "R.420", "confidence": 0.91}], "privacy_boxes": [[6, 6, 20, 20]]},
        }
    )
    store = ModerationStore(db_path=tmp_path / "dashcam_mod.db")
    summary = process_dashcam_clip(
        srt_path=srt_file,
        frames=[
            {"frame_id": "f1", "time_s": 0.5, "image_path": tmp_path / "f1.ppm"},
            {"frame_id": "f2", "time_s": 1.5, "image_path": tmp_path / "f2.ppm"},
            {"frame_id": "f3", "time_s": 4.5, "image_path": tmp_path / "f3.ppm"},
        ],
        detector=detector,
        blurred_dir=tmp_path / "blurred",
        moderation_store=store,
        output_jsonl=tmp_path / "out.jsonl",
    )
    assert summary["processed_frames"] == 3
    assert summary["raw_detections"] == 3
    assert summary["deduplicated_reports"] == 2
    assert len(summary["created_ids"]) == 2
    assert len(summary["blurred_files"]) == 3

    for rid in summary["created_ids"]:
        rc, _ = store.review_report(rid, {"reviewer_id": "mod_cv_2", "decision": "approve"})
        assert rc == 200
    geojson = store.export_approved_geojson()
    assert len(geojson["features"]) == 2
    by_kind = {f["properties"]["kind"]: f for f in geojson["features"]}
    assert by_kind["speed_limit"]["properties"]["qcvn_code"] == "P.127"
    assert abs(by_kind["speed_limit"]["geometry"]["coordinates"][1] - 21.00012) < 1e-5
    assert by_kind["urban_start"]["properties"]["qcvn_code"] == "R.420"

