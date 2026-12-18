#!/usr/bin/env python3
"""Kiểm soát giấy phép dataset huấn luyện CV và ánh xạ nhãn YOLO sang hệ lớp RoadSense."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, Iterable, List, Tuple

import yaml

ALLOWED_LICENSES = {
    "MIT",
    "APACHE-2.0",
    "BSD-2-CLAUSE",
    "BSD-3-CLAUSE",
    "CC-BY-4.0",
    "CC0-1.0",
    "ODBL-1.0",
}

FORBIDDEN_LICENSE_SUBSTRINGS = (
    "NC",
    "NONCOMMERCIAL",
    "GPL",
    "AGPL",
    "PROPRIETARY",
    "UNKNOWN",
)

ML_DIR = Path(__file__).resolve().parent
LABEL_MAP_PATH = ML_DIR / "qcvn41_label_map.yaml"


class LicenseComplianceError(ValueError):
    """Ném ra khi nguồn dữ liệu huấn luyện có giấy phép không tương thích với RoadSense MIT."""


def verify_dataset_license(dataset_name: str, license_id: str) -> str:
    norm = (license_id or "").strip().upper()
    if not norm:
        raise LicenseComplianceError(f"Dataset '{dataset_name}' thiếu thông tin giấy phép -> TỪ CHỐI.")
    for bad in FORBIDDEN_LICENSE_SUBSTRINGS:
        if bad in norm:
            raise LicenseComplianceError(
                f"Dataset '{dataset_name}' có giấy phép '{license_id}' bị cấm (vi phạm quy tắc MIT / phi thương mại / copyleft mạnh)."
            )
    if norm not in ALLOWED_LICENSES:
        raise LicenseComplianceError(
            f"Dataset '{dataset_name}' có giấy phép '{license_id}' không nằm trong danh sách cho phép {sorted(ALLOWED_LICENSES)}."
        )
    return norm


def load_label_map(path: Path = LABEL_MAP_PATH) -> Dict[str, Dict]:
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    return {item["label"]: item for item in doc.get("classes", [])}


def remap_yolo_annotations(
    lines: Iterable[str],
    source_id_to_label: Dict[int, str],
    target_label_map: Dict[str, Dict] | None = None,
) -> List[str]:
    """Chuyển các dòng nhãn YOLO `<src_id> <cx> <cy> <w> <h>` sang `<roadsense_class_id> <cx> <cy> <w> <h>`."""
    tmap = target_label_map or load_label_map()
    remapped: List[str] = []
    for raw in lines:
        parts = raw.strip().split()
        if len(parts) != 5:
            continue
        src_id = int(parts[0])
        label = source_id_to_label.get(src_id)
        if label is None or label not in tmap:
            continue
        dst_id = int(tmap[label]["class_id"])
        remapped.append(f"{dst_id} {parts[1]} {parts[2]} {parts[3]} {parts[4]}")
    return remapped


def audit_dataset_manifest(datasets: Iterable[Tuple[str, str]]) -> List[Tuple[str, str]]:
    verified: List[Tuple[str, str]] = []
    for name, lic in datasets:
        verified.append((name, verify_dataset_license(name, lic)))
    return verified
