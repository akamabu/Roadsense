#!/usr/bin/env python3
"""
Chuyển đầu ra phát hiện biển báo từ mô hình CV/ONNX + GPS/bearing thành gói tin gửi `tools/moderation-web`.
Bắt buộc xác nhận ảnh đối chứng đã làm mờ khuôn mặt & biển số (Luật 91/2025/QH15).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Iterable, List

from dataset_guard import LABEL_MAP_PATH, load_label_map


class PrivacyBlurRequiredError(ValueError):
    """Ném ra khi ảnh đối chứng chưa xác nhận đã làm mờ khuôn mặt/biển số xe."""


def detections_to_moderation_reports(
    detections: Iterable[Dict[str, Any]],
    *,
    lon: float,
    lat: float,
    bearing: int,
    evidence_url: str,
    faces_and_plates_blurred: bool,
    reporter_id: str = "cv_pipeline_anon",
    min_confidence: float = 0.70,
    label_map_path: Path = LABEL_MAP_PATH,
) -> List[Dict[str, Any]]:
    if not faces_and_plates_blurred:
        raise PrivacyBlurRequiredError(
            "Ảnh đối chứng phải được xác nhận đã làm mờ khuôn mặt & biển số (faces_and_plates_blurred=True) theo Luật 91/2025/QH15."
        )
    if not (102.0 <= lon <= 118.0 and 8.0 <= lat <= 24.0):
        raise ValueError("Tọa độ nằm ngoài phạm vi Việt Nam (lon 102..118, lat 8..24)")

    lmap = load_label_map(label_map_path)
    reports: List[Dict[str, Any]] = []
    for det in detections:
        conf = float(det.get("confidence", 0.0))
        if conf < min_confidence:
            continue
        label = str(det.get("label", ""))
        spec_entry = lmap.get(label)
        if spec_entry is None:
            continue

        item: Dict[str, Any] = {
            "kind": spec_entry["kind"],
            "qcvn_code": spec_entry["qcvn_code"],
            "lon": round(float(lon), 6),
            "lat": round(float(lat), 6),
            "bearing": int(bearing) % 360,
            "ends_at": spec_entry["ends_at"],
            "source": "user_report",
            "evidence_url": evidence_url,
            "reporter_id": reporter_id,
        }
        if spec_entry.get("value") is not None:
            item["value"] = float(spec_entry["value"])
        if spec_entry.get("unit") is not None:
            item["unit"] = spec_entry["unit"]
        reports.append(item)
    return reports
