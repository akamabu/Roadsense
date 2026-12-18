#!/usr/bin/env python3
"""Pipeline chuyển vietnam-latest.osm.pbf thành gói dữ liệu offline theo từng tỉnh/thành."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
import re
import sqlite3
import sys
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

import osmium
from jsonschema import Draft202012Validator, FormatChecker
from shapely.geometry import LineString, Point, MultiPolygon
from shapely.geometry.base import BaseGeometry
from shapely.ops import polygonize, unary_union
from shapely.prepared import prep

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PBF_PATH = REPO_ROOT / "data-pipeline" / "osm-completeness" / ".cache" / "vietnam-latest.osm.pbf"
DEFAULT_OUTPUT_DIR = REPO_ROOT / "data-pipeline" / "province-pack" / "out"
SIGN_SCHEMA_PATH = REPO_ROOT / "spec" / "sign-feature.schema.json"

PACK_VERSION = "0.1.0"
SCHEMA_VERSION = "1.0.0"
DEFAULT_BUFFER_M = 500.0
ATTRIBUTION_LINE = "© OpenStreetMap contributors"
ATTRIBUTION_TEXT = (
    "RoadSense Province Data Pack\n"
    "Dữ liệu bản đồ, đường bộ và biển báo: © OpenStreetMap contributors\n"
    "Giấy phép dữ liệu: Open Database License (ODbL 1.0)\n"
    "https://opendatacommons.org/licenses/odbl/1-0/\n"
    "https://www.openstreetmap.org/copyright\n"
)

ROAD_HIGHWAYS = {
    "motorway",
    "motorway_link",
    "trunk",
    "trunk_link",
    "primary",
    "primary_link",
    "secondary",
    "secondary_link",
    "tertiary",
    "tertiary_link",
}
SIGN_NODE_KEYS = (
    "traffic_sign",
    "traffic_sign:forward",
    "traffic_sign:backward",
    "traffic_sign:2",
    "highway",
    "barrier",
    "maxweight",
)

_RE_INT_OR_FLOAT = re.compile(r"([0-9]+(?:\.[0-9]+)?)")
_RE_BRACKET_VAL = re.compile(r"\[([0-9]+(?:\.[0-9]+)?)\]")


def slugify(text: str) -> str:
    """Chuyển tên tiếng Việt sang slug ASCII viết thường."""
    text = text.replace("đ", "d").replace("Đ", "D")
    nfkd = unicodedata.normalize("NFKD", text)
    ascii_str = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+", "-", ascii_str.lower()).strip("-")


def bearing_deg(lon1: float, lat1: float, lon2: float, lat2: float) -> int:
    """Tính góc phương vị (0..359 độ theo chiều kim đồng hồ từ hướng Bắc)."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dlon = math.radians(lon2 - lon1)
    y = math.sin(dlon) * math.cos(phi2)
    x = math.cos(phi1) * math.sin(phi2) - math.sin(phi1) * math.cos(phi2) * math.cos(dlon)
    brng = (math.degrees(math.atan2(y, x)) + 360.0) % 360.0
    return int(round(brng)) % 360


def parse_speed_kmh(raw: Optional[str]) -> Optional[int]:
    """Phân tích giá trị maxspeed OSM sang km/h nguyên hợp lệ."""
    if not raw:
        return None
    s = raw.strip().lower()
    if s in ("none", "signals", "variable", "walk", "vn:urban", "vn:rural"):
        return None
    m = _RE_INT_OR_FLOAT.search(s)
    if not m:
        return None
    val = float(m.group(1))
    if "mph" in s:
        val *= 1.60934
    iv = int(round(val))
    if 5 <= iv <= 150:
        return iv
    return None


def parse_weight_tonnes(raw: Optional[str]) -> Optional[float]:
    """Phân tích giá trị maxweight/maxaxleload sang tấn."""
    if not raw:
        return None
    s = raw.strip().lower()
    m = _RE_INT_OR_FLOAT.search(s)
    if not m:
        return None
    val = float(m.group(1))
    if "kg" in s:
        val /= 1000.0
    if 0.1 <= val <= 200.0:
        return round(val, 2)
    return None


def parse_direction_bearing(tags: Any) -> Optional[int]:
    for k in ("direction", "traffic_sign:direction"):
        v = (tags.get(k) or "").strip()
        if v.isdigit():
            return int(v) % 360
    return None


def in_vietnam_bounds(lon: float, lat: float) -> bool:
    return 102.0 <= lon <= 118.0 and 8.0 <= lat <= 24.0


def map_traffic_sign_node(tags: Any) -> Optional[Tuple[str, Optional[str], Optional[float], Optional[str], Optional[str]]]:
    """Ánh xạ thẻ traffic_sign* trên node sang (kind, qcvn_code, value, unit, ends_at)."""
    sign_vals = [
        tags.get(k)
        for k in ("traffic_sign", "traffic_sign:forward", "traffic_sign:backward", "traffic_sign:2")
        if tags.get(k)
    ]
    if not sign_vals:
        return None

    joined = ";".join(sign_vals)
    upper = joined.upper()

    # Tốc độ tối đa
    m_p127 = re.search(r"(?:VN:)?(P\.?127[A-C]?)", upper)
    if m_p127:
        raw_code = m_p127.group(1)
        code = "P." + raw_code.split(".", 1)[-1].lstrip("P")
        if not code.startswith("P."):
            code = "P." + code[1:]
        m_val = _RE_BRACKET_VAL.search(joined)
        val = float(m_val.group(1)) if m_val else parse_speed_kmh(tags.get("maxspeed"))
        ends = "end_sign" if code == "P.127a" else "next_intersection"
        return ("speed_limit", code, val, "km/h" if val is not None else None, ends)

    if re.search(r"(?:VN:)?R\.?E,?9D", upper):
        m_val = _RE_BRACKET_VAL.search(joined)
        val = float(m_val.group(1)) if m_val else parse_speed_kmh(tags.get("maxspeed"))
        return ("speed_limit", "R.E,9d", val, "km/h" if val is not None else None, "end_sign")

    if re.search(r"\bmaxspeed\b", joined, re.IGNORECASE):
        val = parse_speed_kmh(tags.get("maxspeed"))
        return ("speed_limit", "P.127" if val else None, float(val) if val else None, "km/h" if val else None, "next_intersection")

    if re.search(r"(?:VN:)?DP\.?134", upper):
        return ("speed_limit_end", "DP.134", None, None, "none")
    if re.search(r"(?:VN:)?DP\.?127", upper):
        return ("speed_limit_end", "DP.127", None, None, "none")
    if re.search(r"(?:VN:)?R\.?E,?10D", upper):
        return ("speed_limit_end", "R.E,10d", None, None, "none")
    if re.search(r"(?:VN:)?DP\.?135", upper):
        return ("restriction_end_all", "DP.135", None, None, "none")

    if re.search(r"(?:VN:)?R\.?420\b", upper) or "city_limit" in joined.lower():
        return ("urban_start", "R.420", None, None, "end_sign")
    if re.search(r"(?:VN:)?R\.?421\b", upper):
        return ("urban_end", "R.421", None, None, "none")

    if re.search(r"(?:VN:)?P\.?125\b", upper) or "overtaking" in joined.lower():
        return ("no_overtaking", "P.125", None, None, "next_intersection")
    if re.search(r"(?:VN:)?P\.?126\b", upper):
        return ("no_overtaking", "P.126", None, None, "next_intersection")
    if re.search(r"(?:VN:)?DP\.?133\b", upper):
        return ("no_overtaking_end", "DP.133", None, None, "none")

    if re.search(r"(?:VN:)?P\.?115\b", upper) or "maxweight" in joined.lower():
        wt = parse_weight_tonnes(tags.get("maxweight"))
        return ("weight_limit", "P.115", wt, "t" if wt is not None else None, "none")
    if re.search(r"(?:VN:)?P\.?116\b", upper):
        wt = parse_weight_tonnes(tags.get("maxaxleload"))
        return ("weight_limit", "P.116", wt, "t" if wt is not None else None, "none")

    return None


def list_provinces(pbf_path: Path) -> List[Dict[str, Any]]:
    """Liệt kê tất cả quan hệ hành chính admin_level=4 của Việt Nam (ISO3166-2 = VN-*)."""
    provs: List[Dict[str, Any]] = []
    fp = (
        osmium.FileProcessor(str(pbf_path))
        .with_filter(osmium.filter.EntityFilter(osmium.osm.RELATION))
        .with_filter(osmium.filter.TagFilter(("admin_level", "4")))
    )
    for r in fp:
        if r.tags.get("boundary") != "administrative":
            continue
        iso = r.tags.get("ISO3166-2") or ""
        if not iso.startswith("VN-"):
            continue
        name = r.tags.get("name") or iso
        outers = [m.ref for m in r.members if m.type == "w" and m.role in ("outer", "")]
        inners = [m.ref for m in r.members if m.type == "w" and m.role == "inner"]
        provs.append(
            {
                "relation_id": r.id,
                "iso": iso,
                "name": name,
                "name_en": r.tags.get("name:en") or name,
                "slug": slugify(name),
                "outers": outers,
                "inners": inners,
            }
        )
    provs.sort(key=lambda x: (x["iso"], x["name"]))
    return provs


def resolve_province(provinces: Sequence[Dict[str, Any]], query: str) -> Dict[str, Any]:
    q_upper = query.strip().upper()
    q_slug = slugify(query)
    for p in provinces:
        if p["iso"].upper() == q_upper:
            return p
    for p in provinces:
        if p["slug"] == q_slug or q_slug in p["slug"] or slugify(p["name_en"]) == q_slug:
            return p
    raise KeyError(f"Không tìm thấy tỉnh/thành khớp với '{query}'. Dùng --list-provinces để xem danh sách.")


def build_province_geometries(
    pbf_path: Path,
    selected_provinces: Sequence[Dict[str, Any]],
    buffer_m: float,
) -> Dict[str, Tuple[BaseGeometry, Tuple[float, float, float, float]]]:
    """Dựng đa giác Shapely (kèm vùng đệm biên giới) cho các tỉnh được chọn."""
    needed_way_ids: Set[int] = set()
    for p in selected_provinces:
        needed_way_ids.update(p["outers"])
        needed_way_ids.update(p["inners"])

    way_lines: Dict[int, List[Tuple[float, float]]] = {}
    if needed_way_ids:
        fp = (
            osmium.FileProcessor(str(pbf_path))
            .with_locations()
            .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
            .with_filter(osmium.filter.IdFilter(needed_way_ids))
        )
        for w in fp:
            pts = [(n.location.lon, n.location.lat) for n in w.nodes if n.location.valid()]
            if len(pts) >= 2:
                way_lines[w.id] = pts

    buffer_deg = max(0.0, buffer_m) / 111000.0
    result: Dict[str, Tuple[BaseGeometry, Tuple[float, float, float, float]]] = {}
    for p in selected_provinces:
        outer_lines = [way_lines[wid] for wid in p["outers"] if wid in way_lines]
        inner_lines = [way_lines[wid] for wid in p["inners"] if wid in way_lines]
        outer_polys = list(polygonize(outer_lines))
        if not outer_polys:
            raise ValueError(f"Không dựng được đa giác ranh giới cho {p['iso']} ({p['name']})")
        geom: BaseGeometry = unary_union(outer_polys)
        if inner_lines:
            inner_polys = list(polygonize(inner_lines))
            if inner_polys:
                geom = geom.difference(unary_union(inner_polys))
        buffered = geom.buffer(buffer_deg) if buffer_deg > 0 else geom
        bounds = buffered.bounds  # (minlon, minlat, maxlon, maxlat)
        result[p["iso"]] = (buffered, bounds)
    return result


def make_sign_feature(
    fid: str,
    lon: float,
    lat: float,
    kind: str,
    source: str = "osm",
    qcvn_code: Optional[str] = None,
    value: Optional[float] = None,
    unit: Optional[str] = None,
    vehicles: Optional[List[str]] = None,
    time_cond: Optional[str] = None,
    bearing: Optional[int] = None,
    osm_way: Optional[int] = None,
    way_dir: str = "forward",
    ends_at: Optional[str] = None,
    section: Optional[Dict[str, Any]] = None,
    last_verified: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    if not in_vietnam_bounds(lon, lat):
        return None
    props: Dict[str, Any] = {
        "id": fid,
        "kind": kind,
        "source": source,
    }
    if qcvn_code is not None:
        props["qcvn_code"] = qcvn_code
        props["qcvn_version"] = "41:2024"
    else:
        props["qcvn_code"] = None
    if value is not None:
        props["value"] = value
    if unit is not None:
        props["unit"] = unit
    if vehicles or time_cond:
        ap: Dict[str, Any] = {}
        if vehicles:
            ap["vehicles"] = vehicles
        if time_cond:
            ap["time"] = time_cond
        props["applies_to"] = ap
    if bearing is not None:
        props["bearing"] = int(bearing) % 360
        props["bearing_tol"] = 45
    if osm_way is not None:
        props["way"] = {"osm_way": int(osm_way), "direction": way_dir}
    if ends_at is not None:
        props["ends_at"] = ends_at
    if section is not None:
        props["section"] = section
    if last_verified:
        props["last_verified"] = last_verified
    return {
        "type": "Feature",
        "geometry": {"type": "Point", "coordinates": [round(lon, 6), round(lat, 6)]},
        "properties": props,
    }


def _compute_file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def extract_and_build_packs(
    pbf_path: Path,
    province_queries: Sequence[str],
    output_dir: Path,
    buffer_m: float = DEFAULT_BUFFER_M,
    write_sqlite: bool = False,
) -> List[Dict[str, Any]]:
    """Trích xuất gói dữ liệu tỉnh từ PBF, validate schema và ghi manifest/checksum."""
    if not pbf_path.exists():
        raise FileNotFoundError(f"Không tìm thấy PBF: {pbf_path}")

    provinces_all = list_provinces(pbf_path)
    selected = [resolve_province(provinces_all, q) for q in province_queries]
    geom_map = build_province_geometries(pbf_path, selected, buffer_m=buffer_m)
    prep_map = {iso: prep(g) for iso, (g, _) in geom_map.items()}
    bounds_map = {iso: b for iso, (_, b) in geom_map.items()}

    # Đọc replication timestamp từ header PBF để đảm bảo khả năng lặp lại
    reader = osmium.io.Reader(str(pbf_path))
    try:
        osm_ts = reader.header().get("osmosis_replication_timestamp") or datetime.fromtimestamp(
            pbf_path.stat().st_mtime, tz=timezone.utc
        ).strftime("%Y-%m-%dT%H:%M:%SZ")
    finally:
        reader.close()

    # Thu thập relation enforcement & turn restriction
    enf_devices: Dict[int, Dict[str, Any]] = {}
    turn_restrictions: Dict[int, Dict[str, Any]] = {}  # via_node_id -> info
    for r in (
        osmium.FileProcessor(str(pbf_path))
        .with_filter(osmium.filter.EntityFilter(osmium.osm.RELATION))
        .with_filter(osmium.filter.TagFilter(("type", "enforcement"), ("type", "restriction")))
    ):
        rtype = r.tags.get("type")
        if rtype == "enforcement":
            enf_kind = (r.tags.get("enforcement") or "").strip().lower()
            if enf_kind not in ("", "maxspeed", "average_speed", "traffic_signals"):
                continue
            dev_nid = None
            from_wid = None
            for m in r.members:
                if m.type == "n" and m.role == "device":
                    dev_nid = m.ref
                elif m.type == "w" and m.role == "from":
                    from_wid = m.ref
            if dev_nid is None:
                continue
            enf_devices[dev_nid] = {
                "rel_id": r.id,
                "kind": "average_speed_camera" if enf_kind == "average_speed" else "speed_camera",
                "value": parse_speed_kmh(r.tags.get("maxspeed")),
                "from_way": from_wid,
                "bearing": parse_direction_bearing(r.tags),
                "ts": r.timestamp.astimezone(timezone.utc).date().isoformat() if r.timestamp else None,
            }
        elif rtype == "restriction":
            restr_val = (r.tags.get("restriction") or r.tags.get("restriction:motorcar") or "").strip().lower()
            if not any(k in restr_val for k in ("no_left_turn", "no_right_turn", "no_u_turn")):
                continue
            via_nid = None
            from_wid = None
            for m in r.members:
                if m.type == "n" and m.role == "via":
                    via_nid = m.ref
                elif m.type == "w" and m.role == "from":
                    from_wid = m.ref
            if via_nid is None:
                continue
            turn_restrictions[via_nid] = {
                "rel_id": r.id,
                "kind": "no_u_turn" if "no_u_turn" in restr_val else "no_turn",
                "qcvn_code": "P.124a" if "no_u_turn" in restr_val else ("P.123a" if "left" in restr_val else "P.123b"),
                "from_way": from_wid,
                "ts": r.timestamp.astimezone(timezone.utc).date().isoformat() if r.timestamp else None,
            }

    prov_signs: Dict[str, List[Dict[str, Any]]] = {p["iso"]: [] for p in selected}
    prov_roads: Dict[str, List[Dict[str, Any]]] = {p["iso"]: [] for p in selected}
    node_to_provs: Dict[int, List[str]] = {}
    emitted_sign_ids: Dict[str, Set[str]] = {p["iso"]: set() for p in selected}

    def matching_provs(lon: float, lat: float) -> List[str]:
        hits: List[str] = []
        pt: Optional[Point] = None
        for iso, (minx, miny, maxx, maxy) in bounds_map.items():
            if minx <= lon <= maxx and miny <= lat <= maxy:
                if pt is None:
                    pt = Point(lon, lat)
                if prep_map[iso].intersects(pt):
                    hits.append(iso)
        return hits

    # Quét node có tag liên quan
    for n in (
        osmium.FileProcessor(str(pbf_path))
        .with_filter(osmium.filter.EntityFilter(osmium.osm.NODE))
        .with_filter(osmium.filter.EmptyTagFilter())
        .with_filter(osmium.filter.KeyFilter(*SIGN_NODE_KEYS))
    ):
        if not n.location.valid():
            continue
        lon, lat = n.location.lon, n.location.lat
        if not in_vietnam_bounds(lon, lat):
            continue
        hits = matching_provs(lon, lat)
        if not hits:
            continue

        tags = n.tags
        ts = n.timestamp.astimezone(timezone.utc).date().isoformat() if n.timestamp else None
        bearing = parse_direction_bearing(tags)
        feats: List[Dict[str, Any]] = []

        if tags.get("highway") == "speed_camera":
            spd = parse_speed_kmh(tags.get("maxspeed"))
            f = make_sign_feature(
                fid=f"osm:node/{n.id}",
                lon=lon,
                lat=lat,
                kind="speed_camera",
                value=float(spd) if spd else None,
                unit="km/h" if spd else None,
                bearing=bearing,
                ends_at="none",
                last_verified=ts,
            )
            if f:
                feats.append(f)

        if tags.get("barrier") == "toll_booth":
            f = make_sign_feature(
                fid=f"osm:node/{n.id}-toll",
                lon=lon,
                lat=lat,
                kind="toll",
                bearing=bearing,
                ends_at="none",
                last_verified=ts,
            )
            if f:
                feats.append(f)

        if tags.get("highway") in ("rest_area", "services"):
            f = make_sign_feature(
                fid=f"osm:node/{n.id}-rest",
                lon=lon,
                lat=lat,
                kind="rest_area",
                qcvn_code="I.431",
                bearing=bearing,
                ends_at="none",
                last_verified=ts,
            )
            if f:
                feats.append(f)

        mapped = map_traffic_sign_node(tags)
        if mapped:
            kind, qcode, val, unit, ends_at = mapped
            f = make_sign_feature(
                fid=f"osm:node/{n.id}-sign",
                lon=lon,
                lat=lat,
                kind=kind,
                qcvn_code=qcode,
                value=val,
                unit=unit,
                bearing=bearing,
                ends_at=ends_at,
                last_verified=ts,
            )
            if f:
                feats.append(f)

        if tags.get("maxweight") and not mapped:
            wt = parse_weight_tonnes(tags.get("maxweight"))
            if wt is not None:
                f = make_sign_feature(
                    fid=f"osm:node/{n.id}-wt",
                    lon=lon,
                    lat=lat,
                    kind="weight_limit",
                    qcvn_code="P.115",
                    value=wt,
                    unit="t",
                    bearing=bearing,
                    ends_at="none",
                    last_verified=ts,
                )
                if f:
                    feats.append(f)

        for iso in hits:
            for f in feats:
                fid = f["properties"]["id"]
                if fid not in emitted_sign_ids[iso]:
                    emitted_sign_ids[iso].add(fid)
                    prov_signs[iso].append(f)

    # Bổ sung node từ Relation:enforcement & Relation:restriction (dùng IdFilter chính xác)
    special_nids = set(enf_devices.keys()) | set(turn_restrictions.keys())
    if special_nids:
        for n in (
            osmium.FileProcessor(str(pbf_path))
            .with_filter(osmium.filter.EntityFilter(osmium.osm.NODE))
            .with_filter(osmium.filter.IdFilter(special_nids))
        ):
            if not n.location.valid():
                continue
            lon, lat = n.location.lon, n.location.lat
            if not in_vietnam_bounds(lon, lat):
                continue
            hits = matching_provs(lon, lat)
            if not hits:
                continue
            if n.id in enf_devices:
                info = enf_devices[n.id]
                sec = (
                    {"section_id": f"osm-rel-{info['rel_id']}", "role": "start"}
                    if info["kind"] == "average_speed_camera"
                    else None
                )
                f = make_sign_feature(
                    fid=f"osm:relation/{info['rel_id']}-enf",
                    lon=lon,
                    lat=lat,
                    kind=info["kind"],
                    value=float(info["value"]) if info["value"] else None,
                    unit="km/h" if info["value"] else None,
                    bearing=info["bearing"],
                    osm_way=info["from_way"],
                    way_dir="forward",
                    ends_at="end_sign" if info["kind"] == "average_speed_camera" else "none",
                    section=sec,
                    last_verified=info["ts"],
                )
                if f:
                    for iso in hits:
                        fid = f["properties"]["id"]
                        if fid not in emitted_sign_ids[iso]:
                            emitted_sign_ids[iso].add(fid)
                            prov_signs[iso].append(f)
            if n.id in turn_restrictions:
                info = turn_restrictions[n.id]
                f = make_sign_feature(
                    fid=f"osm:relation/{info['rel_id']}-turn",
                    lon=lon,
                    lat=lat,
                    kind=info["kind"],
                    qcvn_code=info["qcvn_code"],
                    osm_way=info["from_way"],
                    way_dir="forward",
                    ends_at="none",
                    last_verified=info["ts"],
                )
                if f:
                    for iso in hits:
                        fid = f["properties"]["id"]
                        if fid not in emitted_sign_ids[iso]:
                            emitted_sign_ids[iso].add(fid)
                            prov_signs[iso].append(f)

    # Quét các way đường bộ & biển/giới hạn gắn trên way
    wf = osmium.filter.TagFilter(
        *[("highway", h) for h in sorted(ROAD_HIGHWAYS)],
        ("highway", "rest_area"),
        ("highway", "services"),
    )
    for w in (
        osmium.FileProcessor(str(pbf_path))
        .with_locations()
        .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
        .with_filter(wf)
    ):
        pts = [(nd.location.lon, nd.location.lat) for nd in w.nodes if nd.location.valid()]
        if len(pts) < 2:
            continue
        lons = [pt[0] for pt in pts]
        lats = [pt[1] for pt in pts]
        w_minx, w_maxx = min(lons), max(lons)
        w_miny, w_maxy = min(lats), max(lats)

        line_hits: List[str] = []
        line_geom: Optional[LineString] = None
        for iso, (pminx, pminy, pmaxx, pmaxy) in bounds_map.items():
            if w_maxx < pminx or w_minx > pmaxx or w_maxy < pminy or w_miny > pmaxy:
                continue
            if line_geom is None:
                line_geom = LineString(pts)
            if prep_map[iso].intersects(line_geom):
                line_hits.append(iso)

        if not line_hits:
            continue

        hw = w.tags.get("highway")
        ts = w.timestamp.astimezone(timezone.utc).date().isoformat() if w.timestamp else None

        if hw in ("rest_area", "services"):
            cx = sum(lons) / len(lons)
            cy = sum(lats) / len(lats)
            f = make_sign_feature(
                fid=f"osm:way/{w.id}-rest",
                lon=cx,
                lat=cy,
                kind="rest_area",
                qcvn_code="I.431",
                osm_way=w.id,
                way_dir="both",
                ends_at="none",
                last_verified=ts,
            )
            if f:
                for iso in line_hits:
                    fid = f["properties"]["id"]
                    if fid not in emitted_sign_ids[iso]:
                        emitted_sign_ids[iso].add(fid)
                        prov_signs[iso].append(f)
            continue

        # Ghi road segment cho map matching (Issue #6)
        maxspd = parse_speed_kmh(w.tags.get("maxspeed"))
        maxspd_fwd = parse_speed_kmh(w.tags.get("maxspeed:forward"))
        maxspd_bwd = parse_speed_kmh(w.tags.get("maxspeed:backward"))
        lanes_raw = (w.tags.get("lanes") or "").strip()
        lanes_val = int(lanes_raw) if lanes_raw.isdigit() else None
        oneway_val = (w.tags.get("oneway") or "").strip().lower()
        oneway_flag = (hw == "motorway") or (oneway_val in ("yes", "1", "-1"))
        layer_raw = (w.tags.get("layer") or "0").strip()
        try:
            layer_val = max(-5, min(5, int(layer_raw)))
        except ValueError:
            layer_val = 0
        bridge_flag = (w.tags.get("bridge") or "").strip().lower() not in ("", "no", "false", "0")
        tunnel_flag = (w.tags.get("tunnel") or "").strip().lower() not in ("", "no", "false", "0")

        def _parse_lane_speeds(tag_val: Optional[str]) -> Optional[List[Optional[int]]]:
            if not tag_val:
                return None
            parts = [parse_speed_kmh(p) if p.strip() not in ("", "none") else None for p in tag_val.split("|")]
            return parts if any(x is not None for x in parts) else None

        maxspd_lanes = _parse_lane_speeds(w.tags.get("maxspeed:lanes"))
        maxspd_lanes_fwd = _parse_lane_speeds(w.tags.get("maxspeed:lanes:forward"))
        maxspd_lanes_bwd = _parse_lane_speeds(w.tags.get("maxspeed:lanes:backward"))

        road_feat = {
            "type": "Feature",
            "geometry": {
                "type": "LineString",
                "coordinates": [[round(x, 6), round(y, 6)] for x, y in pts],
            },
            "properties": {
                "osm_way": w.id,
                "highway": hw,
                "oneway": oneway_flag,
                "oneway_raw": oneway_val or None,
                "lanes": lanes_val,
                "layer": layer_val,
                "bridge": bridge_flag,
                "tunnel": tunnel_flag,
                "maxspeed": maxspd,
                "maxspeed_forward": maxspd_fwd,
                "maxspeed_backward": maxspd_bwd,
                "maxspeed_lanes": maxspd_lanes,
                "maxspeed_lanes_forward": maxspd_lanes_fwd,
                "maxspeed_lanes_backward": maxspd_lanes_bwd,
                "overtaking": w.tags.get("overtaking"),
                "ref": w.tags.get("ref"),
                "name": w.tags.get("name"),
            },
        }
        for iso in line_hits:
            prov_roads[iso].append(road_feat)

        # Trích xuất way-level maxspeed & maxweight sang sign-feature chuẩn schema
        way_signs: List[Dict[str, Any]] = []
        if maxspd is not None:
            br = bearing_deg(pts[0][0], pts[0][1], pts[1][0], pts[1][1])
            f = make_sign_feature(
                fid=f"osm:way/{w.id}-spd",
                lon=pts[0][0],
                lat=pts[0][1],
                kind="speed_limit",
                qcvn_code="P.127",
                value=float(maxspd),
                unit="km/h",
                bearing=br,
                osm_way=w.id,
                way_dir="forward" if oneway_flag else "both",
                ends_at="next_intersection",
                last_verified=ts,
            )
            if f:
                way_signs.append(f)
        else:
            if maxspd_fwd is not None:
                br_f = bearing_deg(pts[0][0], pts[0][1], pts[1][0], pts[1][1])
                f = make_sign_feature(
                    fid=f"osm:way/{w.id}-spdf",
                    lon=pts[0][0],
                    lat=pts[0][1],
                    kind="speed_limit",
                    qcvn_code="P.127",
                    value=float(maxspd_fwd),
                    unit="km/h",
                    bearing=br_f,
                    osm_way=w.id,
                    way_dir="forward",
                    ends_at="next_intersection",
                    last_verified=ts,
                )
                if f:
                    way_signs.append(f)
            if maxspd_bwd is not None:
                br_b = bearing_deg(pts[-1][0], pts[-1][1], pts[-2][0], pts[-2][1])
                f = make_sign_feature(
                    fid=f"osm:way/{w.id}-spdb",
                    lon=pts[-1][0],
                    lat=pts[-1][1],
                    kind="speed_limit",
                    qcvn_code="P.127",
                    value=float(maxspd_bwd),
                    unit="km/h",
                    bearing=br_b,
                    osm_way=w.id,
                    way_dir="backward",
                    ends_at="next_intersection",
                    last_verified=ts,
                )
                if f:
                    way_signs.append(f)

        wt = parse_weight_tonnes(w.tags.get("maxweight"))
        if wt is not None:
            br_w = bearing_deg(pts[0][0], pts[0][1], pts[1][0], pts[1][1])
            f = make_sign_feature(
                fid=f"osm:way/{w.id}-wt",
                lon=pts[0][0],
                lat=pts[0][1],
                kind="weight_limit",
                qcvn_code="P.115",
                value=wt,
                unit="t",
                bearing=br_w,
                osm_way=w.id,
                way_dir="forward" if oneway_flag else "both",
                ends_at="none",
                last_verified=ts,
            )
            if f:
                way_signs.append(f)

        for iso in line_hits:
            for f in way_signs:
                fid = f["properties"]["id"]
                if fid not in emitted_sign_ids[iso]:
                    emitted_sign_ids[iso].add(fid)
                    prov_signs[iso].append(f)

    # Validate toàn bộ bản ghi bằng JSON Schema trước khi ghi đĩa
    sign_schema = json.loads(SIGN_SCHEMA_PATH.read_text(encoding="utf-8"))
    validator = Draft202012Validator(sign_schema, format_checker=FormatChecker())

    manifests: List[Dict[str, Any]] = []
    extracted_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    for p in selected:
        iso = p["iso"]
        pack_dir = output_dir / f"{iso.lower()}-{p['slug']}"
        pack_dir.mkdir(parents=True, exist_ok=True)

        signs_list = sorted(prov_signs[iso], key=lambda feat: feat["properties"]["id"])
        roads_list = sorted(prov_roads[iso], key=lambda feat: feat["properties"]["osm_way"])

        for idx, feat in enumerate(signs_list):
            errs = list(validator.iter_errors(feat))
            if errs:
                raise ValueError(
                    f"Lỗi schema ở {iso} bản ghi #{idx} ({feat['properties'].get('id')}): {errs[0].message}"
                )

        signs_fc = {
            "type": "FeatureCollection",
            "attribution": ATTRIBUTION_LINE,
            "features": signs_list,
        }
        roads_fc = {
            "type": "FeatureCollection",
            "attribution": ATTRIBUTION_LINE,
            "features": roads_list,
        }

        signs_raw_bytes = json.dumps(signs_fc, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        roads_raw_bytes = json.dumps(roads_fc, ensure_ascii=False, separators=(",", ":")).encode("utf-8")

        signs_gz_path = pack_dir / "signs.geojson.gz"
        roads_gz_path = pack_dir / "roads.geojson.gz"
        with gzip.GzipFile(signs_gz_path, "wb", mtime=0) as gz:
            gz.write(signs_raw_bytes)
        with gzip.GzipFile(roads_gz_path, "wb", mtime=0) as gz:
            gz.write(roads_raw_bytes)

        attr_path = pack_dir / "ATTRIBUTION.txt"
        attr_path.write_text(ATTRIBUTION_TEXT, encoding="utf-8")

        files_meta: List[Dict[str, Any]] = [
            {
                "name": "signs.geojson.gz",
                "bytes": signs_gz_path.stat().st_size,
                "raw_bytes": len(signs_raw_bytes),
                "sha256": _compute_file_sha256(signs_gz_path),
            },
            {
                "name": "roads.geojson.gz",
                "bytes": roads_gz_path.stat().st_size,
                "raw_bytes": len(roads_raw_bytes),
                "sha256": _compute_file_sha256(roads_gz_path),
            },
            {
                "name": "ATTRIBUTION.txt",
                "bytes": attr_path.stat().st_size,
                "sha256": _compute_file_sha256(attr_path),
            },
        ]

        if write_sqlite:
            sqlite_path = pack_dir / "pack.sqlite"
            if sqlite_path.exists():
                sqlite_path.unlink()
            con = sqlite3.connect(str(sqlite_path))
            con.execute(
                """
                CREATE TABLE signs (
                    id TEXT PRIMARY KEY,
                    kind TEXT NOT NULL,
                    lon REAL NOT NULL,
                    lat REAL NOT NULL,
                    qcvn_code TEXT,
                    value REAL,
                    bearing INTEGER,
                    osm_way INTEGER,
                    properties_json TEXT NOT NULL
                );
                """
            )
            con.execute(
                """
                CREATE TABLE roads (
                    osm_way INTEGER PRIMARY KEY,
                    highway TEXT NOT NULL,
                    oneway INTEGER NOT NULL,
                    lanes INTEGER,
                    maxspeed INTEGER,
                    geometry_json TEXT NOT NULL,
                    properties_json TEXT NOT NULL
                );
                """
            )
            con.executemany(
                "INSERT INTO signs VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    (
                        f["properties"]["id"],
                        f["properties"]["kind"],
                        f["geometry"]["coordinates"][0],
                        f["geometry"]["coordinates"][1],
                        f["properties"].get("qcvn_code"),
                        f["properties"].get("value"),
                        f["properties"].get("bearing"),
                        (f["properties"].get("way") or {}).get("osm_way"),
                        json.dumps(f["properties"], ensure_ascii=False, separators=(",", ":")),
                    )
                    for f in signs_list
                ],
            )
            con.executemany(
                "INSERT INTO roads VALUES (?, ?, ?, ?, ?, ?, ?)",
                [
                    (
                        r["properties"]["osm_way"],
                        r["properties"]["highway"],
                        1 if r["properties"]["oneway"] else 0,
                        r["properties"]["lanes"],
                        r["properties"]["maxspeed"],
                        json.dumps(r["geometry"]["coordinates"], separators=(",", ":")),
                        json.dumps(r["properties"], ensure_ascii=False, separators=(",", ":")),
                    )
                    for r in roads_list
                ],
            )
            con.execute("CREATE INDEX idx_signs_kind ON signs(kind)")
            con.execute("CREATE INDEX idx_signs_coords ON signs(lon, lat)")
            con.commit()
            con.close()
            files_meta.append(
                {
                    "name": "pack.sqlite",
                    "bytes": sqlite_path.stat().st_size,
                    "sha256": _compute_file_sha256(sqlite_path),
                }
            )

        counts_by_kind = dict(sorted(Counter(f["properties"]["kind"] for f in signs_list).items()))
        minx, miny, maxx, maxy = bounds_map[iso]
        manifest = {
            "pack_version": PACK_VERSION,
            "schema_version": SCHEMA_VERSION,
            "province_iso": iso,
            "province_name": p["name"],
            "province_slug": p["slug"],
            "extracted_at": extracted_at,
            "osm_timestamp": osm_ts,
            "border_buffer_m": buffer_m,
            "bbox": [round(minx, 6), round(miny, 6), round(maxx, 6), round(maxy, 6)],
            "sign_count": len(signs_list),
            "road_count": len(roads_list),
            "counts_by_kind": counts_by_kind,
            "license": "ODbL-1.0",
            "attribution": ATTRIBUTION_LINE,
            "files": files_meta,
        }
        (pack_dir / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        manifests.append(manifest)

    return manifests


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Đóng gói dữ liệu biển báo & đường bộ theo từng tỉnh từ OSM PBF.")
    parser.add_argument("--pbf", type=Path, default=DEFAULT_PBF_PATH, help="Đường dẫn tới vietnam-latest.osm.pbf")
    parser.add_argument("--list-provinces", action="store_true", help="Liệt kê toàn bộ 34 tỉnh/thành trong PBF và thoát")
    parser.add_argument("--province", nargs="+", help="Mã ISO (VN-SG...) hoặc tên/slug tỉnh cần đóng gói")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR, help="Thư mục xuất gói tỉnh")
    parser.add_argument("--buffer-m", type=float, default=DEFAULT_BUFFER_M, help="Độ rộng vùng đệm biên giới (mét, mặc định 500)")
    parser.add_argument("--sqlite", action="store_true", help="Xuất thêm pack.sqlite để so sánh dung lượng")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    if not args.pbf.exists():
        print(f"Lỗi: Không tìm thấy PBF tại {args.pbf}", file=sys.stderr)
        return 1

    if args.list_provinces:
        provs = list_provinces(args.pbf)
        print(f"Tìm thấy {len(provs)} tỉnh/thành (admin_level=4, ISO VN-*):")
        for p in provs:
            print(f"  {p['iso']:7s} | {p['name']} ({p['slug']})")
        return 0

    if not args.province:
        parser.error("Cần chỉ định --province <tên/mã ISO> hoặc --list-provinces.")

    manifests = extract_and_build_packs(
        pbf_path=args.pbf,
        province_queries=args.province,
        output_dir=args.output_dir,
        buffer_m=args.buffer_m,
        write_sqlite=args.sqlite,
    )
    for m in manifests:
        print(
            f"[{m['province_iso']} - {m['province_name']}] "
            f"signs={m['sign_count']}, roads={m['road_count']}, "
            + ", ".join(f"{f['name']}={f['bytes']/1024:.1f} KiB" for f in m["files"])
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
