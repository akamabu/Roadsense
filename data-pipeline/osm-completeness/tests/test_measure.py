from pathlib import Path
import csv
import importlib.util
import sys

import pytest

MODULE_PATH = Path(__file__).resolve().parents[1] / "measure_osm_completeness.py"
SPEC = importlib.util.spec_from_file_location("measure_osm_completeness", MODULE_PATH)
assert SPEC and SPEC.loader
mod = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = mod
SPEC.loader.exec_module(mod)


def test_normalize_route_refs_variants():
    assert mod.normalize_route_refs("QL1A") == ["QL.1A"]
    assert mod.normalize_route_refs("QL.1A") == ["QL.1A"]
    assert mod.normalize_route_refs("QL 05") == ["QL.5"]
    assert mod.normalize_route_refs("Quốc lộ 51") == ["QL.51"]
    assert mod.normalize_route_refs("CT1") == ["CT.01"]
    assert mod.normalize_route_refs("ĐCT.02") == ["CT.02"]
    assert mod.normalize_route_refs("CT 10") == ["CT.10"]
    assert mod.normalize_route_refs("AH1;QL.1A;QL.14;TL.25") == ["QL.1A", "QL.14"]
    assert mod.normalize_route_refs("QL1A;QL 1A") == ["QL.1A"]
    assert mod.normalize_route_refs("") == []
    assert mod.normalize_route_refs(None) == []


def test_parse_traffic_sign_flags():
    flags = mod.parse_traffic_sign_flags(["VN:R.420", "VN:P.127[60];VN:P.125"])
    assert flags["has_traffic_sign"] is True
    assert flags["is_r420"] is True
    assert flags["is_r421"] is False
    assert flags["is_p125"] is True
    assert flags["is_p127"] is True

    flags2 = mod.parse_traffic_sign_flags(["R421", "VN:P.127a[80]"])
    assert flags2["is_r421"] is True
    assert flags2["is_p127"] is True

    # Không khớp nhầm mã khác như P.1270 hoặc R.4201
    flags3 = mod.parse_traffic_sign_flags(["maxspeed", "city_limit", "VN:R.4201"])
    assert flags3["is_generic_maxspeed"] is True
    assert flags3["is_city_limit"] is True
    assert flags3["is_r420"] is False


def test_geometry_distance_helpers():
    # ~111.19 m mỗi 0.001 độ vĩ độ
    d_lat = mod.haversine_m(10.0, 106.0, 10.001, 106.0)
    assert 110.0 <= d_lat <= 112.5

    # Điểm lệch vuông góc ~11.1 m cạnh đoạn thẳng
    d_seg = mod.point_to_segment_distance_m(10.0001, 106.0005, 10.0, 106.0, 10.0, 106.001)
    assert 10.5 <= d_seg <= 11.8

    # Điểm ở xa ngoài 25 m
    d_far = mod.point_to_segment_distance_m(10.0005, 106.0005, 10.0, 106.0, 10.0, 106.001)
    assert d_far > 50.0


def test_aggregate_duckdb_dedup_and_deterministic(tmp_path: Path):
    # Way 1 là quốc lộ mang 2 mã ref cùng lúc (QL.1A và QL.51) -> summary không được cộng đôi
    ways = [
        mod.WayRecord(
            way_id=1,
            category="national_highway",
            highway="trunk",
            route_refs=["QL.1A", "QL.51"],
            length_km=10.0,
            est_centerline_km=5.0,
            has_maxspeed=True,
            has_lanes=True,
            has_oneway=True,
            last_edited="2026-12-10",
        ),
        mod.WayRecord(
            way_id=2,
            category="national_highway",
            highway="primary",
            route_refs=["QL.1A"],
            length_km=10.0,
            est_centerline_km=10.0,
            has_maxspeed=False,
            has_lanes=False,
            has_oneway=False,
            last_edited="2026-12-12",
        ),
        mod.WayRecord(
            way_id=3,
            category="motorway",
            highway="motorway",
            route_refs=["CT.01"],
            length_km=20.0,
            est_centerline_km=10.0,
            has_maxspeed=True,
            has_lanes=True,
            has_oneway=True,
            last_edited="2026-12-15",
        ),
    ]
    nodes = {
        100: mod.SignCameraNode(
            node_id=100,
            lat=10.0,
            lon=106.0,
            last_edited="2026-12-11",
            has_traffic_sign=True,
            is_r420=True,
            is_r421=False,
            is_p125=False,
            is_p126=False,
            is_p127=True,
            is_generic_maxspeed=False,
            is_city_limit=False,
            is_speed_camera=False,
            is_enforcement_device=False,
            raw_sign_tokens=["VN:R.420", "VN:P.127[60]"],
        ),
        101: mod.SignCameraNode(
            node_id=101,
            lat=10.1,
            lon=106.1,
            last_edited="2026-12-14",
            has_traffic_sign=False,
            is_r420=False,
            is_r421=False,
            is_p125=False,
            is_p126=False,
            is_p127=False,
            is_generic_maxspeed=False,
            is_city_limit=False,
            is_speed_camera=True,
            is_enforcement_device=True,
            raw_sign_tokens=[],
        ),
    }
    matched_node_routes = {
        100: {("QL.1A", "national_highway"), ("QL.51", "national_highway")},
        101: {("CT.01", "motorway")},
    }

    s1, r1, nt1 = mod.aggregate_with_duckdb(ways, nodes, matched_node_routes)
    s2, r2, nt2 = mod.aggregate_with_duckdb(ways, nodes, matched_node_routes)
    assert s1 == s2 and r1 == r2 and nt1 == nt2

    by_cat = {row["category"]: row for row in s1}
    assert by_cat["national_highway"]["length_km"] == pytest.approx(20.0)
    assert by_cat["national_highway"]["est_centerline_km"] == pytest.approx(15.0)
    assert by_cat["national_highway"]["maxspeed_pct"] == pytest.approx(50.0)
    assert by_cat["national_highway"]["distinct_routes"] == 2
    assert by_cat["national_highway"]["r420_nodes"] == 1
    assert by_cat["motorway"]["length_km"] == pytest.approx(20.0)
    assert by_cat["motorway"]["maxspeed_pct"] == pytest.approx(100.0)
    assert by_cat["motorway"]["speed_camera_nodes"] == 1

    summary_fields = list(s1[0].keys())
    mod.write_csv(tmp_path / "summary.csv", s1, summary_fields)
    with open(tmp_path / "summary.csv", encoding="utf-8") as f:
        csv_rows = list(csv.DictReader(f))
    assert len(csv_rows) == 2

    md = mod.render_markdown_report(
        pbf_path=Path("vietnam-latest.osm.pbf"),
        pbf_size_bytes=1024 * 1024,
        pbf_mtime_iso="2026-12-18 00:00 UTC",
        summary_rows=s1,
        routes_rows=r1,
        node_totals=nt1,
        enforcement_total=1,
        enforcement_counts=mod.Counter({"maxspeed": 1}),
        top_sign_tokens=[("VN:R.420", 1)],
        sign_radius_m=25.0,
        top_routes=10,
    )
    assert "CT.01" in md
    assert "QL.1A" in md
    assert "3000 km" in md


def test_end_to_end_osm_xml_pipeline(tmp_path: Path):
    osm_xml = """<?xml version='1.0' encoding='UTF-8'?>
<osm version='0.6' generator='test'>
  <node id='1' lat='10.8000' lon='106.7000' timestamp='2026-12-01T10:00:00Z'>
    <tag k='traffic_sign' v='VN:R.420'/>
  </node>
  <node id='2' lat='10.8000' lon='106.7100' timestamp='2026-12-02T10:00:00Z'>
    <tag k='traffic_sign:direction' v='forward'/>
  </node>
  <node id='3' lat='10.8001' lon='106.7050' timestamp='2026-12-03T10:00:00Z'>
    <tag k='highway' v='speed_camera'/>
  </node>
  <node id='4' lat='10.8100' lon='106.7000' timestamp='2026-12-04T10:00:00Z'/>
  <node id='5' lat='10.8100' lon='106.7100' timestamp='2026-12-04T10:00:00Z'/>
  <node id='6' lat='10.8100' lon='106.7050' timestamp='2026-12-05T10:00:00Z'/>
  <way id='10' timestamp='2026-12-10T10:00:00Z'>
    <nd ref='1'/><nd ref='2'/>
    <tag k='highway' v='trunk'/>
    <tag k='ref' v='QL1'/>
    <tag k='maxspeed:forward' v='60'/>
    <tag k='lanes' v='2'/>
    <tag k='oneway' v='no'/>
  </way>
  <way id='11' timestamp='2026-12-15T10:00:00Z'>
    <nd ref='4'/><nd ref='5'/>
    <tag k='highway' v='motorway'/>
    <tag k='maxspeed' v='120'/>
    <tag k='lanes' v='2'/>
    <tag k='oneway' v='yes'/>
  </way>
  <relation id='20' timestamp='2026-12-16T10:00:00Z'>
    <member type='way' ref='11' role=''/>
    <tag k='type' v='route'/>
    <tag k='route' v='road'/>
    <tag k='ref' v='CT.01'/>
  </relation>
  <relation id='21' timestamp='2026-12-16T10:00:00Z'>
    <member type='node' ref='6' role='device'/>
    <tag k='type' v='enforcement'/>
    <tag k='enforcement' v='maxspeed'/>
  </relation>
</osm>
"""
    osm_file = tmp_path / "sample.osm"
    osm_file.write_text(osm_xml, encoding="utf-8")
    out_dir = tmp_path / "reports"

    summary_rows, routes_rows, node_totals = mod.analyze_pbf(osm_file, out_dir, sign_radius_m=25.0)
    by_cat = {r["category"]: r for r in summary_rows}
    assert by_cat["national_highway"]["maxspeed_pct"] == pytest.approx(100.0)
    assert by_cat["national_highway"]["r420_nodes"] == 1
    assert by_cat["national_highway"]["speed_camera_nodes"] == 1  # node 3 (~11m cạnh way 10)
    assert by_cat["national_highway"]["traffic_sign_nodes"] == 1  # node 2 chỉ có :direction nên không tính
    assert by_cat["motorway"]["distinct_routes"] == 1  # lấy CT.01 từ relation 20
    assert node_totals["total_enforcement_device_nodes"] == 1  # node 6 không có tag riêng nhưng là device
    assert (out_dir / "summary.csv").exists()
    assert (out_dir / "routes.csv").exists()
    assert (out_dir / "latest-report.md").exists()
