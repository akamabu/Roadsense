from __future__ import annotations

import gzip
import json
import sys
from pathlib import Path

import pytest

PACK_DIR = Path(__file__).resolve().parents[1]
if str(PACK_DIR) not in sys.path:
    sys.path.insert(0, str(PACK_DIR))

from build_catalog import build_catalog, sha256_file  # noqa: E402


def test_build_catalog_verifies_files_and_rejects_corruption(tmp_path: Path):
    packs_root = tmp_path / "packs"
    p1 = packs_root / "vn-hn-thanh-pho-ha-noi"
    p1.mkdir(parents=True)

    signs_bytes = gzip.compress(b'{"type":"FeatureCollection","features":[]}', mtime=0)
    roads_bytes = gzip.compress(b'{"type":"FeatureCollection","features":[]}', mtime=0)
    (p1 / "signs.geojson.gz").write_bytes(signs_bytes)
    (p1 / "roads.geojson.gz").write_bytes(roads_bytes)
    (p1 / "ATTRIBUTION.txt").write_text("© OpenStreetMap contributors (ODbL 1.0)\n", encoding="utf-8")

    manifest = {
        "pack_version": "1.0.0",
        "schema_version": "1.0.0",
        "province_iso": "VN-HN",
        "province_name": "Thành phố Hà Nội",
        "province_slug": "thanh-pho-ha-noi",
        "osm_timestamp": "2026-12-17T21:20:51Z",
        "border_buffer_m": 500,
        "bbox": [105.28, 20.56, 106.02, 21.39],
        "sign_count": 10,
        "road_count": 20,
        "license": "ODbL-1.0",
        "attribution": "© OpenStreetMap contributors",
        "files": [
            {"name": "signs.geojson.gz", "bytes": len(signs_bytes), "sha256": sha256_file(p1 / "signs.geojson.gz")},
            {"name": "roads.geojson.gz", "bytes": len(roads_bytes), "sha256": sha256_file(p1 / "roads.geojson.gz")},
            {"name": "ATTRIBUTION.txt", "bytes": (p1 / "ATTRIBUTION.txt").stat().st_size, "sha256": sha256_file(p1 / "ATTRIBUTION.txt")},
        ],
    }
    (p1 / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    catalog = build_catalog(packs_root, base_url="https://github.com/akamabu/Roadsense/releases/download/packs-latest")
    assert catalog["province_count"] == 1
    assert catalog["total_signs"] == 10
    assert catalog["license"] == "ODbL-1.0"
    assert catalog["provinces"][0]["manifest_path"] == "vn-hn-thanh-pho-ha-noi/manifest.json"
    assert catalog["provinces"][0]["download_url"] == "https://github.com/akamabu/Roadsense/releases/download/packs-latest/vn-hn-thanh-pho-ha-noi.zip"
    assert (packs_root / "catalog.json").is_file()

    # Corrupt compressed file and ensure catalog builder fails loudly
    (p1 / "signs.geojson.gz").write_bytes(b"corrupted")
    with pytest.raises(ValueError):
        build_catalog(packs_root)
