#!/usr/bin/env python3
"""Quét các thư mục gói tỉnh trong `--packs-dir`, kiểm tra SHA-256 của từng manifest và xuất `catalog.json`."""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def verify_and_collect_manifest(pack_dir: Path, packs_root: Path) -> Dict[str, Any]:
    manifest_path = pack_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    total_bytes = 0
    for f_entry in manifest.get("files", []):
        target = pack_dir / f_entry["name"]
        if not target.is_file():
            raise FileNotFoundError(f"Thiếu tệp {target}")
        actual_size = target.stat().st_size
        if actual_size != int(f_entry["bytes"]):
            raise ValueError(f"Sai kích thước {target}: {actual_size} != {f_entry['bytes']}")
        actual_sha = sha256_file(target)
        if actual_sha.lower() != f_entry["sha256"].lower():
            raise ValueError(f"Sai SHA-256 cho {target}: {actual_sha} != {f_entry['sha256']}")
        total_bytes += actual_size

    attr_path = pack_dir / "ATTRIBUTION.txt"
    if not attr_path.is_file() or "OpenStreetMap" not in attr_path.read_text(encoding="utf-8"):
        raise ValueError(f"Thiếu hoặc sai ATTRIBUTION.txt trong {pack_dir}")

    rel_manifest = manifest_path.relative_to(packs_root).as_posix()
    return {
        "iso": manifest["province_iso"],
        "name": manifest["province_name"],
        "slug": manifest["province_slug"],
        "sign_count": int(manifest["sign_count"]),
        "road_count": int(manifest["road_count"]),
        "bbox": manifest.get("bbox", []),
        "total_bytes": total_bytes,
        "manifest_path": rel_manifest,
        "manifest_sha256": sha256_file(manifest_path),
        "osm_timestamp": manifest.get("osm_timestamp", ""),
        "border_buffer_m": int(manifest.get("border_buffer_m", 500)),
    }


def build_catalog(
    packs_dir: Path,
    out_file: Path | None = None,
    generated_at: str | None = None,
    base_url: str | None = None,
) -> Dict[str, Any]:
    packs_root = Path(packs_dir).resolve()
    entries: List[Dict[str, Any]] = []

    if packs_root.is_dir():
        for child in sorted(packs_root.iterdir()):
            if child.is_dir() and (child / "manifest.json").is_file():
                entries.append(verify_and_collect_manifest(child, packs_root))

    entries.sort(key=lambda e: (e["iso"], e["slug"]))
    osm_ts = entries[0]["osm_timestamp"] if entries else ""
    buffer_m = entries[0]["border_buffer_m"] if entries else 500
    clean_base = base_url.rstrip("/") if base_url else None

    provinces_payload: List[Dict[str, Any]] = []
    for e in entries:
        item: Dict[str, Any] = {
            "iso": e["iso"],
            "name": e["name"],
            "slug": e["slug"],
            "sign_count": e["sign_count"],
            "road_count": e["road_count"],
            "bbox": e["bbox"],
            "total_bytes": e["total_bytes"],
            "manifest_path": e["manifest_path"],
            "manifest_sha256": e["manifest_sha256"],
        }
        if clean_base:
            pack_folder = Path(e["manifest_path"]).parent.as_posix()
            item["download_url"] = f"{clean_base}/{pack_folder}.zip"
            item["pack_base_url"] = f"{clean_base}/{pack_folder}"
        provinces_payload.append(item)

    catalog: Dict[str, Any] = {
        "catalog_version": "1.0.0",
        "generated_at": generated_at or osm_ts or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "osm_timestamp": osm_ts,
        "border_buffer_m": buffer_m,
        "province_count": len(entries),
        "total_signs": sum(e["sign_count"] for e in entries),
        "total_roads": sum(e["road_count"] for e in entries),
        "total_bytes": sum(e["total_bytes"] for e in entries),
        "license": "ODbL-1.0",
        "attribution": "© OpenStreetMap contributors",
        "provinces": provinces_payload,
    }

    target_out = out_file or (packs_root / "catalog.json")
    target_out.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return catalog


def main() -> None:
    parser = argparse.ArgumentParser(description="Build RoadSense offline province catalog.json")
    parser.add_argument("--packs-dir", type=Path, default=Path("data-pipeline/province-pack/out"))
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--base-url", type=str, default=None, help="Base URL để sinh trường download_url/pack_base_url cho GitHub Releases")
    args = parser.parse_args()
    catalog = build_catalog(args.packs_dir, args.out, base_url=args.base_url)
    print(f"Đã tạo catalog.json: {catalog['province_count']} tỉnh, {catalog['total_signs']} biển báo")


if __name__ == "__main__":
    main()
