import gzip
import importlib.util
import json
import sys
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "build_province_pack.py"
SPEC = importlib.util.spec_from_file_location("build_province_pack", MODULE_PATH)
assert SPEC and SPEC.loader
mod = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = mod
SPEC.loader.exec_module(mod)


def test_border_buffer_shares_sign_across_adjacent_provinces(tmp_path: Path):
    # Tạo 2 tỉnh giả lập tiếp giáp tại kinh độ 106.7000
    # Tỉnh A: [106.60..106.70, 10.70..10.80]
    # Tỉnh B: [106.70..106.80, 10.70..10.80]
    # Biển tốc độ đặt tại lon=106.7010 (bên trong Tỉnh B, cách biên giới ~110 m < 500 m buffer)
    osm_xml = """<?xml version='1.0' encoding='UTF-8'?>
<osm version='0.6' generator='test'>
  <node id='1' lat='10.70' lon='106.60'/>
  <node id='2' lat='10.80' lon='106.60'/>
  <node id='3' lat='10.80' lon='106.70'/>
  <node id='4' lat='10.70' lon='106.70'/>
  <node id='5' lat='10.80' lon='106.80'/>
  <node id='6' lat='10.70' lon='106.80'/>

  <node id='100' lat='10.75' lon='106.7010' timestamp='2026-12-10T00:00:00Z'>
    <tag k='traffic_sign' v='VN:P.127[60]'/>
  </node>
  <node id='101' lat='10.75' lon='106.7100' timestamp='2026-12-10T00:00:00Z'/>
  <node id='102' lat='10.75' lon='106.6500' timestamp='2026-12-10T00:00:00Z'>
    <tag k='highway' v='speed_camera'/>
  </node>

  <way id='10'><nd ref='1'/><nd ref='2'/><nd ref='3'/><nd ref='4'/><nd ref='1'/></way>
  <way id='11'><nd ref='4'/><nd ref='3'/><nd ref='5'/><nd ref='6'/><nd ref='4'/></way>

  <way id='20' timestamp='2026-12-11T00:00:00Z'>
    <nd ref='100'/><nd ref='101'/>
    <tag k='highway' v='primary'/>
    <tag k='maxspeed' v='60'/>
    <tag k='oneway' v='no'/>
  </way>

  <relation id='30'>
    <member type='way' ref='10' role='outer'/>
    <tag k='type' v='boundary'/>
    <tag k='boundary' v='administrative'/>
    <tag k='admin_level' v='4'/>
    <tag k='ISO3166-2' v='VN-T1'/>
    <tag k='name' v='Tỉnh Giả Lập A'/>
  </relation>
  <relation id='31'>
    <member type='way' ref='11' role='outer'/>
    <tag k='type' v='boundary'/>
    <tag k='boundary' v='administrative'/>
    <tag k='admin_level' v='4'/>
    <tag k='ISO3166-2' v='VN-T2'/>
    <tag k='name' v='Tỉnh Giả Lập B'/>
  </relation>
</osm>
"""
    osm_file = tmp_path / "provs.osm"
    osm_file.write_text(osm_xml, encoding="utf-8")
    out_dir = tmp_path / "out"

    manifests = mod.extract_and_build_packs(
        pbf_path=osm_file,
        province_queries=["VN-T1", "VN-T2"],
        output_dir=out_dir,
        buffer_m=500.0,
        write_sqlite=True,
    )
    assert len(manifests) == 2

    m_a, m_b = manifests[0], manifests[1]
    dir_a = out_dir / f"vn-t1-{m_a['province_slug']}"
    dir_b = out_dir / f"vn-t2-{m_b['province_slug']}"

    assert (dir_a / "ATTRIBUTION.txt").exists()
    assert "© OpenStreetMap contributors" in (dir_a / "ATTRIBUTION.txt").read_text(encoding="utf-8")
    assert (dir_a / "pack.sqlite").exists()

    signs_a = json.loads(gzip.decompress((dir_a / "signs.geojson.gz").read_bytes()).decode("utf-8"))
    signs_b = json.loads(gzip.decompress((dir_b / "signs.geojson.gz").read_bytes()).decode("utf-8"))

    ids_a = {f["properties"]["id"] for f in signs_a["features"]}
    ids_b = {f["properties"]["id"] for f in signs_b["features"]}

    # Biển 100 nằm sát biên giới -> phải có trong CẢ HAI gói A và B
    assert "osm:node/100-sign" in ids_a
    assert "osm:node/100-sign" in ids_b
    # Camera 102 nằm sâu trong Tỉnh A -> chỉ có ở gói A
    assert "osm:node/102" in ids_a
    assert "osm:node/102" not in ids_b
    # Kiểm tra sha256 trong manifest
    for fm in m_a["files"]:
        assert fm["sha256"] == mod._compute_file_sha256(dir_a / fm["name"])


def test_road_export_includes_layer_bridge_tunnel_and_lane_speeds(tmp_path: Path):
    osm_xml = """<?xml version='1.0' encoding='UTF-8'?>
<osm version='0.6' generator='test'>
  <node id='1' lat='20.90' lon='105.70'/>
  <node id='2' lat='21.10' lon='105.70'/>
  <node id='3' lat='21.10' lon='105.90'/>
  <node id='4' lat='20.90' lon='105.90'/>
  <way id='10'><nd ref='1'/><nd ref='2'/><nd ref='3'/><nd ref='4'/><nd ref='1'/></way>

  <node id='200' lat='21.0000' lon='105.7850' timestamp='2026-12-10T00:00:00Z'/>
  <node id='201' lat='21.0100' lon='105.7850' timestamp='2026-12-10T00:00:00Z'/>
  <way id='21' timestamp='2026-12-11T00:00:00Z'>
    <nd ref='200'/><nd ref='201'/>
    <tag k='highway' v='trunk'/>
    <tag k='oneway' v='yes'/>
    <tag k='lanes' v='3'/>
    <tag k='layer' v='1'/>
    <tag k='bridge' v='yes'/>
    <tag k='maxspeed' v='80'/>
    <tag k='maxspeed:lanes' v='80|80|60'/>
  </way>

  <relation id='30'>
    <member type='way' ref='10' role='outer'/>
    <tag k='type' v='boundary'/>
    <tag k='boundary' v='administrative'/>
    <tag k='admin_level' v='4'/>
    <tag k='ISO3166-2' v='VN-HN-TEST'/>
    <tag k='name' v='Hà Nội Test'/>
  </relation>
</osm>
"""
    osm_file = tmp_path / "elevated.osm"
    osm_file.write_text(osm_xml, encoding="utf-8")
    out_dir = tmp_path / "out"

    manifests = mod.extract_and_build_packs(
        pbf_path=osm_file,
        province_queries=["VN-HN-TEST"],
        output_dir=out_dir,
        write_sqlite=False,
    )
    assert len(manifests) == 1
    pack_dir = out_dir / f"vn-hn-test-{manifests[0]['province_slug']}"
    roads = json.loads(gzip.decompress((pack_dir / "roads.geojson.gz").read_bytes()).decode("utf-8"))
    assert len(roads["features"]) == 1
    props = roads["features"][0]["properties"]
    assert props["layer"] == 1
    assert props["bridge"] is True
    assert props["tunnel"] is False
    assert props["maxspeed_lanes"] == [80, 80, 60]
