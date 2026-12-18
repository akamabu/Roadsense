#!/usr/bin/env python3
"""Đo độ phủ dữ liệu tốc độ, làn đường, biển báo và camera của OpenStreetMap Việt Nam."""

from __future__ import annotations

import argparse
import csv
import math
import re
import sys
import urllib.request
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Set, Tuple

import duckdb
import osmium

DEFAULT_PBF_URL = "https://download.geofabrik.de/asia/vietnam/vietnam-latest.osm.pbf"
DEFAULT_PBF_PATH = Path("data-pipeline/osm-completeness/.cache/vietnam-latest.osm.pbf")
DEFAULT_OUTPUT_DIR = Path("data-pipeline/osm-completeness/reports")
DEFAULT_RADIUS_M = 25.0
DEFAULT_TOP_ROUTES = 30

# Mốc tham khảo thực tế (cần rà soát định kỳ):
# - Cao tốc (~3.000 km đầu 2026): VietnamPlus
# - Quốc lộ (172 tuyến, ~29.800 km): VietNamNet
BASELINE_MOTORWAY_KM = 3000.0
BASELINE_MOTORWAY_SOURCE = (
    "https://www.vietnamplus.vn/tu-ky-tich-3000km-cao-toc-den-be-phong-hien-thuc-hoa-5000km-cao-toc-post1090504.vnp"
)
BASELINE_NATIONAL_HIGHWAY_ROUTES = 172
BASELINE_NATIONAL_HIGHWAY_KM = 29800.0
BASELINE_NATIONAL_HIGHWAY_SOURCE = (
    "https://vietnamnet.vn/cong-bo-mang-luoi-duong-bo-quoc-gia-co-9000-km-duong-cao-toc-775085.html"
)

# Trên OSM Việt Nam, Quốc lộ 1A chủ yếu được gắn ref=QL.1 (bên cạnh một số đoạn QL.1A)
KEY_ROUTES = ["CT.01", "QL.1", "QL.1A", "QL.5", "QL.51"]

SIGN_TAG_KEYS = ("traffic_sign", "traffic_sign:forward", "traffic_sign:backward", "traffic_sign:2")

EARTH_RADIUS_M = 6371000.0
GRID_CELL_DEG = 0.001  # ~111 m theo vĩ độ

_RE_REF_SPLIT = re.compile(r"[;,/]+")
_RE_QL = re.compile(r"^(?:QL|QUOC\s*LO|QUỐC\s*LỘ)[.\s\-]*0*([0-9]+[A-Z]?)$", re.IGNORECASE)
_RE_CT = re.compile(r"^(?:CT|ĐCT|DCT)[.\s\-]*([0-9]+[A-Z]?)$", re.IGNORECASE)

_RE_R420 = re.compile(r"(?:^|[^A-Z0-9])(?:VN:)?R\.?420(?![0-9])", re.IGNORECASE)
_RE_R421 = re.compile(r"(?:^|[^A-Z0-9])(?:VN:)?R\.?421(?![0-9])", re.IGNORECASE)
_RE_P125 = re.compile(r"(?:^|[^A-Z0-9])(?:VN:)?P\.?125(?![0-9])", re.IGNORECASE)
_RE_P126 = re.compile(r"(?:^|[^A-Z0-9])(?:VN:)?P\.?126(?![0-9])", re.IGNORECASE)
_RE_P127 = re.compile(r"(?:^|[^A-Z0-9])(?:VN:)?P\.?127[A-C]?(?![0-9])", re.IGNORECASE)
_RE_SIGN_MAXSPEED_GENERIC = re.compile(r"(?:^|[;,\s])(?:VN:)?maxspeed(?![A-Z0-9_])", re.IGNORECASE)
_RE_SIGN_CITY_LIMIT = re.compile(r"(?:^|[;,\s])(?:VN:)?city_limit(?![A-Z0-9_])", re.IGNORECASE)


def normalize_route_refs(raw_ref: Optional[str]) -> List[str]:
    """Chuẩn hóa danh sách mã tuyến trong thẻ ref thành QL.<num> hoặc CT.<2-digit>."""
    if not raw_ref:
        return []
    seen: Set[str] = set()
    normalized: List[str] = []
    for token in _RE_REF_SPLIT.split(raw_ref):
        cleaned = re.sub(r"\s+", " ", token.strip())
        if not cleaned:
            continue
        code: Optional[str] = None
        m_ql = _RE_QL.match(cleaned)
        if m_ql:
            suffix = m_ql.group(1).upper()
            code = f"QL.{suffix}"
        else:
            m_ct = _RE_CT.match(cleaned)
            if m_ct:
                raw_suffix = m_ct.group(1).upper()
                m_digits = re.match(r"^0*([0-9]+)([A-Z]?)$", raw_suffix)
                if m_digits:
                    num_part = m_digits.group(1)
                    letter_part = m_digits.group(2)
                    padded = num_part.zfill(2) if len(num_part) == 1 else num_part
                    code = f"CT.{padded}{letter_part}"
        if code and code not in seen:
            seen.add(code)
            normalized.append(code)
    return normalized


def parse_traffic_sign_flags(values: Sequence[str]) -> Dict[str, bool]:
    """Phân tích các mã biển quan trọng từ danh sách giá trị traffic_sign*."""
    joined = ";".join(v for v in values if v)
    return {
        "has_traffic_sign": bool(joined.strip()),
        "is_r420": bool(_RE_R420.search(joined)),
        "is_r421": bool(_RE_R421.search(joined)),
        "is_p125": bool(_RE_P125.search(joined)),
        "is_p126": bool(_RE_P126.search(joined)),
        "is_p127": bool(_RE_P127.search(joined)),
        "is_generic_maxspeed": bool(_RE_SIGN_MAXSPEED_GENERIC.search(joined)),
        "is_city_limit": bool(_RE_SIGN_CITY_LIMIT.search(joined)),
    }


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Tính khoảng cách trắc địa (mét) giữa hai tọa độ WGS84."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    return 2.0 * EARTH_RADIUS_M * math.asin(min(1.0, math.sqrt(a)))


def point_to_segment_distance_m(
    plat: float,
    plon: float,
    alat: float,
    alon: float,
    blat: float,
    blon: float,
) -> float:
    """Khoảng cách xấp xỉ phẳng cục bộ (mét) từ điểm P tới đoạn thẳng AB."""
    ref_lat = math.radians((alat + blat + plat) / 3.0)
    cos_lat = math.cos(ref_lat)
    m_per_deg_lat = (math.pi / 180.0) * EARTH_RADIUS_M
    m_per_deg_lon = m_per_deg_lat * cos_lat

    ax = 0.0
    ay = 0.0
    bx = (blon - alon) * m_per_deg_lon
    by = (blat - alat) * m_per_deg_lat
    px = (plon - alon) * m_per_deg_lon
    py = (plat - alat) * m_per_deg_lat

    dx = bx - ax
    dy = by - ay
    seg_len_sq = dx * dx + dy * dy
    if seg_len_sq <= 1e-12:
        return math.hypot(px, py)
    t = max(0.0, min(1.0, (px * dx + py * dy) / seg_len_sq))
    proj_x = ax + t * dx
    proj_y = ay + t * dy
    return math.hypot(px - proj_x, py - proj_y)


@dataclass
class SignCameraNode:
    node_id: int
    lat: Optional[float]
    lon: Optional[float]
    last_edited: Optional[str]
    has_traffic_sign: bool
    is_r420: bool
    is_r421: bool
    is_p125: bool
    is_p126: bool
    is_p127: bool
    is_generic_maxspeed: bool
    is_city_limit: bool
    is_speed_camera: bool
    is_enforcement_device: bool
    raw_sign_tokens: List[str] = field(default_factory=list)


@dataclass
class WayRecord:
    way_id: int
    category: str  # 'motorway' | 'national_highway'
    highway: str
    route_refs: List[str]
    length_km: float
    est_centerline_km: float
    has_maxspeed: bool
    has_lanes: bool
    has_oneway: bool
    last_edited: Optional[str]


def _cell_key(lat: float, lon: float) -> Tuple[int, int]:
    return (math.floor(lat / GRID_CELL_DEG), math.floor(lon / GRID_CELL_DEG))


def extract_relations(pbf_path: Path) -> Tuple[Dict[int, Set[str]], int, Counter[str], Set[int]]:
    """Lượt 1 (C++ EntityFilter RELATION): lấy relation tuyến đường và relation enforcement."""
    relation_way_refs: Dict[int, Set[str]] = defaultdict(set)
    enforcement_counts: Counter[str] = Counter()
    enforcement_total = 0
    enforcement_device_ids: Set[int] = set()

    fp = (
        osmium.FileProcessor(str(pbf_path))
        .with_filter(osmium.filter.EntityFilter(osmium.osm.RELATION))
        .with_filter(osmium.filter.KeyFilter("type"))
    )
    for r in fp:
        rel_type = r.tags.get("type")
        if rel_type == "route" and r.tags.get("route") == "road":
            refs = normalize_route_refs(r.tags.get("ref"))
            if refs:
                for member in r.members:
                    if member.type == "w":
                        relation_way_refs[member.ref].update(refs)
        elif rel_type == "enforcement":
            enforcement_total += 1
            enf_kind = (r.tags.get("enforcement") or "(chưa gắn giá trị)").strip()
            enforcement_counts[enf_kind] += 1
            for member in r.members:
                if member.type == "n" and member.role == "device":
                    enforcement_device_ids.add(member.ref)

    return relation_way_refs, enforcement_total, enforcement_counts, enforcement_device_ids


def _build_sign_camera_node(n: osmium.osm.Node, enforcement_device_ids: Set[int]) -> Optional[SignCameraNode]:
    tags = n.tags
    sign_vals = [tags.get(k) for k in SIGN_TAG_KEYS if tags.get(k)]
    is_cam = tags.get("highway") == "speed_camera"
    is_enf_dev = n.id in enforcement_device_ids

    if not sign_vals and not is_cam and not is_enf_dev:
        return None

    flags = parse_traffic_sign_flags(sign_vals)
    tokens: List[str] = []
    for v in sign_vals:
        for part in re.split(r"[;,]+", v):
            tok = part.strip()
            if tok:
                tokens.append(tok)

    lat = n.location.lat if n.location.valid() else None
    lon = n.location.lon if n.location.valid() else None
    ts = n.timestamp.astimezone(timezone.utc).date().isoformat() if n.timestamp else None

    return SignCameraNode(
        node_id=n.id,
        lat=lat,
        lon=lon,
        last_edited=ts,
        has_traffic_sign=flags["has_traffic_sign"],
        is_r420=flags["is_r420"],
        is_r421=flags["is_r421"],
        is_p125=flags["is_p125"],
        is_p126=flags["is_p126"],
        is_p127=flags["is_p127"],
        is_generic_maxspeed=flags["is_generic_maxspeed"],
        is_city_limit=flags["is_city_limit"],
        is_speed_camera=is_cam,
        is_enforcement_device=is_enf_dev,
        raw_sign_tokens=tokens,
    )


def extract_candidate_nodes(pbf_path: Path, enforcement_device_ids: Set[int]) -> Dict[int, SignCameraNode]:
    """Lượt 2 (C++ EntityFilter NODE): lọc nút có traffic_sign*, highway=speed_camera và enforcement device."""
    candidate_nodes: Dict[int, SignCameraNode] = {}

    # Các nút có gắn biển báo hoặc thẻ highway (trong đó có highway=speed_camera)
    fp_tags = (
        osmium.FileProcessor(str(pbf_path))
        .with_filter(osmium.filter.EntityFilter(osmium.osm.NODE))
        .with_filter(osmium.filter.EmptyTagFilter())
        .with_filter(osmium.filter.KeyFilter(*SIGN_TAG_KEYS, "highway"))
    )
    for n in fp_tags:
        rec = _build_sign_camera_node(n, enforcement_device_ids)
        if rec is not None:
            candidate_nodes[rec.node_id] = rec

    # Bổ sung nếu có device của Relation:enforcement không mang thẻ highway/traffic_sign
    missing_enf_ids = enforcement_device_ids - set(candidate_nodes.keys())
    if missing_enf_ids:
        fp_enf = (
            osmium.FileProcessor(str(pbf_path))
            .with_filter(osmium.filter.EntityFilter(osmium.osm.NODE))
            .with_filter(osmium.filter.IdFilter(missing_enf_ids))
        )
        for n in fp_enf:
            rec = _build_sign_camera_node(n, enforcement_device_ids)
            if rec is not None:
                candidate_nodes[rec.node_id] = rec

    return candidate_nodes


def extract_ways_and_match_nodes(
    pbf_path: Path,
    relation_way_refs: Dict[int, Set[str]],
    candidate_nodes: Dict[int, SignCameraNode],
    sign_radius_m: float = DEFAULT_RADIUS_M,
) -> Tuple[List[WayRecord], Dict[int, Set[Tuple[str, str]]]]:
    """Lượt 3 (C++ TagFilter + locations): lấy way motorway/trunk/primary và gán nút biển/camera."""
    ways: List[WayRecord] = []
    segments: List[Tuple[float, float, float, float, int, str, Tuple[str, ...]]] = []
    grid: Dict[Tuple[int, int], List[int]] = defaultdict(list)
    matched_node_routes: Dict[int, Set[Tuple[str, str]]] = defaultdict(set)

    tf = osmium.filter.TagFilter(
        ("highway", "motorway"),
        ("highway", "trunk"),
        ("highway", "primary"),
    )
    fp = (
        osmium.FileProcessor(str(pbf_path))
        .with_locations()
        .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
        .with_filter(tf)
    )
    for w in fp:
        highway = w.tags.get("highway")
        way_refs = set(normalize_route_refs(w.tags.get("ref")))
        rel_refs = relation_way_refs.get(w.id, set())
        all_refs = sorted(way_refs | rel_refs)

        if highway == "motorway":
            category = "motorway"
            route_refs = all_refs if all_refs else ["CT.(chưa gắn ref)"]
        else:
            if not all_refs:
                continue
            category = "national_highway"
            route_refs = all_refs

        coords: List[Tuple[int, float, float]] = []
        for nd in w.nodes:
            if nd.location.valid():
                coords.append((nd.ref, nd.location.lat, nd.location.lon))

        if len(coords) < 2:
            continue

        total_m = 0.0
        route_tuple = tuple(route_refs)
        for i in range(len(coords) - 1):
            _, alat, alon = coords[i]
            _, blat, blon = coords[i + 1]
            total_m += haversine_m(alat, alon, blat, blon)
            seg_idx = len(segments)
            segments.append((alat, alon, blat, blon, w.id, category, route_tuple))
            c1 = _cell_key(alat, alon)
            c2 = _cell_key(blat, blon)
            for rr in range(min(c1[0], c2[0]), max(c1[0], c2[0]) + 1):
                for cc in range(min(c1[1], c2[1]), max(c1[1], c2[1]) + 1):
                    grid[(rr, cc)].append(seg_idx)

        length_km = total_m / 1000.0
        oneway_val = (w.tags.get("oneway") or "").strip().lower()
        has_oneway = bool(oneway_val)
        is_oneway_effective = (highway == "motorway") or (oneway_val in ("yes", "-1", "1"))
        est_centerline_km = length_km / 2.0 if is_oneway_effective else length_km

        has_maxspeed = any(
            bool((w.tags.get(k) or "").strip())
            for k in ("maxspeed", "maxspeed:forward", "maxspeed:backward")
        )
        has_lanes = any(
            bool((w.tags.get(k) or "").strip())
            for k in ("lanes", "lanes:forward", "lanes:backward")
        )
        last_edited = w.timestamp.astimezone(timezone.utc).date().isoformat() if w.timestamp else None

        ways.append(
            WayRecord(
                way_id=w.id,
                category=category,
                highway=highway,
                route_refs=route_refs,
                length_km=length_km,
                est_centerline_km=est_centerline_km,
                has_maxspeed=has_maxspeed,
                has_lanes=has_lanes,
                has_oneway=has_oneway,
                last_edited=last_edited,
            )
        )

        # Khớp nút nằm trực tiếp trên way
        for nid, _, _ in coords:
            if nid in candidate_nodes:
                for ref in route_refs:
                    matched_node_routes[nid].add((ref, category))

    # Gán thêm nút nằm cạnh đường trong bán kính sign_radius_m
    if sign_radius_m > 0:
        for nid, node in candidate_nodes.items():
            if node.lat is None or node.lon is None:
                continue
            cr, cc = _cell_key(node.lat, node.lon)
            checked_segs: Set[int] = set()
            best_dist = sign_radius_m + 1.0
            best_matches: Optional[Tuple[str, Tuple[str, ...]]] = None
            for dr in (-1, 0, 1):
                for dc in (-1, 0, 1):
                    for seg_idx in grid.get((cr + dr, cc + dc), ()):
                        if seg_idx in checked_segs:
                            continue
                        checked_segs.add(seg_idx)
                        alat, alon, blat, blon, _, category, route_tuple = segments[seg_idx]
                        d = point_to_segment_distance_m(node.lat, node.lon, alat, alon, blat, blon)
                        if d <= sign_radius_m and d < best_dist:
                            best_dist = d
                            best_matches = (category, route_tuple)
            if best_matches is not None:
                cat, rtuple = best_matches
                for ref in rtuple:
                    matched_node_routes[nid].add((ref, cat))

    return ways, matched_node_routes


def download_pbf(url: str, dest: Path, force: bool = False) -> Path:
    """Tải file PBF từ Geofabrik (hỗ trợ redirect và ghi nguyên tử qua tệp tạm)."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and not force and dest.stat().st_size > 0:
        print(f"Đang dùng file cache: {dest} ({dest.stat().st_size / (1024 * 1024):.1f} MB)", flush=True)
        return dest

    tmp = dest.with_suffix(dest.suffix + ".tmp")
    print(f"Đang tải PBF từ {url} -> {dest} ...", flush=True)
    req = urllib.request.Request(url, headers={"User-Agent": "RoadSense-OSM-Completeness/1.0"})
    with urllib.request.urlopen(req, timeout=300) as resp, open(tmp, "wb") as out:
        while True:
            chunk = resp.read(1024 * 1024)
            if not chunk:
                break
            out.write(chunk)
    tmp.replace(dest)
    print(f"Đã tải xong: {dest.stat().st_size / (1024 * 1024):.1f} MB", flush=True)
    return dest


def aggregate_with_duckdb(
    ways: Sequence[WayRecord],
    candidate_nodes: Dict[int, SignCameraNode],
    matched_node_routes: Dict[int, Set[Tuple[str, str]]],
) -> Tuple[List[Dict[str, object]], List[Dict[str, object]], Dict[str, object]]:
    """Tổng hợp số liệu bằng DuckDB in-memory đảm bảo khử trùng lặp way_id và node_id."""
    con = duckdb.connect(":memory:")
    con.execute(
        """
        CREATE TABLE ways (
            way_id BIGINT PRIMARY KEY,
            category VARCHAR,
            highway VARCHAR,
            length_km DOUBLE,
            est_centerline_km DOUBLE,
            has_maxspeed BOOLEAN,
            has_lanes BOOLEAN,
            has_oneway BOOLEAN,
            last_edited VARCHAR
        );
        CREATE TABLE way_routes (
            way_id BIGINT,
            route_ref VARCHAR,
            category VARCHAR
        );
        CREATE TABLE nodes (
            node_id BIGINT PRIMARY KEY,
            has_traffic_sign BOOLEAN,
            is_r420 BOOLEAN,
            is_r421 BOOLEAN,
            is_p125 BOOLEAN,
            is_p126 BOOLEAN,
            is_p127 BOOLEAN,
            is_generic_maxspeed BOOLEAN,
            is_city_limit BOOLEAN,
            is_speed_camera BOOLEAN,
            is_enforcement_device BOOLEAN,
            last_edited VARCHAR
        );
        CREATE TABLE node_routes (
            node_id BIGINT,
            route_ref VARCHAR,
            category VARCHAR
        );
        """
    )

    if ways:
        con.executemany(
            "INSERT INTO ways VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    w.way_id,
                    w.category,
                    w.highway,
                    w.length_km,
                    w.est_centerline_km,
                    w.has_maxspeed,
                    w.has_lanes,
                    w.has_oneway,
                    w.last_edited,
                )
                for w in ways
            ],
        )
        route_rows: List[Tuple[int, str, str]] = []
        for w in ways:
            for ref in w.route_refs:
                route_rows.append((w.way_id, ref, w.category))
        con.executemany("INSERT INTO way_routes VALUES (?, ?, ?)", route_rows)

    if candidate_nodes:
        con.executemany(
            "INSERT INTO nodes VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    n.node_id,
                    n.has_traffic_sign,
                    n.is_r420,
                    n.is_r421,
                    n.is_p125,
                    n.is_p126,
                    n.is_p127,
                    n.is_generic_maxspeed,
                    n.is_city_limit,
                    n.is_speed_camera,
                    n.is_enforcement_device,
                    n.last_edited,
                )
                for n in candidate_nodes.values()
            ],
        )

    nr_rows: List[Tuple[int, str, str]] = []
    for nid, pairs in matched_node_routes.items():
        for ref, cat in pairs:
            nr_rows.append((nid, ref, cat))
    if nr_rows:
        con.executemany("INSERT INTO node_routes VALUES (?, ?, ?)", nr_rows)

    summary_sql = """
    WITH cat_ways AS (
        SELECT
            category,
            COUNT(*) AS way_count,
            ROUND(SUM(length_km), 2) AS length_km,
            ROUND(SUM(est_centerline_km), 2) AS est_centerline_km,
            ROUND(SUM(CASE WHEN has_maxspeed THEN length_km ELSE 0 END), 2) AS maxspeed_km,
            ROUND(100.0 * SUM(CASE WHEN has_maxspeed THEN length_km ELSE 0 END) / NULLIF(SUM(length_km), 0), 2) AS maxspeed_pct,
            ROUND(SUM(CASE WHEN has_lanes THEN length_km ELSE 0 END), 2) AS lanes_km,
            ROUND(100.0 * SUM(CASE WHEN has_lanes THEN length_km ELSE 0 END) / NULLIF(SUM(length_km), 0), 2) AS lanes_pct,
            ROUND(SUM(CASE WHEN has_oneway THEN length_km ELSE 0 END), 2) AS oneway_km,
            ROUND(100.0 * SUM(CASE WHEN has_oneway THEN length_km ELSE 0 END) / NULLIF(SUM(length_km), 0), 2) AS oneway_pct,
            ROUND(SUM(CASE WHEN has_lanes AND has_oneway THEN length_km ELSE 0 END), 2) AS lanes_oneway_km,
            ROUND(100.0 * SUM(CASE WHEN has_lanes AND has_oneway THEN length_km ELSE 0 END) / NULLIF(SUM(length_km), 0), 2) AS lanes_oneway_pct,
            MAX(last_edited) AS last_edited
        FROM ways
        GROUP BY category
    ),
    cat_routes AS (
        SELECT
            category,
            COUNT(DISTINCT CASE WHEN route_ref NOT LIKE '%chưa gắn ref%' THEN route_ref END) AS distinct_routes
        FROM way_routes
        GROUP BY category
    ),
    cat_nodes AS (
        SELECT
            nr.category,
            COUNT(DISTINCT CASE WHEN n.has_traffic_sign THEN n.node_id END) AS traffic_sign_nodes,
            COUNT(DISTINCT CASE WHEN n.is_r420 THEN n.node_id END) AS r420_nodes,
            COUNT(DISTINCT CASE WHEN n.is_r421 THEN n.node_id END) AS r421_nodes,
            COUNT(DISTINCT CASE WHEN n.is_p125 THEN n.node_id END) AS p125_nodes,
            COUNT(DISTINCT CASE WHEN n.is_p127 THEN n.node_id END) AS p127_nodes,
            COUNT(DISTINCT CASE WHEN n.is_speed_camera THEN n.node_id END) AS speed_camera_nodes
        FROM (SELECT DISTINCT node_id, category FROM node_routes) nr
        JOIN nodes n ON n.node_id = nr.node_id
        GROUP BY nr.category
    )
    SELECT
        w.category,
        COALESCE(r.distinct_routes, 0) AS distinct_routes,
        w.way_count,
        w.length_km,
        w.est_centerline_km,
        w.maxspeed_km,
        COALESCE(w.maxspeed_pct, 0.0) AS maxspeed_pct,
        w.lanes_km,
        COALESCE(w.lanes_pct, 0.0) AS lanes_pct,
        w.oneway_km,
        COALESCE(w.oneway_pct, 0.0) AS oneway_pct,
        w.lanes_oneway_km,
        COALESCE(w.lanes_oneway_pct, 0.0) AS lanes_oneway_pct,
        COALESCE(cn.traffic_sign_nodes, 0) AS traffic_sign_nodes,
        COALESCE(cn.r420_nodes, 0) AS r420_nodes,
        COALESCE(cn.r421_nodes, 0) AS r421_nodes,
        COALESCE(cn.p125_nodes, 0) AS p125_nodes,
        COALESCE(cn.p127_nodes, 0) AS p127_nodes,
        COALESCE(cn.speed_camera_nodes, 0) AS speed_camera_nodes,
        w.last_edited
    FROM cat_ways w
    LEFT JOIN cat_routes r ON r.category = w.category
    LEFT JOIN cat_nodes cn ON cn.category = w.category
    ORDER BY w.category ASC;
    """
    summary_cur = con.execute(summary_sql)
    summary_cols = [d[0] for d in summary_cur.description]
    summary_rows = [dict(zip(summary_cols, row)) for row in summary_cur.fetchall()]

    routes_sql = """
    WITH route_ways AS (
        SELECT
            wr.route_ref,
            wr.category,
            COUNT(*) AS way_count,
            ROUND(SUM(w.length_km), 2) AS length_km,
            ROUND(SUM(w.est_centerline_km), 2) AS est_centerline_km,
            ROUND(SUM(CASE WHEN w.has_maxspeed THEN w.length_km ELSE 0 END), 2) AS maxspeed_km,
            ROUND(100.0 * SUM(CASE WHEN w.has_maxspeed THEN w.length_km ELSE 0 END) / NULLIF(SUM(w.length_km), 0), 2) AS maxspeed_pct,
            ROUND(SUM(CASE WHEN w.has_lanes THEN w.length_km ELSE 0 END), 2) AS lanes_km,
            ROUND(100.0 * SUM(CASE WHEN w.has_lanes THEN w.length_km ELSE 0 END) / NULLIF(SUM(w.length_km), 0), 2) AS lanes_pct,
            ROUND(SUM(CASE WHEN w.has_oneway THEN w.length_km ELSE 0 END), 2) AS oneway_km,
            ROUND(100.0 * SUM(CASE WHEN w.has_oneway THEN w.length_km ELSE 0 END) / NULLIF(SUM(w.length_km), 0), 2) AS oneway_pct,
            ROUND(SUM(CASE WHEN w.has_lanes AND w.has_oneway THEN w.length_km ELSE 0 END), 2) AS lanes_oneway_km,
            ROUND(100.0 * SUM(CASE WHEN w.has_lanes AND w.has_oneway THEN w.length_km ELSE 0 END) / NULLIF(SUM(w.length_km), 0), 2) AS lanes_oneway_pct,
            MAX(w.last_edited) AS last_edited
        FROM way_routes wr
        JOIN ways w ON w.way_id = wr.way_id
        GROUP BY wr.route_ref, wr.category
    ),
    route_node_agg AS (
        SELECT
            nr.route_ref,
            nr.category,
            COUNT(DISTINCT CASE WHEN n.has_traffic_sign THEN n.node_id END) AS traffic_sign_nodes,
            COUNT(DISTINCT CASE WHEN n.is_r420 THEN n.node_id END) AS r420_nodes,
            COUNT(DISTINCT CASE WHEN n.is_r421 THEN n.node_id END) AS r421_nodes,
            COUNT(DISTINCT CASE WHEN n.is_p125 THEN n.node_id END) AS p125_nodes,
            COUNT(DISTINCT CASE WHEN n.is_p127 THEN n.node_id END) AS p127_nodes,
            COUNT(DISTINCT CASE WHEN n.is_speed_camera THEN n.node_id END) AS speed_camera_nodes
        FROM (SELECT DISTINCT node_id, route_ref, category FROM node_routes) nr
        JOIN nodes n ON n.node_id = nr.node_id
        GROUP BY nr.route_ref, nr.category
    )
    SELECT
        rw.route_ref,
        rw.category,
        rw.way_count,
        rw.length_km,
        rw.est_centerline_km,
        rw.maxspeed_km,
        COALESCE(rw.maxspeed_pct, 0.0) AS maxspeed_pct,
        rw.lanes_km,
        COALESCE(rw.lanes_pct, 0.0) AS lanes_pct,
        rw.oneway_km,
        COALESCE(rw.oneway_pct, 0.0) AS oneway_pct,
        rw.lanes_oneway_km,
        COALESCE(rw.lanes_oneway_pct, 0.0) AS lanes_oneway_pct,
        COALESCE(rna.traffic_sign_nodes, 0) AS traffic_sign_nodes,
        COALESCE(rna.r420_nodes, 0) AS r420_nodes,
        COALESCE(rna.r421_nodes, 0) AS r421_nodes,
        COALESCE(rna.p125_nodes, 0) AS p125_nodes,
        COALESCE(rna.p127_nodes, 0) AS p127_nodes,
        COALESCE(rna.speed_camera_nodes, 0) AS speed_camera_nodes,
        rw.last_edited
    FROM route_ways rw
    LEFT JOIN route_node_agg rna
        ON rna.route_ref = rw.route_ref AND rna.category = rw.category
    ORDER BY rw.length_km DESC, rw.route_ref ASC, rw.category ASC;
    """
    routes_cur = con.execute(routes_sql)
    routes_cols = [d[0] for d in routes_cur.description]
    routes_rows = [dict(zip(routes_cols, row)) for row in routes_cur.fetchall()]

    node_totals_cur = con.execute(
        """
        SELECT
            COUNT(*) AS total_candidate_nodes,
            COALESCE(SUM(CASE WHEN has_traffic_sign THEN 1 ELSE 0 END), 0) AS total_traffic_sign_nodes,
            COALESCE(SUM(CASE WHEN is_r420 THEN 1 ELSE 0 END), 0) AS total_r420_nodes,
            COALESCE(SUM(CASE WHEN is_r421 THEN 1 ELSE 0 END), 0) AS total_r421_nodes,
            COALESCE(SUM(CASE WHEN is_p125 THEN 1 ELSE 0 END), 0) AS total_p125_nodes,
            COALESCE(SUM(CASE WHEN is_p126 THEN 1 ELSE 0 END), 0) AS total_p126_nodes,
            COALESCE(SUM(CASE WHEN is_p127 THEN 1 ELSE 0 END), 0) AS total_p127_nodes,
            COALESCE(SUM(CASE WHEN is_generic_maxspeed THEN 1 ELSE 0 END), 0) AS total_generic_maxspeed_nodes,
            COALESCE(SUM(CASE WHEN is_city_limit THEN 1 ELSE 0 END), 0) AS total_city_limit_nodes,
            COALESCE(SUM(CASE WHEN is_speed_camera THEN 1 ELSE 0 END), 0) AS total_speed_camera_nodes,
            COALESCE(SUM(CASE WHEN is_enforcement_device THEN 1 ELSE 0 END), 0) AS total_enforcement_device_nodes,
            MAX(last_edited) AS latest_node_edit
        FROM nodes;
        """
    )
    nt_cols = [d[0] for d in node_totals_cur.description]
    node_totals = dict(zip(nt_cols, node_totals_cur.fetchone()))

    con.close()
    return summary_rows, routes_rows, node_totals


def write_csv(path: Path, rows: Sequence[Dict[str, object]], fieldnames: Sequence[str]) -> None:
    """Ghi CSV với newline cố định giúp kết quả lặp lại hoàn toàn."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: ("" if row.get(k) is None else row.get(k)) for k in fieldnames})


def _category_label(cat: str) -> str:
    if cat == "motorway":
        return "Cao tốc (`highway=motorway`)"
    if cat == "national_highway":
        return "Quốc lộ (`trunk`/`primary` có `ref` QL/CT)"
    return cat


def _format_route_md_row(r: Dict[str, object]) -> str:
    cat_short = "Cao tốc" if r["category"] == "motorway" else "Quốc lộ"
    return (
        f"| `{r['route_ref']}` | {cat_short} | {r['way_count']} | {r['length_km']:.2f} | "
        f"{r['est_centerline_km']:.2f} | {r['maxspeed_pct']:.2f}% | {r['lanes_pct']:.2f}% | "
        f"{r['oneway_pct']:.2f}% | {r['traffic_sign_nodes']} | {r['r420_nodes']} | "
        f"{r['r421_nodes']} | {r['p125_nodes']} | {r['p127_nodes']} | "
        f"{r['speed_camera_nodes']} | {r['last_edited'] or 'N/A'} |"
    )


def render_markdown_report(
    pbf_path: Path,
    pbf_size_bytes: int,
    pbf_mtime_iso: str,
    summary_rows: Sequence[Dict[str, object]],
    routes_rows: Sequence[Dict[str, object]],
    node_totals: Dict[str, object],
    enforcement_total: int,
    enforcement_counts: Counter[str],
    top_sign_tokens: Sequence[Tuple[str, int]],
    sign_radius_m: float,
    top_routes: int,
) -> str:
    """Tạo báo cáo Markdown chi tiết bằng tiếng Việt."""
    lines: List[str] = []
    lines.append("# Báo cáo Độ phủ Dữ liệu OSM Việt Nam (Cao tốc & Quốc lộ)")
    lines.append("")
    lines.append(
        f"- **Tệp nguồn:** `{pbf_path.name}` ({pbf_size_bytes / (1024 * 1024):.1f} MB, timestamp tệp: `{pbf_mtime_iso}`)"
    )
    lines.append(
        f"- **Bán kính gán nút biển báo/camera cạnh đường:** `{sign_radius_m:.0f} m` (ngoài các nút nằm trực tiếp trên `way`)"
    )
    lines.append(
        "- **Quy ước lọc:** Không gộp các nhánh dẫn (`motorway_link`, `trunk_link`, `primary_link`). Đường đôi một chiều chia 2 cho chiều dài tim đường ước tính (`est_centerline_km`)."
    )
    lines.append("")
    lines.append("## 1. Tổng quan toàn quốc so với mốc thực tế")
    lines.append("")
    lines.append(
        "| Nhóm đường | Số mã tuyến OSM | Tổng dài hình học (km) | Ước tính tim đường (km) | `% maxspeed` | `% lanes` | `% oneway` | `% lanes & oneway` | Nút `traffic_sign` | Nút `speed_camera` | Sửa gần nhất |"
    )
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|")

    by_cat: Dict[str, Dict[str, object]] = {str(r["category"]): dict(r) for r in summary_rows}
    for r in summary_rows:
        lines.append(
            f"| {_category_label(str(r['category']))} | {r['distinct_routes']} | {r['length_km']:.2f} | "
            f"{r['est_centerline_km']:.2f} | {r['maxspeed_pct']:.2f}% | {r['lanes_pct']:.2f}% | "
            f"{r['oneway_pct']:.2f}% | {r['lanes_oneway_pct']:.2f}% | {r['traffic_sign_nodes']} | "
            f"{r['speed_camera_nodes']} | {r['last_edited'] or 'N/A'} |"
        )

    lines.append("")
    lines.append("**Đối chiếu mốc thực tế tham khảo:**")
    mw = by_cat.get("motorway")
    nh = by_cat.get("national_highway")
    if mw:
        mw_ratio = 100.0 * float(mw["est_centerline_km"]) / BASELINE_MOTORWAY_KM
        lines.append(
            f"- **Cao tốc:** Mốc thực tế đầu năm 2026 khoảng **{BASELINE_MOTORWAY_KM:.0f} km** "
            f"([VietnamPlus]({BASELINE_MOTORWAY_SOURCE})). Trên OSM ghi nhận **{mw['length_km']:.2f} km** hình học "
            f"(ước tính **{mw['est_centerline_km']:.2f} km** tim đường, tương đương **{mw_ratio:.1f}%** mốc thực tế)."
        )
    if nh:
        nh_geom_ratio = 100.0 * float(nh["length_km"]) / BASELINE_NATIONAL_HIGHWAY_KM
        nh_center_ratio = 100.0 * float(nh["est_centerline_km"]) / BASELINE_NATIONAL_HIGHWAY_KM
        lines.append(
            f"- **Quốc lộ:** Mốc quy hoạch mạng lưới quốc gia gồm **{BASELINE_NATIONAL_HIGHWAY_ROUTES} tuyến**, "
            f"tổng dài khoảng **{BASELINE_NATIONAL_HIGHWAY_KM:.0f} km** ([VietNamNet]({BASELINE_NATIONAL_HIGHWAY_SOURCE})). "
            f"Trên OSM (`trunk`/`primary` có `ref` QL/CT) ghi nhận **{nh['distinct_routes']}** mã tuyến, tổng dài hình học "
            f"**{nh['length_km']:.2f} km** (**{nh_geom_ratio:.1f}%**) và ước tính tim đường **{nh['est_centerline_km']:.2f} km** (**{nh_center_ratio:.1f}%**)."
        )

    lines.append("")
    lines.append("## 2. Thống kê toàn quốc nút biển báo & camera trên OSM Việt Nam")
    lines.append("")
    lines.append("| Chỉ số (toàn lãnh thổ Việt Nam trong PBF) | Số lượng |")
    lines.append("|---|---:|")
    lines.append(f"| Tổng nút có gắn `traffic_sign*` (không tính `:direction`) | {node_totals['total_traffic_sign_nodes']} |")
    lines.append(f"| Nút khớp mã `R.420` (vào khu đông dân cư) | {node_totals['total_r420_nodes']} |")
    lines.append(f"| Nút khớp mã `R.421` (ra khu đông dân cư) | {node_totals['total_r421_nodes']} |")
    lines.append(f"| Nút có thẻ `traffic_sign=city_limit` (kiểu gắn thẻ thay thế R.420/R.421) | {node_totals['total_city_limit_nodes']} |")
    lines.append(f"| Nút khớp mã `P.125` (cấm vượt) | {node_totals['total_p125_nodes']} |")
    lines.append(f"| Nút khớp mã `P.126` (cấm ô tô tải vượt) | {node_totals['total_p126_nodes']} |")
    lines.append(f"| Nút khớp mã `P.127*` (tốc độ tối đa theo QCVN 41) | {node_totals['total_p127_nodes']} |")
    lines.append(f"| Nút có giá trị `traffic_sign=maxspeed` chung | {node_totals['total_generic_maxspeed_nodes']} |")
    lines.append(f"| Nút `highway=speed_camera` | {node_totals['total_speed_camera_nodes']} |")
    lines.append(f"| Relation `type=enforcement` | {enforcement_total} |")
    lines.append(f"| Nút vai trò `device` trong `Relation:enforcement` | {node_totals['total_enforcement_device_nodes']} |")

    if enforcement_counts:
        lines.append("")
        lines.append(
            "Phân loại `Relation:enforcement`: "
            + ", ".join(f"`{k}`: {v}" for k, v in enforcement_counts.most_common())
        )

    if top_sign_tokens:
        lines.append("")
        lines.append("### Top giá trị thẻ `traffic_sign*` phổ biến nhất toàn quốc")
        lines.append("")
        lines.append("| Giá trị `traffic_sign` | Số lần xuất hiện |")
        lines.append("|---|---:|")
        for tok, cnt in top_sign_tokens:
            safe_tok = tok.replace("|", "\\|")
            lines.append(f"| `{safe_tok}` | {cnt} |")

    lines.append("")
    lines.append("## 3. Các tuyến trọng điểm (`CT.01`, `QL.1` / `QL.1A`, `QL.5`, `QL.51`)")
    lines.append("")
    lines.append(
        "| Tuyến | Nhóm | Số way | Dài hình học (km) | Ước tính tim đường (km) | `% maxspeed` | `% lanes` | `% oneway` | `traffic_sign` | `R.420` | `R.421` | `P.125` | `P.127` | `speed_camera` | Sửa gần nhất |"
    )
    lines.append("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|")

    key_set = set(KEY_ROUTES)
    key_rows = [r for r in routes_rows if str(r["route_ref"]) in key_set]
    key_rows.sort(key=lambda r: (KEY_ROUTES.index(str(r["route_ref"])), str(r["category"])))
    for r in key_rows:
        lines.append(_format_route_md_row(r))

    lines.append("")
    lines.append(f"## 4. Top {min(top_routes, len(routes_rows))} tuyến dài nhất theo phân loại")
    lines.append("")
    lines.append(
        "| Tuyến | Nhóm | Số way | Dài hình học (km) | Ước tính tim đường (km) | `% maxspeed` | `% lanes` | `% oneway` | `traffic_sign` | `R.420` | `R.421` | `P.125` | `P.127` | `speed_camera` | Sửa gần nhất |"
    )
    lines.append("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|")
    for r in routes_rows[:top_routes]:
        lines.append(_format_route_md_row(r))

    lines.append("")
    lines.append("## 5. Nhận xét & bước tiếp theo")
    lines.append("")
    lines.append(
        "- **Ý nghĩa với RoadSense MVP:** Tỷ lệ `% maxspeed` và số lượng nút `traffic_sign` (`R.420`/`R.421`, `P.127`) cho thấy mức độ cần thiết của bộ **tốc độ mặc định theo Thông tư 38/2024** (Issue #2) kết hợp thuộc tính `lanes`/`oneway` khi đoạn đường chưa gắn thẻ `maxspeed`."
    )
    lines.append(
        "- **Theo dõi biến động theo thời gian:** Có thể kết hợp [HeiGIT ohsome API / OQAPI](https://heigit.org/introducing-the-new-oqapi-country-dashboard/) để xem đường cong tăng trưởng lịch sử, và đối soát tự động hàng tuần qua workflow GitHub Actions của repo."
    )
    lines.append("")
    return "\n".join(lines)


def analyze_pbf(
    pbf_path: Path,
    output_dir: Path,
    sign_radius_m: float = DEFAULT_RADIUS_M,
    top_routes: int = DEFAULT_TOP_ROUTES,
) -> Tuple[List[Dict[str, object]], List[Dict[str, object]], Dict[str, object]]:
    """Chạy phân tích đầy đủ từ file PBF và xuất summary.csv, routes.csv, latest-report.md."""
    if not pbf_path.exists():
        raise FileNotFoundError(f"Không tìm thấy tệp PBF: {pbf_path}")

    relation_way_refs, enforcement_total, enforcement_counts, enforcement_device_ids = extract_relations(pbf_path)
    candidate_nodes = extract_candidate_nodes(pbf_path, enforcement_device_ids)
    ways, matched_node_routes = extract_ways_and_match_nodes(
        pbf_path,
        relation_way_refs,
        candidate_nodes,
        sign_radius_m=sign_radius_m,
    )

    token_counter: Counter[str] = Counter()
    for node in candidate_nodes.values():
        for tok in node.raw_sign_tokens:
            token_counter[tok] += 1
    top_sign_tokens = token_counter.most_common(15)

    summary_rows, routes_rows, node_totals = aggregate_with_duckdb(
        ways,
        candidate_nodes,
        matched_node_routes,
    )

    summary_fields = [
        "category",
        "distinct_routes",
        "way_count",
        "length_km",
        "est_centerline_km",
        "maxspeed_km",
        "maxspeed_pct",
        "lanes_km",
        "lanes_pct",
        "oneway_km",
        "oneway_pct",
        "lanes_oneway_km",
        "lanes_oneway_pct",
        "traffic_sign_nodes",
        "r420_nodes",
        "r421_nodes",
        "p125_nodes",
        "p127_nodes",
        "speed_camera_nodes",
        "last_edited",
    ]
    routes_fields = [
        "route_ref",
        "category",
        "way_count",
        "length_km",
        "est_centerline_km",
        "maxspeed_km",
        "maxspeed_pct",
        "lanes_km",
        "lanes_pct",
        "oneway_km",
        "oneway_pct",
        "lanes_oneway_km",
        "lanes_oneway_pct",
        "traffic_sign_nodes",
        "r420_nodes",
        "r421_nodes",
        "p125_nodes",
        "p127_nodes",
        "speed_camera_nodes",
        "last_edited",
    ]

    output_dir.mkdir(parents=True, exist_ok=True)
    write_csv(output_dir / "summary.csv", summary_rows, summary_fields)
    write_csv(output_dir / "routes.csv", routes_rows, routes_fields)

    stat_res = pbf_path.stat()
    pbf_ts: Optional[str] = None
    reader = osmium.io.Reader(str(pbf_path))
    try:
        pbf_ts = reader.header().get("osmosis_replication_timestamp")
    finally:
        reader.close()

    if pbf_ts:
        pbf_mtime_iso = pbf_ts
    else:
        pbf_mtime_iso = datetime.fromtimestamp(stat_res.st_mtime, tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    md = render_markdown_report(
        pbf_path=pbf_path,
        pbf_size_bytes=stat_res.st_size,
        pbf_mtime_iso=pbf_mtime_iso,
        summary_rows=summary_rows,
        routes_rows=routes_rows,
        node_totals=node_totals,
        enforcement_total=enforcement_total,
        enforcement_counts=enforcement_counts,
        top_sign_tokens=top_sign_tokens,
        sign_radius_m=sign_radius_m,
        top_routes=top_routes,
    )
    (output_dir / "latest-report.md").write_text(md, encoding="utf-8")

    return summary_rows, routes_rows, node_totals


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Đo độ phủ maxspeed, lanes, oneway, traffic_sign và speed_camera của OSM Việt Nam."
    )
    parser.add_argument(
        "--pbf",
        type=Path,
        default=DEFAULT_PBF_PATH,
        help=f"Đường dẫn tệp .osm.pbf (mặc định: {DEFAULT_PBF_PATH})",
    )
    parser.add_argument(
        "--url",
        default=DEFAULT_PBF_URL,
        help=f"URL tải Geofabrik PBF (mặc định: {DEFAULT_PBF_URL})",
    )
    parser.add_argument(
        "--download",
        action="store_true",
        help="Tự động tải tệp PBF nếu chưa có trong cache",
    )
    parser.add_argument(
        "--force-download",
        action="store_true",
        help="Tải lại tệp PBF mới kể cả khi đã có trong cache",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help=f"Thư mục xuất CSV và Markdown (mặc định: {DEFAULT_OUTPUT_DIR})",
    )
    parser.add_argument(
        "--sign-radius-m",
        type=float,
        default=DEFAULT_RADIUS_M,
        help=f"Bán kính (mét) để gán nút biển báo/camera cạnh đường vào tuyến (mặc định: {DEFAULT_RADIUS_M})",
    )
    parser.add_argument(
        "--top-routes",
        type=int,
        default=DEFAULT_TOP_ROUTES,
        help=f"Số tuyến dài nhất đưa vào bảng Markdown (mặc định: {DEFAULT_TOP_ROUTES})",
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    if args.download or args.force_download:
        download_pbf(args.url, args.pbf, force=args.force_download)

    if not args.pbf.exists():
        print(
            f"Lỗi: Không tìm thấy {args.pbf}. Hãy chạy kèm --download để tự tải từ Geofabrik.",
            file=sys.stderr,
        )
        return 1

    summary_rows, routes_rows, node_totals = analyze_pbf(
        pbf_path=args.pbf,
        output_dir=args.output_dir,
        sign_radius_m=args.sign_radius_m,
        top_routes=args.top_routes,
    )
    print(f"Hoàn tất! Đã phân tích {len(routes_rows)} tuyến và xuất báo cáo vào {args.output_dir}/", flush=True)
    for r in summary_rows:
        print(
            f"  - {r['category']}: {r['length_km']:.2f} km "
            f"(maxspeed {r['maxspeed_pct']:.2f}%, lanes {r['lanes_pct']:.2f}%, "
            f"signs={r['traffic_sign_nodes']}, cameras={r['speed_camera_nodes']})",
            flush=True,
        )
    print(
        f"  - Toàn quốc: {node_totals['total_traffic_sign_nodes']} traffic_sign, "
        f"{node_totals['total_speed_camera_nodes']} speed_camera",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
