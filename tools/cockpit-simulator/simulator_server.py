#!/usr/bin/env python3
"""
Buồng lái mô phỏng RoadSense (Cockpit Simulator) gắn trực tiếp lõi Rust qua `roadsense_ffi`.
Chỉ sử dụng thư viện chuẩn Python 3.12 (`ctypes`, `http.server`, `xml.etree.ElementTree`).
"""

from __future__ import annotations

import argparse
import ctypes
import json
import math
import os
import platform
import threading
import time
import uuid
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, urlparse

SIM_DIR = Path(__file__).resolve().parent
REPO_ROOT = SIM_DIR.parent.parent
STATIC_INDEX_PATH = SIM_DIR / "static" / "index.html"
TESTDATA_DIR = REPO_ROOT / "testdata"

NEXT_LABELS_VI = {
    "spd": "Biển tốc độ",
    "cam": "Camera tốc độ",
    "avg": "Đo tốc độ TB",
    "urb_s": "Vào khu ĐT",
    "urb_e": "Hết khu ĐT",
    "ovt": "Cấm vượt",
    "ovt_e": "Hết cấm vượt",
    "toll": "Trạm thu phí",
    "rest": "Trạm dừng nghỉ",
    "turn": "Cấm rẽ/quay",
    "wt": "Hạn chế tải",
}


def resolve_ffi_library(explicit_path: Optional[Path] = None) -> Path:
    candidates: List[Path] = []
    if explicit_path is not None:
        candidates.append(explicit_path)
    env_path = os.environ.get("ROADSENSE_FFI_LIB")
    if env_path:
        candidates.append(Path(env_path))

    system = platform.system()
    lib_name = (
        "libroadsense_ffi.dylib"
        if system == "Darwin"
        else "roadsense_ffi.dll"
        if system == "Windows"
        else "libroadsense_ffi.so"
    )
    for profile in ("debug", "release"):
        candidates.append(REPO_ROOT / "target" / profile / lib_name)

    for cand in candidates:
        if cand.is_file():
            return cand
    raise FileNotFoundError(
        f"Không tìm thấy thư viện FFI ({lib_name}). Hãy chạy `cargo build -p roadsense-ffi` trước."
    )


class RustFfiBinding:
    """Bọc con trỏ C ABI `libroadsense_ffi` an toàn bằng `ctypes`."""

    def __init__(self, lib_path: Optional[Path] = None) -> None:
        resolved = resolve_ffi_library(lib_path)
        self.lib_path = resolved
        self._lib = ctypes.CDLL(str(resolved))

        self._lib.roadsense_version.argtypes = []
        self._lib.roadsense_version.restype = ctypes.c_char_p

        self._lib.roadsense_engine_new_from_files.argtypes = [
            ctypes.c_char_p,
            ctypes.c_char_p,
            ctypes.c_char_p,
            ctypes.c_bool,
            ctypes.c_char_p,
            ctypes.c_size_t,
        ]
        self._lib.roadsense_engine_new_from_files.restype = ctypes.c_void_p

        self._lib.roadsense_engine_set_vehicle.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
        self._lib.roadsense_engine_set_vehicle.restype = ctypes.c_int32

        self._lib.roadsense_engine_set_lane.argtypes = [ctypes.c_void_p, ctypes.c_int32]
        self._lib.roadsense_engine_set_lane.restype = ctypes.c_int32

        self._lib.roadsense_engine_set_wet_road.argtypes = [ctypes.c_void_p, ctypes.c_bool]
        self._lib.roadsense_engine_set_wet_road.restype = ctypes.c_int32

        self._lib.roadsense_engine_process_fix_json.argtypes = [
            ctypes.c_void_p,
            ctypes.c_int64,
            ctypes.c_double,
            ctypes.c_double,
            ctypes.c_double,
            ctypes.c_double,
            ctypes.c_double,
        ]
        self._lib.roadsense_engine_process_fix_json.restype = ctypes.c_void_p

        self._lib.roadsense_safe_distance_m.argtypes = [ctypes.c_uint16, ctypes.c_bool]
        self._lib.roadsense_safe_distance_m.restype = ctypes.c_int32

        self._lib.roadsense_engine_trip_scorecard_json.argtypes = [ctypes.c_void_p]
        self._lib.roadsense_engine_trip_scorecard_json.restype = ctypes.c_void_p

        self._lib.roadsense_engine_export_anonymized_gpx.argtypes = [ctypes.c_void_p, ctypes.c_double]
        self._lib.roadsense_engine_export_anonymized_gpx.restype = ctypes.c_void_p

        self._lib.roadsense_string_free.argtypes = [ctypes.c_void_p]
        self._lib.roadsense_string_free.restype = None

        self._lib.roadsense_engine_free.argtypes = [ctypes.c_void_p]
        self._lib.roadsense_engine_free.restype = None

    def version(self) -> str:
        raw = self._lib.roadsense_version()
        return raw.decode("utf-8") if raw else "unknown"

    def new_from_files(
        self, roads_path: Path, signs_path: Path, vehicle_class: str, initial_urban: bool
    ) -> int:
        err_buf = ctypes.create_string_buffer(512)
        ptr = self._lib.roadsense_engine_new_from_files(
            str(roads_path).encode("utf-8"),
            str(signs_path).encode("utf-8"),
            vehicle_class.encode("utf-8"),
            bool(initial_urban),
            err_buf,
            len(err_buf),
        )
        if not ptr:
            raise RuntimeError(f"Không khởi tạo được RoadSenseHandle: {err_buf.value.decode('utf-8', 'replace')}")
        return int(ptr)

    def set_vehicle(self, handle: int, vehicle_class: str) -> None:
        rc = self._lib.roadsense_engine_set_vehicle(handle, vehicle_class.encode("utf-8"))
        if rc != 0:
            raise ValueError(f"Loại xe không hợp lệ: {vehicle_class}")

    def set_lane(self, handle: int, lane: Optional[int]) -> None:
        rc = self._lib.roadsense_engine_set_lane(handle, int(lane) if lane else 0)
        if rc != 0:
            raise ValueError(f"Làn xe không hợp lệ: {lane}")

    def set_wet_road(self, handle: int, wet_road: bool) -> None:
        rc = self._lib.roadsense_engine_set_wet_road(handle, bool(wet_road))
        if rc != 0:
            raise ValueError("Không đặt được trạng thái đường trơn")

    def process_fix(
        self,
        handle: int,
        timestamp_ms: int,
        lat: float,
        lon: float,
        speed_kmh: float,
        heading_deg: float,
        accuracy_m: float,
    ) -> Dict[str, Any]:
        ptr = self._lib.roadsense_engine_process_fix_json(
            handle,
            int(timestamp_ms),
            float(lat),
            float(lon),
            float(speed_kmh),
            float(heading_deg),
            float(accuracy_m),
        )
        if not ptr:
            raise RuntimeError("roadsense_engine_process_fix_json trả về NULL")
        try:
            raw = ctypes.string_at(ptr).decode("utf-8")
        finally:
            self._lib.roadsense_string_free(ptr)
        return json.loads(raw)

    def safe_distance_m(self, speed_kmh: int, wet_road: bool) -> Optional[int]:
        val = self._lib.roadsense_safe_distance_m(max(0, min(65535, int(speed_kmh))), bool(wet_road))
        return int(val) if val >= 0 else None

    def trip_scorecard(self, handle: int) -> Dict[str, Any]:
        ptr = self._lib.roadsense_engine_trip_scorecard_json(handle)
        if not ptr:
            raise RuntimeError("roadsense_engine_trip_scorecard_json trả về NULL")
        try:
            raw = ctypes.string_at(ptr).decode("utf-8")
        finally:
            self._lib.roadsense_string_free(ptr)
        return json.loads(raw)

    def export_anonymized_gpx(self, handle: int, trim_ends_m: float = 300.0) -> str:
        ptr = self._lib.roadsense_engine_export_anonymized_gpx(handle, float(trim_ends_m))
        if not ptr:
            raise RuntimeError("roadsense_engine_export_anonymized_gpx trả về NULL")
        try:
            return ctypes.string_at(ptr).decode("utf-8")
        finally:
            self._lib.roadsense_string_free(ptr)

    def free_handle(self, handle: int) -> None:
        if handle:
            self._lib.roadsense_engine_free(handle)


def _haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6_371_000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _bearing_deg(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dl = math.radians(lon2 - lon1)
    y = math.sin(dl) * math.cos(p2)
    x = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return (math.degrees(math.atan2(y, x)) + 360.0) % 360.0


def _parse_iso_ms(text: str) -> int:
    s = text.strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return int(round(dt.timestamp() * 1000))


def parse_gpx_track(gpx_path: Path) -> List[Dict[str, Any]]:
    tree = ET.parse(gpx_path)
    root = tree.getroot()
    pts: List[Dict[str, Any]] = []
    synthetic_ts = 1_766_000_000_000

    for elem in root.iter():
        if not elem.tag.endswith("trkpt"):
            continue
        lat = float(elem.attrib["lat"])
        lon = float(elem.attrib["lon"])
        ts_ms: Optional[int] = None
        speed_kmh: Optional[float] = None
        course: Optional[float] = None
        hdop: Optional[float] = None
        acc_m: Optional[float] = None

        for child in elem.iter():
            tag = child.tag.split("}")[-1]
            txt = (child.text or "").strip()
            if not txt:
                continue
            if tag == "time":
                ts_ms = _parse_iso_ms(txt)
            elif tag == "speed_kmh":
                speed_kmh = float(txt)
            elif tag == "speed":
                speed_kmh = float(txt) * 3.6
            elif tag == "course":
                course = float(txt)
            elif tag == "accuracy":
                acc_m = float(txt)
            elif tag == "hdop":
                hdop = float(txt)

        if ts_ms is None:
            synthetic_ts += 1000
            ts_ms = synthetic_ts

        pts.append(
            {
                "timestamp_ms": ts_ms,
                "lat": lat,
                "lon": lon,
                "speed_kmh": speed_kmh,
                "heading_deg": course,
                "accuracy_m": acc_m if acc_m is not None else (hdop * 5.0 if hdop is not None else 5.0),
            }
        )

    for i, pt in enumerate(pts):
        if pt["speed_kmh"] is None:
            if i == 0 and len(pts) > 1:
                dt = max(1, pts[1]["timestamp_ms"] - pt["timestamp_ms"]) / 1000.0
                d = _haversine_m(pt["lat"], pt["lon"], pts[1]["lat"], pts[1]["lon"])
                pt["speed_kmh"] = round((d / dt) * 3.6, 2)
            elif i > 0:
                dt = max(1, pt["timestamp_ms"] - pts[i - 1]["timestamp_ms"]) / 1000.0
                d = _haversine_m(pts[i - 1]["lat"], pts[i - 1]["lon"], pt["lat"], pt["lon"])
                pt["speed_kmh"] = round((d / dt) * 3.6, 2)
            else:
                pt["speed_kmh"] = 0.0

        if pt["heading_deg"] is None:
            if i + 1 < len(pts):
                pt["heading_deg"] = round(_bearing_deg(pt["lat"], pt["lon"], pts[i + 1]["lat"], pts[i + 1]["lon"]), 1)
            elif i > 0:
                pt["heading_deg"] = round(_bearing_deg(pts[i - 1]["lat"], pts[i - 1]["lon"], pt["lat"], pt["lon"]), 1)
            else:
                pt["heading_deg"] = 0.0
    return pts


def load_scenarios(testdata_dir: Path = TESTDATA_DIR) -> List[Dict[str, Any]]:
    scenarios: List[Dict[str, Any]] = []
    for subdir in sorted(testdata_dir.glob("0*")):
        if not subdir.is_dir():
            continue
        roads_p = subdir / "roads.geojson"
        signs_p = subdir / "signs.geojson"
        gpx_p = subdir / "track.gpx"
        expected_p = subdir / "expected.json"
        if not (roads_p.is_file() and signs_p.is_file() and gpx_p.is_file()):
            continue

        roads_geo = json.loads(roads_p.read_text(encoding="utf-8"))
        signs_geo = json.loads(signs_p.read_text(encoding="utf-8"))
        expected = json.loads(expected_p.read_text(encoding="utf-8")) if expected_p.is_file() else {}
        track = parse_gpx_track(gpx_p)

        scenarios.append(
            {
                "id": subdir.name,
                "roads_path": str(roads_p),
                "signs_path": str(signs_p),
                "roads": roads_geo,
                "signs": signs_geo,
                "track": track,
                "defaults": {
                    "vehicle": expected.get("vehicle", "car_light"),
                    "in_urban": bool(expected.get("in_urban", False)),
                    "lane": expected.get("lane"),
                    "wet_road": bool(expected.get("wet_road", False)),
                    "forbidden_sign_ids": expected.get("forbidden_sign_ids", []),
                },
            }
        )
    return scenarios


def simulate_huawei_delivery(payload: Dict[str, Any], raw_bytes: int, p2p_connected: bool) -> Dict[str, Any]:
    if p2p_connected:
        return {
            "channel": "P2P",
            "payload_bytes": raw_bytes,
            "within_target_budget": raw_bytes < 256,
            "success": raw_bytes < 1024,
            "fallback_text": None,
        }

    lvl = int(payload.get("lvl", 0))
    if lvl < 2:
        return {
            "channel": "SKIPPED",
            "payload_bytes": raw_bytes,
            "within_target_budget": raw_bytes < 256,
            "success": False,
            "fallback_text": None,
        }

    spd = payload.get("spd", 0)
    lim = payload.get("lim")
    nxt = payload.get("nxt")
    parts: List[str] = []
    if lvl >= 3 and lim is not None:
        parts.append(f"VƯỢT TỐC ĐỘ: {spd}/{lim} km/h")
    else:
        lim_text = f"{lim} km/h" if lim is not None else "chưa rõ"
        parts.append(f"Giới hạn {lim_text}, đang chạy {spd} km/h")
    if nxt:
        label = NEXT_LABELS_VI.get(nxt.get("k", ""), nxt.get("k", ""))
        nxt_lim = f" ({nxt['lim']} km/h)" if nxt.get("lim") is not None else ""
        parts.append(f"Phía trước {nxt.get('d', 0)} m: {label}{nxt_lim}")
    fallback_text = ". ".join(parts)[:400]
    return {
        "channel": "NOTIFY_FALLBACK",
        "payload_bytes": raw_bytes,
        "within_target_budget": raw_bytes < 256,
        "success": True,
        "fallback_text": fallback_text,
    }


class AppleHapticState:
    def __init__(self) -> None:
        self.last_level = 0
        self.last_triggered_s = -100.0

    def evaluate(self, level: int, next_kind: Optional[str], now_ms: int) -> str:
        now_s = now_ms / 1000.0
        since = now_s - self.last_triggered_s
        if since < 0.100:
            if level < self.last_level:
                self.last_level = level
            return "none"

        if level >= 3 and (self.last_level < 3 or since >= 3.0):
            pattern = "overspeed_double"
        elif level == 2 and self.last_level < 2:
            pattern = "camera_triple" if next_kind in ("cam", "avg") else "speed_step_down"
        elif (level <= 1 and self.last_level >= 2) or (
            level == 1 and self.last_level == 0 and next_kind in ("urb_e", "ovt_e")
        ):
            pattern = "soft_single"
        else:
            pattern = "none"

        self.last_level = level
        if pattern != "none":
            self.last_triggered_s = now_s
        return pattern


class CockpitSession:
    def __init__(
        self,
        session_id: str,
        scenario: Dict[str, Any],
        handle: int,
        vehicle: str,
        lane: Optional[int],
        wet_road: bool,
    ) -> None:
        self.session_id = session_id
        self.scenario = scenario
        self.handle = handle
        self.vehicle = vehicle
        self.lane = lane
        self.wet_road = wet_road
        self.cursor = 0
        self.apple_haptic = AppleHapticState()
        self.last_fix: Optional[Dict[str, Any]] = None
        self.quick_pins: List[Dict[str, Any]] = []


class CockpitSimulatorManager:
    def __init__(
        self,
        ffi_lib_path: Optional[Path] = None,
        testdata_dir: Path = TESTDATA_DIR,
    ) -> None:
        self.ffi = RustFfiBinding(ffi_lib_path)
        self.scenarios = load_scenarios(testdata_dir)
        self._scenario_map = {s["id"]: s for s in self.scenarios}
        self._sessions: Dict[str, CockpitSession] = {}
        self._lock = threading.Lock()

    def list_public_scenarios(self) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        for s in self.scenarios:
            out.append(
                {
                    "id": s["id"],
                    "defaults": s["defaults"],
                    "roads": s["roads"],
                    "signs": s["signs"],
                    "track": s["track"],
                }
            )
        return out

    def create_session(
        self,
        scenario_id: str,
        vehicle: Optional[str] = None,
        initial_urban: Optional[bool] = None,
        lane: Optional[int] = None,
        wet_road: Optional[bool] = None,
    ) -> Dict[str, Any]:
        sc = self._scenario_map.get(scenario_id)
        if sc is None:
            raise KeyError(f"Không tìm thấy kịch bản: {scenario_id}")

        d = sc["defaults"]
        veh = vehicle or d["vehicle"]
        urb = bool(d["in_urban"] if initial_urban is None else initial_urban)
        ln = d["lane"] if lane is None else lane
        wet = bool(d["wet_road"] if wet_road is None else wet_road)

        handle = self.ffi.new_from_files(Path(sc["roads_path"]), Path(sc["signs_path"]), veh, urb)
        try:
            if ln is not None:
                self.ffi.set_lane(handle, ln)
            if wet:
                self.ffi.set_wet_road(handle, wet)
        except Exception:
            self.ffi.free_handle(handle)
            raise

        sid = uuid.uuid4().hex[:12]
        sess = CockpitSession(sid, sc, handle, veh, ln, wet)
        with self._lock:
            self._sessions[sid] = sess

        return {
            "session_id": sid,
            "scenario_id": scenario_id,
            "ffi_version": self.ffi.version(),
            "vehicle": veh,
            "in_urban": urb,
            "lane": ln,
            "wet_road": wet,
            "track_len": len(sc["track"]),
        }

    def step_session(
        self,
        session_id: str,
        *,
        index: Optional[int] = None,
        fix_override: Optional[Dict[str, Any]] = None,
        vehicle: Optional[str] = None,
        lane: Optional[int] = None,
        apply_lane: bool = False,
        wet_road: Optional[bool] = None,
        speed_override_kmh: Optional[float] = None,
        force_tunnel_hdop: bool = False,
        p2p_connected: bool = True,
        quiet_watch_only: bool = False,
    ) -> Dict[str, Any]:
        with self._lock:
            sess = self._sessions.get(session_id)
            if sess is None:
                raise KeyError(f"Phiên không tồn tại: {session_id}")

            if vehicle is not None and vehicle != sess.vehicle:
                self.ffi.set_vehicle(sess.handle, vehicle)
                sess.vehicle = vehicle
            if apply_lane:
                self.ffi.set_lane(sess.handle, lane)
                sess.lane = lane
            if wet_road is not None and wet_road != sess.wet_road:
                self.ffi.set_wet_road(sess.handle, wet_road)
                sess.wet_road = wet_road

            if fix_override is not None:
                fix = dict(fix_override)
            else:
                track = sess.scenario["track"]
                idx = sess.cursor if index is None else max(0, min(len(track) - 1, int(index)))
                fix = dict(track[idx])
                sess.cursor = (idx + 1) % len(track)

            if speed_override_kmh is not None:
                fix["speed_kmh"] = float(speed_override_kmh)
            if force_tunnel_hdop:
                fix["accuracy_m"] = 60.0

            t0 = time.perf_counter()
            envelope = self.ffi.process_fix(
                sess.handle,
                int(fix["timestamp_ms"]),
                float(fix["lat"]),
                float(fix["lon"]),
                float(fix["speed_kmh"]),
                float(fix["heading_deg"]),
                float(fix["accuracy_m"]),
            )
            latency_us = round((time.perf_counter() - t0) * 1_000_000.0, 1)

            sess.last_fix = fix
            watch_payload = envelope["alert"]["watch_payload"]
            nxt_k = watch_payload.get("nxt", {}).get("k") if watch_payload.get("nxt") else None
            huawei = simulate_huawei_delivery(
                watch_payload, int(envelope["watch_payload_bytes"]), p2p_connected=p2p_connected
            )
            apple_haptic = sess.apple_haptic.evaluate(
                int(watch_payload.get("lvl", 0)), nxt_k, int(fix["timestamp_ms"])
            )

            spoken_line = None if quiet_watch_only else envelope["alert"].get("spoken_summary_vi")
            return {
                "session_id": session_id,
                "fix": fix,
                "latency_us": latency_us,
                "envelope": envelope,
                "huawei_delivery": huawei,
                "apple_haptic": apple_haptic,
                "quiet_watch_only": quiet_watch_only,
                "tts_output_vi": spoken_line,
            }

    def create_quick_pin(
        self,
        session_id: str,
        *,
        kind: str = "speed_camera",
        suggested_value: Optional[int] = None,
        note: str = "Ghim nhanh từ buồng lái mô phỏng",
    ) -> Dict[str, Any]:
        with self._lock:
            sess = self._sessions.get(session_id)
            if sess is None:
                raise KeyError(f"Phiên không tồn tại: {session_id}")
            fix = sess.last_fix or sess.scenario["track"][0]
            pin_id = f"pin-{uuid.uuid4().hex[:8]}"
            bearing = round(float(fix.get("heading_deg", 0.0))) % 360
            report: Dict[str, Any] = {
                "kind": kind,
                "lon": round(float(fix["lon"]), 6),
                "lat": round(float(fix["lat"]), 6),
                "bearing": bearing,
                "evidence_url": f"mapillary:sim-{pin_id}",
                "source": "user_report",
                "reporter_id": "cockpit_simulator",
                "note": note,
            }
            if suggested_value is not None:
                report["value"] = int(suggested_value)

            entry = {
                "id": pin_id,
                "timestamp_ms": int(fix["timestamp_ms"]),
                "speed_kmh": round(float(fix["speed_kmh"])),
                "draft": report,
            }
            sess.quick_pins.append(entry)
            return entry

    def get_scorecard(self, session_id: str, trim_ends_m: float = 300.0) -> Dict[str, Any]:
        with self._lock:
            sess = self._sessions.get(session_id)
            if sess is None:
                raise KeyError(f"Phiên không tồn tại: {session_id}")
            scorecard = self.ffi.trip_scorecard(sess.handle)
            gpx = self.ffi.export_anonymized_gpx(sess.handle, trim_ends_m=trim_ends_m)
        return {"session_id": session_id, "scorecard": scorecard, "anonymized_gpx": gpx}

    def close_session(self, session_id: str) -> bool:
        with self._lock:
            sess = self._sessions.pop(session_id, None)
        if sess is None:
            return False
        self.ffi.free_handle(sess.handle)
        return True

    def close_all(self) -> None:
        with self._lock:
            sids = list(self._sessions.keys())
        for sid in sids:
            self.close_session(sid)


def create_app_handler(manager: CockpitSimulatorManager) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def _send_json(self, code: int, payload: Any) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _read_json(self) -> Dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length) if length > 0 else b"{}"
            return json.loads(raw.decode("utf-8"))

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            if parsed.path in ("/", "/index.html"):
                html = STATIC_INDEX_PATH.read_bytes()
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(html)))
                self.end_headers()
                self.wfile.write(html)
                return
            if parsed.path == "/api/scenarios":
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "ffi_version": manager.ffi.version(),
                        "scenarios": manager.list_public_scenarios(),
                    },
                )
                return
            if parsed.path == "/api/scorecard":
                qs = parse_qs(parsed.query)
                sid = (qs.get("session_id") or [""])[0]
                if not sid:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Thiếu tham số session_id"})
                    return
                try:
                    trim_m = float((qs.get("trim_ends_m") or ["300.0"])[0])
                    self._send_json(HTTPStatus.OK, manager.get_scorecard(sid, trim_ends_m=trim_m))
                except KeyError as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})

        def do_POST(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            try:
                body = self._read_json()
                if parsed.path == "/api/session":
                    info = manager.create_session(
                        scenario_id=str(body.get("scenario_id", "01-expressway-ct01")),
                        vehicle=body.get("vehicle"),
                        initial_urban=body.get("in_urban"),
                        lane=body.get("lane"),
                        wet_road=body.get("wet_road"),
                    )
                    self._send_json(HTTPStatus.OK, info)
                    return

                if parsed.path == "/api/step":
                    res = manager.step_session(
                        session_id=str(body["session_id"]),
                        index=body.get("index"),
                        fix_override=body.get("fix"),
                        vehicle=body.get("vehicle"),
                        lane=body.get("lane"),
                        apply_lane=("lane" in body),
                        wet_road=body.get("wet_road"),
                        speed_override_kmh=body.get("speed_override_kmh"),
                        force_tunnel_hdop=bool(body.get("force_tunnel_hdop", False)),
                        p2p_connected=bool(body.get("p2p_connected", True)),
                        quiet_watch_only=bool(body.get("quiet_watch_only", False)),
                    )
                    self._send_json(HTTPStatus.OK, res)
                    return

                if parsed.path == "/api/quick-pin":
                    pin = manager.create_quick_pin(
                        session_id=str(body["session_id"]),
                        kind=str(body.get("kind", "speed_camera")),
                        suggested_value=body.get("suggested_value"),
                        note=str(body.get("note", "Ghim nhanh từ buồng lái mô phỏng")),
                    )
                    self._send_json(HTTPStatus.OK, pin)
                    return

                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})
            except (KeyError, ValueError, json.JSONDecodeError) as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            except Exception as exc:  # noqa: BLE001
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)})

    return Handler


def main() -> None:
    parser = argparse.ArgumentParser(description="RoadSense 3-Screen Cockpit Simulator (Live Rust FFI)")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8787)
    parser.add_argument("--ffi-lib", type=Path, default=None)
    args = parser.parse_args()

    manager = CockpitSimulatorManager(ffi_lib_path=args.ffi_lib)
    server = ThreadingHTTPServer((args.host, args.port), create_app_handler(manager))
    print(f"RoadSense Cockpit Simulator đang chạy tại http://{args.host}:{args.port} (FFI v{manager.ffi.version()})")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        manager.close_all()
        server.server_close()


if __name__ == "__main__":
    main()
