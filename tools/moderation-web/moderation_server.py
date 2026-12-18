#!/usr/bin/env python3
"""Máy chủ web kiểm duyệt báo cáo biển báo/camera cộng đồng cho RoadSense."""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, urlparse

import yaml
from jsonschema import Draft202012Validator, FormatChecker

MODERATION_DIR = Path(__file__).resolve().parent
REPO_ROOT = MODERATION_DIR.parent.parent
STATIC_INDEX_PATH = MODERATION_DIR / "static" / "index.html"
QCVN_YAML_PATH = REPO_ROOT / "spec" / "qcvn41-codes.yaml"
SIGN_SCHEMA_PATH = REPO_ROOT / "spec" / "sign-feature.schema.json"

ALLOWED_KINDS = {
    "speed_limit",
    "speed_limit_end",
    "urban_start",
    "urban_end",
    "no_overtaking",
    "no_overtaking_end",
    "speed_camera",
    "average_speed_camera",
    "toll",
    "rest_area",
    "no_turn",
    "no_u_turn",
    "weight_limit",
    "restriction_end_all",
}
ALLOWED_SOURCES = {"osm", "mapillary", "panoramax", "kartaview", "survey", "user_report", "official"}
ALLOWED_ENDS_AT = {"next_intersection", "end_sign", "none"}
QCVN_CODE_RE = re.compile(r"^(?:[A-Z]{1,3}\.[0-9]{3}[a-z]?|[RS]\.[A-Z],[0-9]{1,2}[a-z]?)$")
EVIDENCE_PREFIXES = ("http://", "https://", "mapillary:", "panoramax:", "kartaview:")


def load_qcvn_catalog(path: Path = QCVN_YAML_PATH) -> List[Dict[str, Any]]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    catalog: List[Dict[str, Any]] = []
    for item in raw.get("codes", []):
        catalog.append(
            {
                "code": item.get("code"),
                "kind": item["kind"],
                "name": item["name"],
                "ends_at": item.get("ends_at", "none"),
                "osm": item.get("osm", ""),
            }
        )
    for item in raw.get("no_standard_code", []):
        catalog.append(
            {
                "code": None,
                "kind": item["kind"],
                "name": "Camera giám sát tốc độ" if item["kind"] == "speed_camera" else "Đo tốc độ trung bình",
                "ends_at": "none",
                "osm": item.get("osm", ""),
            }
        )
    return catalog


def build_osm_tags(row: Dict[str, Any]) -> Dict[str, str]:
    kind = row["kind"]
    code = row.get("qcvn_code")
    val = row.get("value")
    tags: Dict[str, str] = {}
    if code:
        tags["traffic_sign"] = f"VN:{code}"

    if kind == "speed_limit" and val is not None:
        tags["maxspeed"] = str(int(val) if float(val).is_integer() else val)
    elif kind == "speed_camera":
        tags["highway"] = "speed_camera"
    elif kind == "average_speed_camera":
        tags["enforcement"] = "average_speed"
    elif kind == "urban_start":
        tags.setdefault("traffic_sign", "VN:R.420")
    elif kind == "urban_end":
        tags.setdefault("traffic_sign", "VN:R.421")
    elif kind == "no_overtaking":
        tags["overtaking"] = "no"
    elif kind == "no_overtaking_end":
        tags["overtaking"] = "yes"
    elif kind == "toll":
        tags["barrier"] = "toll_booth"
    elif kind == "rest_area":
        tags["highway"] = "rest_area"
    elif kind == "weight_limit" and val is not None:
        tags["maxweight"] = str(val)
    elif kind in ("no_turn", "no_u_turn"):
        tags["type"] = "restriction"
    return tags


class ModerationStore:
    def __init__(self, db_path: Path, schema_path: Path = SIGN_SCHEMA_PATH, qcvn_path: Path = QCVN_YAML_PATH):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self.catalog = load_qcvn_catalog(qcvn_path)
        sign_schema = json.loads(schema_path.read_text(encoding="utf-8"))
        self.validator = Draft202012Validator(sign_schema, format_checker=FormatChecker())
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        con = sqlite3.connect(str(self.db_path))
        con.row_factory = sqlite3.Row
        return con

    def _init_db(self) -> None:
        with self._lock, self._connect() as con:
            con.execute(
                """
                CREATE TABLE IF NOT EXISTS reports (
                    id TEXT PRIMARY KEY,
                    kind TEXT NOT NULL,
                    qcvn_code TEXT,
                    lon REAL NOT NULL,
                    lat REAL NOT NULL,
                    value REAL,
                    unit TEXT,
                    bearing INTEGER,
                    ends_at TEXT,
                    osm_way INTEGER,
                    way_direction TEXT NOT NULL DEFAULT 'forward',
                    source TEXT NOT NULL,
                    evidence_url TEXT,
                    reporter_id TEXT NOT NULL,
                    reviewer_id TEXT,
                    review_note TEXT,
                    status TEXT NOT NULL DEFAULT 'pending',
                    verified_by INTEGER NOT NULL DEFAULT 0,
                    confidence REAL NOT NULL DEFAULT 0.6,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            con.execute(
                """
                CREATE TABLE IF NOT EXISTS audit_log (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    report_id TEXT NOT NULL,
                    actor_id TEXT NOT NULL,
                    action TEXT NOT NULL,
                    detail TEXT,
                    created_at TEXT NOT NULL
                )
                """
            )
            con.commit()

    def _today_iso(self) -> str:
        return datetime.now(timezone.utc).strftime("%Y-%m-%d")

    def _now_ts(self) -> str:
        return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    def list_reports(self, status_filter: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._lock, self._connect() as con:
            if status_filter and status_filter != "all":
                rows = con.execute(
                    "SELECT * FROM reports WHERE status = ? ORDER BY rowid DESC",
                    (status_filter,),
                ).fetchall()
            else:
                rows = con.execute("SELECT * FROM reports ORDER BY rowid DESC").fetchall()
        return [dict(r) for r in rows]

    def create_report(self, payload: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
        if not isinstance(payload, dict):
            return HTTPStatus.BAD_REQUEST, {"error": "Dữ liệu gửi lên phải là JSON object"}

        kind = payload.get("kind")
        if kind not in ALLOWED_KINDS:
            return HTTPStatus.BAD_REQUEST, {"error": f"Loại biển không hợp lệ: {kind}"}

        try:
            lon = float(payload["lon"])
            lat = float(payload["lat"])
        except (KeyError, TypeError, ValueError):
            return HTTPStatus.BAD_REQUEST, {"error": "Thiếu hoặc sai tọa độ lon/lat"}

        if not (102.0 <= lon <= 118.0 and 8.0 <= lat <= 24.0):
            return HTTPStatus.BAD_REQUEST, {"error": "Tọa độ nằm ngoài phạm vi Việt Nam (lon 102..118, lat 8..24)"}

        qcvn_code = payload.get("qcvn_code")
        if qcvn_code is not None:
            qcvn_code = str(qcvn_code).strip() or None
        if qcvn_code is not None and not QCVN_CODE_RE.match(qcvn_code):
            return HTTPStatus.BAD_REQUEST, {"error": f"Mã biển QCVN 41 không đúng định dạng: {qcvn_code}"}

        reporter_id = str(payload.get("reporter_id", "")).strip()
        if not reporter_id:
            return HTTPStatus.BAD_REQUEST, {"error": "Cần mã định danh ẩn danh reporter_id (không dùng tên thật/SĐT)"}

        source = payload.get("source", "user_report")
        if source not in ALLOWED_SOURCES:
            return HTTPStatus.BAD_REQUEST, {"error": f"Nguồn không hợp lệ: {source}"}

        value = payload.get("value")
        if value is not None:
            try:
                value = float(value)
            except (TypeError, ValueError):
                return HTTPStatus.BAD_REQUEST, {"error": "Trường value phải là số"}

        unit = payload.get("unit")
        if unit is None and kind in ("speed_limit", "speed_camera", "average_speed_camera") and value is not None:
            unit = "km/h"
        elif unit is None and kind == "weight_limit" and value is not None:
            unit = "t"
        if unit not in ("km/h", "t", "m", None):
            return HTTPStatus.BAD_REQUEST, {"error": f"Đơn vị không hợp lệ: {unit}"}

        bearing = payload.get("bearing")
        if bearing is not None:
            try:
                bearing = int(bearing)
            except (TypeError, ValueError):
                return HTTPStatus.BAD_REQUEST, {"error": "Trường bearing phải là số nguyên 0..359"}
            if not (0 <= bearing <= 359):
                return HTTPStatus.BAD_REQUEST, {"error": "Trường bearing phải nằm trong 0..359"}

        ends_at = payload.get("ends_at") or ("next_intersection" if kind in ("speed_limit", "no_overtaking") else "none")
        if ends_at not in ALLOWED_ENDS_AT:
            return HTTPStatus.BAD_REQUEST, {"error": f"ends_at không hợp lệ: {ends_at}"}

        osm_way = payload.get("osm_way")
        if osm_way is not None:
            try:
                osm_way = int(osm_way)
            except (TypeError, ValueError):
                return HTTPStatus.BAD_REQUEST, {"error": "osm_way phải là số nguyên"}

        way_direction = payload.get("way_direction", "forward")
        if way_direction not in ("forward", "backward", "both"):
            return HTTPStatus.BAD_REQUEST, {"error": "way_direction phải là forward, backward hoặc both"}

        evidence_url = payload.get("evidence_url")
        if evidence_url is not None:
            evidence_url = str(evidence_url).strip() or None

        report_id = f"user:report-{uuid.uuid4().hex[:10]}"
        today = self._today_iso()

        with self._lock, self._connect() as con:
            con.execute(
                """
                INSERT INTO reports (
                    id, kind, qcvn_code, lon, lat, value, unit, bearing, ends_at,
                    osm_way, way_direction, source, evidence_url, reporter_id,
                    status, verified_by, confidence, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', 0, 0.6, ?, ?)
                """,
                (
                    report_id,
                    kind,
                    qcvn_code,
                    round(lon, 6),
                    round(lat, 6),
                    value,
                    unit,
                    bearing,
                    ends_at,
                    osm_way,
                    way_direction,
                    source,
                    evidence_url,
                    reporter_id,
                    today,
                    today,
                ),
            )
            con.execute(
                "INSERT INTO audit_log (report_id, actor_id, action, detail, created_at) VALUES (?, ?, 'submitted', ?, ?)",
                (report_id, reporter_id, f"kind={kind}", self._now_ts()),
            )
            con.commit()
            row = dict(con.execute("SELECT * FROM reports WHERE id = ?", (report_id,)).fetchone())
        return HTTPStatus.CREATED, row

    def review_report(self, report_id: str, payload: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
        if not isinstance(payload, dict):
            return HTTPStatus.BAD_REQUEST, {"error": "Dữ liệu kiểm duyệt phải là JSON object"}

        reviewer_id = str(payload.get("reviewer_id", "")).strip()
        decision = str(payload.get("decision", "")).strip().lower()
        note = str(payload.get("note", "")).strip() or None
        if not reviewer_id:
            return HTTPStatus.BAD_REQUEST, {"error": "Thiếu reviewer_id"}
        if decision not in ("approve", "reject"):
            return HTTPStatus.BAD_REQUEST, {"error": "decision phải là 'approve' hoặc 'reject'"}

        with self._lock, self._connect() as con:
            row = con.execute("SELECT * FROM reports WHERE id = ?", (report_id,)).fetchone()
            if row is None:
                return HTTPStatus.NOT_FOUND, {"error": f"Không tìm thấy báo cáo {report_id}"}
            report = dict(row)

            # Quy tắc bắt buộc: người gửi không được tự duyệt báo cáo của chính mình
            if reviewer_id.lower() == report["reporter_id"].strip().lower():
                return HTTPStatus.FORBIDDEN, {
                    "error": "Người gửi báo cáo không được tự duyệt báo cáo của chính mình (anti-self-approval)"
                }

            # Quy tắc kiểm chứng camera: camera giám sát/phạt nguội phải có URL ảnh đối chứng trước khi duyệt
            evidence = payload.get("evidence_url") or report.get("evidence_url")
            if decision == "approve" and report["kind"] in ("speed_camera", "average_speed_camera"):
                if not evidence or not str(evidence).startswith(EVIDENCE_PREFIXES):
                    return HTTPStatus.BAD_REQUEST, {
                        "error": "Camera tốc độ/phạt nguội bắt buộc có URL ảnh đối chứng (Mapillary/Panoramax/KartaView) trước khi duyệt"
                    }

            new_status = "approved" if decision == "approve" else "rejected"
            verified_by = int(report["verified_by"]) + (1 if decision == "approve" else 0)
            confidence = 0.85 if decision == "approve" else 0.1
            today = self._today_iso()

            con.execute(
                """
                UPDATE reports
                SET status = ?, reviewer_id = ?, review_note = ?, evidence_url = ?,
                    verified_by = ?, confidence = ?, updated_at = ?
                WHERE id = ?
                """,
                (new_status, reviewer_id, note, evidence, verified_by, confidence, today, report_id),
            )
            con.execute(
                "INSERT INTO audit_log (report_id, actor_id, action, detail, created_at) VALUES (?, ?, ?, ?, ?)",
                (report_id, reviewer_id, new_status, note or "", self._now_ts()),
            )
            con.commit()
            updated = dict(con.execute("SELECT * FROM reports WHERE id = ?", (report_id,)).fetchone())
        return HTTPStatus.OK, updated

    def to_sign_feature(self, row: Dict[str, Any]) -> Dict[str, Any]:
        props: Dict[str, Any] = {
            "id": row["id"],
            "kind": row["kind"],
            "qcvn_code": row["qcvn_code"],
            "qcvn_version": "41:2024",
            "source": row["source"],
            "confidence": row["confidence"],
            "verified_by": row["verified_by"],
            "last_verified": row["updated_at"],
        }
        if row.get("value") is not None:
            props["value"] = row["value"]
        if row.get("unit") is not None:
            props["unit"] = row["unit"]
        if row.get("bearing") is not None:
            props["bearing"] = int(row["bearing"])
            props["bearing_tol"] = 45
        if row.get("ends_at") is not None:
            props["ends_at"] = row["ends_at"]
        if row.get("osm_way") is not None:
            props["way"] = {"osm_way": int(row["osm_way"]), "direction": row["way_direction"]}

        feature = {
            "type": "Feature",
            "geometry": {
                "type": "Point",
                "coordinates": [row["lon"], row["lat"]],
            },
            "properties": props,
        }
        errors = list(self.validator.iter_errors(feature))
        if errors:
            raise ValueError(f"Báo cáo {row['id']} không đạt sign-feature.schema.json: {errors[0].message}")
        return feature

    def export_approved_geojson(self) -> Dict[str, Any]:
        approved = self.list_reports(status_filter="approved")
        features = [self.to_sign_feature(r) for r in approved]
        return {
            "type": "FeatureCollection",
            "attribution": "© OpenStreetMap contributors & RoadSense Community (ODbL 1.0)",
            "features": features,
        }

    def export_osm_notes(self) -> List[Dict[str, Any]]:
        approved = self.list_reports(status_filter="approved")
        notes: List[Dict[str, Any]] = []
        for r in approved:
            tags = build_osm_tags(r)
            tag_summary = ", ".join(f"{k}={v}" for k, v in tags.items())
            note_lines = [
                f"[RoadSense] Đề xuất cập nhật biển báo ({r['kind']})",
                f"- Mã QCVN 41: {r['qcvn_code'] or 'Không có mã chuẩn (camera)'}",
                f"- Tag OSM gợi ý: {tag_summary or 'N/A'}",
            ]
            if r.get("bearing") is not None:
                note_lines.append(f"- Hướng nhìn thấy biển (bearing): {r['bearing']}°")
            if r.get("evidence_url"):
                note_lines.append(f"- Ảnh đối chứng: {r['evidence_url']}")
            notes.append(
                {
                    "id": r["id"],
                    "lat": r["lat"],
                    "lon": r["lon"],
                    "osm_tags": tags,
                    "note_text_vi": "\n".join(note_lines),
                    "attribution": "ODbL 1.0",
                }
            )
        return notes

    def get_audit_log(self, report_id: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._lock, self._connect() as con:
            if report_id:
                rows = con.execute(
                    "SELECT * FROM audit_log WHERE report_id = ? ORDER BY seq ASC",
                    (report_id,),
                ).fetchall()
            else:
                rows = con.execute("SELECT * FROM audit_log ORDER BY seq DESC").fetchall()
        return [dict(r) for r in rows]


def make_handler(store: ModerationStore):
    class ModerationHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            return

        def _send_json(self, status: int, data: Any) -> None:
            body = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _read_json_body(self) -> Any:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length) if length > 0 else b"{}"
            return json.loads(raw.decode("utf-8"))

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path
            query = parse_qs(parsed.query)

            if path == "/" or path == "/index.html":
                html = STATIC_INDEX_PATH.read_bytes()
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(html)))
                self.end_headers()
                self.wfile.write(html)
                return

            if path == "/api/qcvn-codes":
                self._send_json(HTTPStatus.OK, {"codes": store.catalog})
                return

            if path == "/api/reports":
                status_filter = query.get("status", ["all"])[0]
                self._send_json(HTTPStatus.OK, {"reports": store.list_reports(status_filter)})
                return

            if path == "/api/export/geojson":
                self._send_json(HTTPStatus.OK, store.export_approved_geojson())
                return

            if path == "/api/export/osm-notes":
                self._send_json(HTTPStatus.OK, {"notes": store.export_osm_notes()})
                return

            if path == "/api/audit":
                rid = query.get("report_id", [None])[0]
                self._send_json(HTTPStatus.OK, {"audit": store.get_audit_log(rid)})
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"error": f"Không tìm thấy đường dẫn {path}"})

        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path
            try:
                body = self._read_json_body()
            except Exception:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "JSON body không hợp lệ"})
                return

            if path == "/api/reports":
                status, data = store.create_report(body)
                self._send_json(status, data)
                return

            if path.startswith("/api/reports/") and path.endswith("/review"):
                report_id = path[len("/api/reports/") : -len("/review")]
                status, data = store.review_report(report_id, body)
                self._send_json(status, data)
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"error": f"Không tìm thấy endpoint {path}"})

    return ModerationHandler


def create_server(host: str, port: int, db_path: Path) -> Tuple[ThreadingHTTPServer, ModerationStore]:
    store = ModerationStore(db_path=db_path)
    server = ThreadingHTTPServer((host, port), make_handler(store))
    return server, store


def main() -> None:
    parser = argparse.ArgumentParser(description="RoadSense Community Sign Moderation Web App")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--db", type=Path, default=MODERATION_DIR / "moderation.db")
    args = parser.parse_args()

    server, _ = create_server(args.host, args.port, args.db)
    print(f"RoadSense Moderation Web đang chạy tại http://{args.host}:{args.port} (DB: {args.db})")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
