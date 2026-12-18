from __future__ import annotations

import json
import sys
import threading
from pathlib import Path

import duckdb

EXT_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = EXT_DIR.parents[1]
MODERATION_DIR = REPO_ROOT / "tools" / "moderation-web"
for p in (str(EXT_DIR), str(MODERATION_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from mapillary_ingest import convert_mapillary_features, push_reports_to_moderation  # noqa: E402
from moderation_server import create_server  # noqa: E402
from overture_compare import analyze_overture_parquet, render_markdown_report  # noqa: E402


def test_mapillary_ingest_maps_valid_schema_and_pushes_to_moderation(tmp_path: Path):
    raw_samples = [
        {
            "id": "mly_speed_60",
            "geometry": {"type": "Point", "coordinates": [106.701, 10.775]},
            "object_value": "regulatory--maximum-speed-limit-60--g1",
            "aligned_direction": 90,
            "images": {"data": [{"id": "9988776655"}]},
        },
        {
            "id": "mly_cam_80",
            "geometry": {"type": "Point", "coordinates": [105.842, 21.028]},
            "object_value": "warning--speed-camera--g1",
            "compass_angle": 180,
            "images": {"data": [{"id": "1122334455"}]},
        },
        {
            # Ngoài Việt Nam -> tự động bỏ qua
            "id": "mly_outside_vn",
            "geometry": {"type": "Point", "coordinates": [121.0, 31.2]},
            "object_value": "regulatory--maximum-speed-limit-50--g1",
        },
    ]

    features, mod_payloads = convert_mapillary_features(raw_samples, today_iso="2026-12-18")
    assert len(features) == 2
    assert features[0]["properties"]["kind"] == "speed_limit"
    assert features[0]["properties"]["value"] == 60.0
    assert features[1]["properties"]["kind"] == "speed_camera"
    assert "mapillary.com/app/?pKey=1122334455" in mod_payloads[1]["evidence_url"]

    # Đẩy vào moderation server thật và kiểm chứng quy trình duyệt
    server, store = create_server("127.0.0.1", 0, tmp_path / "mly_mod.db")
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        created = push_reports_to_moderation(f"http://127.0.0.1:{port}", mod_payloads)
        assert len(created) == 2
        for rep in created:
            code, _ = store.review_report(rep["id"], {"reviewer_id": "human_mod", "decision": "approve"})
            assert code == 200
        exported = store.export_approved_geojson()
        assert len(exported["features"]) == 2
    finally:
        server.shutdown()
        server.server_close()


def test_overture_compare_duckdb_parquet(tmp_path: Path):
    parquet_path = tmp_path / "vn_segments.parquet"
    con = duckdb.connect(database=":memory:")
    con.execute(
        f"""
        COPY (
            SELECT 'motorway' AS class, [{{'max_speed': {{'value': 120}}}}] AS speed_limits,
                   {{'xmin': 106.6, 'xmax': 106.8, 'ymin': 10.7, 'ymax': 10.9}} AS bbox
            UNION ALL
            SELECT 'primary' AS class, [{{'max_speed': {{'value': 80}}}}] AS speed_limits,
                   {{'xmin': 105.8, 'xmax': 105.9, 'ymin': 21.0, 'ymax': 21.1}} AS bbox
            UNION ALL
            SELECT 'primary' AS class, NULL AS speed_limits,
                   {{'xmin': 105.8, 'xmax': 105.9, 'ymin': 21.0, 'ymax': 21.1}} AS bbox
            UNION ALL
            SELECT 'primary' AS class, [{{'max_speed': {{'value': 50}}}}] AS speed_limits,
                   {{'xmin': 125.0, 'xmax': 125.1, 'ymin': 35.0, 'ymax': 35.1}} AS bbox
        ) TO '{parquet_path.as_posix()}' (FORMAT PARQUET)
        """
    )
    con.close()

    summary = analyze_overture_parquet(str(parquet_path))
    assert summary["total_segments"] == 3  # đoạn thứ 4 nằm ngoài VN đã được lọc
    assert summary["with_speed_limit"] == 2
    by_class = {c["road_class"]: c for c in summary["classes"]}
    assert by_class["motorway"]["overture_speed_pct"] == 100.0
    assert by_class["primary"]["overture_speed_pct"] == 50.0

    md = render_markdown_report(summary)
    assert "Overture Maps" in md
    assert "`motorway`" in md
