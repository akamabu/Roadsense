#!/usr/bin/env python3
"""Kiểm tra JSON Schema, giới hạn kích thước watch payload (<256 B / <1024 B) và đối chiếu YAML."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List

import jsonschema
import yaml
from jsonschema import Draft202012Validator, FormatChecker

SPEC_DIR = Path(__file__).resolve().parent
SIGN_SCHEMA_PATH = SPEC_DIR / "sign-feature.schema.json"
WATCH_SCHEMA_PATH = SPEC_DIR / "watch-payload.schema.json"
QCVN_YAML_PATH = SPEC_DIR / "qcvn41-codes.yaml"
TT38_YAML_PATH = SPEC_DIR / "speed-rules-tt38-2024.yaml"
PROVINCES_YAML_PATH = SPEC_DIR / "provinces-vn-34.yaml"
MAP_STYLE_PATH = SPEC_DIR / "map-style-vn.json"

WATCH_TARGET_BYTES = 256
WATCH_HARD_LIMIT_BYTES = 1024


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def minified_utf8_size(data: Any) -> int:
    return len(json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))


def validate_file(path: Path, validator: Draft202012Validator, is_watch: bool) -> List[str]:
    errors: List[str] = []
    try:
        data = load_json(path)
    except Exception as exc:
        return [f"{path.name}: JSON parse error: {exc}"]

    for err in sorted(validator.iter_errors(data), key=lambda e: list(e.path)):
        loc = ".".join(str(p) for p in err.path) or "<root>"
        errors.append(f"{path.name} [{loc}]: {err.message}")

    if is_watch:
        size = minified_utf8_size(data)
        if size >= WATCH_HARD_LIMIT_BYTES:
            errors.append(
                f"{path.name}: payload {size} byte vượt giới hạn cứng Wear Engine ({WATCH_HARD_LIMIT_BYTES} byte)"
            )
        elif size >= WATCH_TARGET_BYTES:
            errors.append(
                f"{path.name}: payload {size} byte vượt ngưỡng mục tiêu ({WATCH_TARGET_BYTES} byte)"
            )
    return errors


def main() -> int:
    sign_schema = load_json(SIGN_SCHEMA_PATH)
    watch_schema = load_json(WATCH_SCHEMA_PATH)
    Draft202012Validator.check_schema(sign_schema)
    Draft202012Validator.check_schema(watch_schema)

    sign_validator = Draft202012Validator(sign_schema, format_checker=FormatChecker())
    watch_validator = Draft202012Validator(watch_schema, format_checker=FormatChecker())

    all_errors: List[str] = []

    # 1. Validate mọi ví dụ hợp lệ
    valid_files: List[Path] = sorted((SPEC_DIR / "examples").glob("*.json"))
    valid_dir = SPEC_DIR / "examples" / "valid"
    if valid_dir.exists():
        valid_files.extend(sorted(valid_dir.glob("*.json")))

    seen_sign_kinds = set()
    max_watch_bytes = 0
    for path in valid_files:
        is_watch = path.name.startswith("watch")
        validator = watch_validator if is_watch else sign_validator
        errs = validate_file(path, validator, is_watch=is_watch)
        all_errors.extend(errs)
        if not errs:
            data = load_json(path)
            if is_watch:
                sz = minified_utf8_size(data)
                max_watch_bytes = max(max_watch_bytes, sz)
            else:
                seen_sign_kinds.add(data["properties"]["kind"])

    expected_kinds = set(sign_schema["properties"]["properties"]["properties"]["kind"]["enum"])
    missing_kinds = sorted(expected_kinds - seen_sign_kinds)
    if missing_kinds:
        all_errors.append(f"Thiếu ví dụ hợp lệ cho các kind: {missing_kinds}")

    # 2. Validate mọi ví dụ không hợp lệ (bắt buộc phải lỗi)
    invalid_dir = SPEC_DIR / "examples" / "invalid"
    invalid_files = sorted(invalid_dir.glob("*.json")) if invalid_dir.exists() else []
    if not invalid_files:
        all_errors.append("Không tìm thấy ví dụ nào trong spec/examples/invalid/")
    for path in invalid_files:
        is_watch = path.name.startswith("watch")
        validator = watch_validator if is_watch else sign_validator
        errs = validate_file(path, validator, is_watch=is_watch)
        if not errs:
            all_errors.append(f"invalid/{path.name}: đáng lẽ phải FAIL nhưng lại PASSED!")

    # 3. Đối chiếu chéo YAML với Schema
    qcvn = yaml.safe_load(QCVN_YAML_PATH.read_text(encoding="utf-8"))
    if not qcvn.get("meta", {}).get("verified"):
        all_errors.append("qcvn41-codes.yaml: meta.verified phải là true")
    code_pat = re.compile(sign_schema["properties"]["properties"]["properties"]["qcvn_code"]["pattern"])
    for item in qcvn.get("codes", []):
        if item.get("kind") not in expected_kinds:
            all_errors.append(f"qcvn41-codes.yaml: kind không hợp lệ {item.get('kind')} ở mã {item.get('code')}")
        if not code_pat.match(str(item.get("code", ""))):
            all_errors.append(f"qcvn41-codes.yaml: mã {item.get('code')} không khớp pattern schema")

    tt38 = yaml.safe_load(TT38_YAML_PATH.read_text(encoding="utf-8"))
    if not tt38.get("meta", {}).get("verified"):
        all_errors.append("speed-rules-tt38-2024.yaml: meta.verified phải là true")
    for cls_name in ("car_light", "heavy", "bus_tractor_special", "trailer_tank_mixer"):
        if cls_name not in tt38.get("rural", {}):
            all_errors.append(f"speed-rules-tt38-2024.yaml: thiếu nhóm {cls_name} trong rural")

    # 4. Kiểm tra danh mục 34 tỉnh/thành Việt Nam
    provs_doc = yaml.safe_load(PROVINCES_YAML_PATH.read_text(encoding="utf-8"))
    provs_list = provs_doc.get("provinces", [])
    iso_codes = [p.get("iso") for p in provs_list]
    if len(provs_list) != 34 or len(set(iso_codes)) != 34:
        all_errors.append(f"provinces-vn-34.yaml: phải có đúng 34 mã tỉnh duy nhất (hiện có {len(provs_list)})")
    for p in provs_list:
        if not str(p.get("iso", "")).startswith("VN-"):
            all_errors.append(f"provinces-vn-34.yaml: mã tỉnh không hợp lệ {p.get('iso')}")

    # 5. Kiểm tra MapLibre style nền Việt Nam (ODbL + nhãn chủ quyền)
    map_style = load_json(MAP_STYLE_PATH)
    if map_style.get("version") != 8:
        all_errors.append("map-style-vn.json: version phải bằng 8 (MapLibre GL Style v8)")
    style_text = MAP_STYLE_PATH.read_text(encoding="utf-8")
    for required_token in ("© OpenStreetMap contributors", "Quần đảo Hoàng Sa", "Quần đảo Trường Sa", "Biển Đông"):
        if required_token not in style_text:
            all_errors.append(f"map-style-vn.json: thiếu chuỗi bắt buộc '{required_token}'")

    if all_errors:
        print("VALIDATION FAILED:", file=sys.stderr)
        for e in all_errors:
            print("  -", e, file=sys.stderr)
        return 1

    print(
        f"VALIDATION PASSED: {len(valid_files)} valid ({len(seen_sign_kinds)}/{len(expected_kinds)} sign kinds, "
        f"max watch payload = {max_watch_bytes} B < {WATCH_TARGET_BYTES} B), "
        f"{len(invalid_files)} invalid rejected, QCVN & TT38 YAML, 34 provinces & VN map style consistent."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
