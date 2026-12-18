#!/usr/bin/env python3
"""
Trích xuất biển báo từ Mapillary Graph API v4 (ảnh CC BY-SA 4.0) trong vùng Việt Nam,
ánh xạ sang `sign-feature.schema.json` và (tùy chọn) đẩy vào `tools/moderation-web` để cộng đồng kiểm duyệt.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from jsonschema import Draft202012Validator, FormatChecker

REPO_ROOT = Path(__file__).resolve().parents[2]
SIGN_SCHEMA_PATH = REPO_ROOT / "spec" / "sign-feature.schema.json"
DEFAULT_VN_BBOX = (106.60, 10.70, 106.80, 10.88)  # TP.HCM mẫu mặc định (tránh quá tải API)

SPEED_RE = re.compile(r"^regulatory--maximum-speed-limit-(\d+)(?:--|$)")
WEIGHT_RE = re.compile(r"^regulatory--(?:maximum-weight-limit|weight-limit)-(\d+(?:\.\d+)?)t?(?:--|$)")


def map_mapillary_object_value(object_value: str) -> Optional[Tuple[str, Optional[str], Optional[float], Optional[str], str]]:
    """Ánh xạ `object_value` của Mapillary sang `(kind, qcvn_code, value, unit, ends_at)`."""
    val = (object_value or "").strip().lower()
    if not val:
        return None

    m_spd = SPEED_RE.match(val)
    if m_spd:
        return ("speed_limit", "P.127", float(int(m_spd.group(1))), "km/h", "next_intersection")

    if val.startswith("regulatory--end-of-maximum-speed-limit"):
        return ("speed_limit_end", "DP.134", None, None, "none")

    if val.startswith("regulatory--no-overtaking-by-heavy-goods-vehicles"):
        return ("no_overtaking", "P.126", None, None, "next_intersection")
    if val.startswith("regulatory--no-overtaking"):
        return ("no_overtaking", "P.125", None, None, "next_intersection")
    if val.startswith("regulatory--end-of-prohibition-of-overtaking"):
        return ("no_overtaking_end", "DP.133", None, None, "none")

    if val.startswith("regulatory--no-left-turn"):
        return ("no_turn", "P.123a", None, None, "none")
    if val.startswith("regulatory--no-right-turn"):
        return ("no_turn", "P.123b", None, None, "none")
    if val.startswith("regulatory--no-u-turn"):
        return ("no_u_turn", "P.124a", None, None, "none")

    m_wt = WEIGHT_RE.match(val)
    if m_wt:
        return ("weight_limit", "P.115", float(m_wt.group(1)), "t", "none")

    if "speed-camera" in val or "enforcement" in val:
        return ("speed_camera", None, None, None, "none")

    if val.startswith("complementary--"):
        return None
    if val.startswith("information--motorway") or "toll" in val:
        return ("toll", "IE.472a", None, None, "none")

    return None


def convert_mapillary_features(
    raw_features: Iterable[Dict[str, Any]],
    schema_path: Path = SIGN_SCHEMA_PATH,
    today_iso: Optional[str] = None,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Chuyển danh sách `map_features` thô từ Mapillary thành:
    - danh sách GeoJSON Feature đã validate theo `sign-feature.schema.json`
    - danh sách bản ghi gửi `/api/reports` của `tools/moderation-web`
    """
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    date_str = today_iso or datetime.now(timezone.utc).strftime("%Y-%m-%d")

    sign_features: List[Dict[str, Any]] = []
    moderation_payloads: List[Dict[str, Any]] = []

    for feat in raw_features:
        obj_val = feat.get("object_value", "")
        mapped = map_mapillary_object_value(obj_val)
        if mapped is None:
            continue

        coords = (feat.get("geometry") or {}).get("coordinates") or []
        if len(coords) < 2:
            continue
        lon = float(coords[0])
        lat = float(coords[1])
        if not (102.0 <= lon <= 118.0 and 8.0 <= lat <= 24.0):
            continue

        kind, qcvn_code, num_val, unit, ends_at = mapped
        raw_id = re.sub(r"[^A-Za-z0-9/_-]", "_", str(feat.get("id", "unknown")))
        bearing_raw = feat.get("aligned_direction")
        if bearing_raw is None:
            bearing_raw = feat.get("compass_angle")
        bearing = int(round(float(bearing_raw))) % 360 if bearing_raw is not None else None

        images_data = (feat.get("images") or {}).get("data") or []
        first_image_id = images_data[0].get("id") if images_data else None
        evidence_url = (
            f"https://www.mapillary.com/app/?pKey={first_image_id}"
            if first_image_id
            else f"https://www.mapillary.com/app/?focus=map&z=18&lat={lat:.6f}&lng={lon:.6f}"
        )

        props: Dict[str, Any] = {
            "id": f"mapillary:{raw_id}",
            "kind": kind,
            "qcvn_code": qcvn_code,
            "qcvn_version": "41:2024",
            "ends_at": ends_at,
            "source": "mapillary",
            "confidence": 0.72,
            "verified_by": 0,
            "last_verified": date_str,
        }
        if num_val is not None:
            props["value"] = num_val
        if unit is not None:
            props["unit"] = unit
        if bearing is not None:
            props["bearing"] = bearing
            props["bearing_tol"] = 45

        geo_feat = {
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [round(lon, 6), round(lat, 6)]},
            "properties": props,
        }
        errs = list(validator.iter_errors(geo_feat))
        if errs:
            raise ValueError(f"Mapillary feature {raw_id} không hợp lệ schema: {errs[0].message}")

        sign_features.append(geo_feat)

        mod_item: Dict[str, Any] = {
            "kind": kind,
            "qcvn_code": qcvn_code,
            "lon": round(lon, 6),
            "lat": round(lat, 6),
            "ends_at": ends_at,
            "source": "mapillary",
            "evidence_url": evidence_url,
            "reporter_id": "mapillary_ingest_bot",
        }
        if num_val is not None:
            mod_item["value"] = num_val
        if unit is not None:
            mod_item["unit"] = unit
        if bearing is not None:
            mod_item["bearing"] = bearing
        moderation_payloads.append(mod_item)

    return sign_features, moderation_payloads


def fetch_mapillary_features(
    bbox: Tuple[float, float, float, float],
    access_token: str,
    limit: int = 500,
) -> List[Dict[str, Any]]:
    params = urllib.parse.urlencode(
        {
            "access_token": access_token,
            "fields": "id,geometry,object_value,first_seen_at,last_seen_at,images",
            "bbox": f"{bbox[0]},{bbox[1]},{bbox[2]},{bbox[3]}",
            "limit": str(limit),
        }
    )
    url = f"https://graph.mapillary.com/map_features?{params}"
    req = urllib.request.Request(url, headers={"User-Agent": "RoadSense-OSM-Ingest/1.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return list(data.get("data", []))


def push_reports_to_moderation(moderation_base_url: str, reports: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    base = moderation_base_url.rstrip("/")
    created: List[Dict[str, Any]] = []
    for item in reports:
        raw = json.dumps(item).encode("utf-8")
        req = urllib.request.Request(
            f"{base}/api/reports",
            data=raw,
            method="POST",
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            created.append(json.loads(resp.read().decode("utf-8")))
    return created


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest traffic signs from Mapillary Graph API v4")
    parser.add_argument(
        "--bbox",
        default=",".join(str(x) for x in DEFAULT_VN_BBOX),
        help="min_lon,min_lat,max_lon,max_lat trong Việt Nam",
    )
    parser.add_argument("--token", default=os.environ.get("MAPILLARY_ACCESS_TOKEN", ""))
    parser.add_argument("--input-json", type=Path, default=None, help="Đọc dữ liệu Mapillary JSON đã tải sẵn thay cho gọi mạng")
    parser.add_argument("--out-geojson", type=Path, default=Path("mapillary-signs.geojson"))
    parser.add_argument("--push-moderation-url", default="", help="URL http://127.0.0.1:8765 để đẩy vào moderation-web")
    args = parser.parse_args()

    if args.input_json is not None:
        raw_json = json.loads(args.input_json.read_text(encoding="utf-8"))
        raw_feats = raw_json.get("data", raw_json) if isinstance(raw_json, dict) else raw_json
    else:
        if not args.token:
            raise SystemExit("Cần truyền --token hoặc biến môi trường MAPILLARY_ACCESS_TOKEN (hoặc --input-json)")
        bbox_vals = tuple(float(v) for v in args.bbox.split(","))
        if len(bbox_vals) != 4:
            raise SystemExit("--bbox phải có đúng 4 số: min_lon,min_lat,max_lon,max_lat")
        raw_feats = fetch_mapillary_features(bbox_vals, args.token)  # type: ignore[arg-type]

    features, reports = convert_mapillary_features(raw_feats)
    fc = {
        "type": "FeatureCollection",
        "attribution": "Mapillary traffic sign detections (CC BY-SA 4.0) -> review & contribute via OpenStreetMap",
        "features": features,
    }
    args.out_geojson.write_text(json.dumps(fc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Đã xuất {len(features)} biển Mapillary hợp lệ schema -> {args.out_geojson}")

    if args.push_moderation_url:
        pushed = push_reports_to_moderation(args.push_moderation_url, reports)
        print(f"Đã đẩy {len(pushed)} báo cáo chờ kiểm duyệt lên {args.push_moderation_url}")


if __name__ == "__main__":
    main()
