#!/usr/bin/env python3
"""
Pipeline Dashcam-to-OSM ưu tiên quyền riêng tư (Luật 91/2025/QH15) cho RoadSense:
1. Đọc phụ đề GPS (.srt) từ camera hành trình và nội suy tọa độ/tốc độ/hướng theo thời gian khung hình.
2. Làm mờ Gaussian cục bộ biển số xe & khuôn mặt trước khi trích xuất ảnh đối chứng.
3. Chạy mô hình nhận diện biển QCVN 41 (JSON replay khi kiểm thử hoặc ONNX YOLO lazy-load).
4. Khử trùng lặp theo không gian (bán kính 30 m & chênh hướng <= 45°) trước khi gửi ModerationStore.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Protocol, Sequence, Tuple

try:
    from PIL import Image, ImageFilter
except ImportError:  # pragma: no cover - fallback dùng PPM chuẩn khi thiếu Pillow
    Image = None
    ImageFilter = None

SIGN_DETECTOR_DIR = Path(__file__).resolve().parent
REPO_ROOT = SIGN_DETECTOR_DIR.parent.parent
if str(SIGN_DETECTOR_DIR) not in sys.path:
    sys.path.insert(0, str(SIGN_DETECTOR_DIR))

from dataset_guard import LABEL_MAP_PATH  # noqa: E402
from inference_to_report import detections_to_moderation_reports  # noqa: E402

SRT_TIME_RE = re.compile(
    r"(?P<sh>\d{1,2}):(?P<sm>\d{2}):(?P<ss>\d{2})[,.](?P<sms>\d{3})\s*-->\s*"
    r"(?P<eh>\d{1,2}):(?P<em_>\d{2}):(?P<es>\d{2})[,.](?P<ems>\d{3})"
)
GPS_LABELED_RE = re.compile(
    r"(?:lat\s*[:=]\s*|N)(?P<lat>-?\d+\.\d+)[^\d\-]+(?:lon\s*[:=]\s*|E)(?P<lon>-?\d+\.\d+)",
    re.IGNORECASE,
)
GPS_PAIR_RE = re.compile(r"(?:GPS\s*\(\s*)?(?P<lat>\d{1,2}\.\d{3,})\s*,\s*(?P<lon>\d{2,3}\.\d{3,})")
SPEED_RE = re.compile(r"(?P<spd>\d+(?:\.\d+)?)\s*km/h", re.IGNORECASE)
BEARING_RE = re.compile(r"(?:bearing|hdg)\s*[:=]\s*(?P<brg>\d+(?:\.\d+)?)", re.IGNORECASE)


@dataclass(frozen=True)
class GpsTrackSample:
    time_s: float
    lat: float
    lon: float
    speed_kmh: float = 0.0
    bearing_deg: float = 0.0


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6_371_000.0
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))


def initial_bearing_deg(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dl = math.radians(lon2 - lon1)
    y = math.sin(dl) * math.cos(p2)
    x = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    if abs(x) < 1e-12 and abs(y) < 1e-12:
        return 0.0
    return (math.degrees(math.atan2(y, x)) + 360.0) % 360.0


def circular_angle_diff_deg(a: float, b: float) -> float:
    diff = abs((a % 360.0) - (b % 360.0)) % 360.0
    return min(diff, 360.0 - diff)


def _hms_to_s(h: str, m: str, s: str, ms: str) -> float:
    return int(h) * 3600.0 + int(m) * 60.0 + int(s) + int(ms) / 1000.0


def parse_dashcam_srt(text: str) -> List[GpsTrackSample]:
    raw_entries: List[Tuple[float, float, float, float, Optional[float]]] = []
    blocks = re.split(r"\r?\n\s*\r?\n", text.strip())
    for block in blocks:
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        if not lines:
            continue
        t_match = None
        for ln in lines:
            t_match = SRT_TIME_RE.search(ln)
            if t_match:
                break
        if t_match is None:
            continue
        t_start = _hms_to_s(t_match.group("sh"), t_match.group("sm"), t_match.group("ss"), t_match.group("sms"))
        t_end = _hms_to_s(t_match.group("eh"), t_match.group("em_"), t_match.group("es"), t_match.group("ems"))
        t_mid = (t_start + t_end) * 0.5

        body = " ".join(lines)
        coord_match = GPS_LABELED_RE.search(body) or GPS_PAIR_RE.search(body)
        if coord_match is None:
            continue
        lat = float(coord_match.group("lat"))
        lon = float(coord_match.group("lon"))

        spd_m = SPEED_RE.search(body)
        speed_kmh = float(spd_m.group("spd")) if spd_m else 0.0

        brg_m = BEARING_RE.search(body)
        bearing = float(brg_m.group("brg")) % 360.0 if brg_m else None
        raw_entries.append((t_mid, lat, lon, speed_kmh, bearing))

    raw_entries.sort(key=lambda item: item[0])
    out: List[GpsTrackSample] = []
    for idx, (t_s, lat, lon, spd, explicit_brg) in enumerate(raw_entries):
        if explicit_brg is not None:
            brg = explicit_brg
        elif idx + 1 < len(raw_entries):
            brg = initial_bearing_deg(lat, lon, raw_entries[idx + 1][1], raw_entries[idx + 1][2])
        elif idx > 0:
            brg = initial_bearing_deg(raw_entries[idx - 1][1], raw_entries[idx - 1][2], lat, lon)
        else:
            brg = 0.0
        out.append(GpsTrackSample(time_s=t_s, lat=lat, lon=lon, speed_kmh=spd, bearing_deg=brg))
    return out


def interpolate_gps(samples: Sequence[GpsTrackSample], time_s: float) -> GpsTrackSample:
    if not samples:
        raise ValueError("Danh sách mẫu GPS từ SRT đang rỗng")
    if time_s <= samples[0].time_s:
        return samples[0]
    if time_s >= samples[-1].time_s:
        return samples[-1]

    for idx in range(len(samples) - 1):
        a = samples[idx]
        b = samples[idx + 1]
        if a.time_s <= time_s <= b.time_s:
            span = b.time_s - a.time_s
            if span <= 1e-9:
                return a
            alpha = (time_s - a.time_s) / span
            lat = a.lat + (b.lat - a.lat) * alpha
            lon = a.lon + (b.lon - a.lon) * alpha
            spd = a.speed_kmh + (b.speed_kmh - a.speed_kmh) * alpha
            delta_b = ((b.bearing_deg - a.bearing_deg + 540.0) % 360.0) - 180.0
            brg = (a.bearing_deg + delta_b * alpha + 360.0) % 360.0
            return GpsTrackSample(time_s=time_s, lat=lat, lon=lon, speed_kmh=spd, bearing_deg=brg)
    return samples[-1]


def _blur_ppm_p6(input_path: Path, output_path: Path, boxes: Sequence[Tuple[int, int, int, int]], radius: int) -> bool:
    raw = input_path.read_bytes()
    if not raw.startswith(b"P6"):
        raise ValueError("Định dạng thuần Python fallback chỉ hỗ trợ P6 PPM khi thiếu Pillow")
    pos = 2
    tokens: List[bytes] = []
    while len(tokens) < 3:
        while pos < len(raw) and raw[pos] in b" \t\r\n":
            pos += 1
        if pos < len(raw) and raw[pos] == ord("#"):
            while pos < len(raw) and raw[pos] not in b"\r\n":
                pos += 1
            continue
        start = pos
        while pos < len(raw) and raw[pos] not in b" \t\r\n":
            pos += 1
        tokens.append(raw[start:pos])
    pos += 1  # skip single whitespace byte before raster data
    width, height, maxval = int(tokens[0]), int(tokens[1]), int(tokens[2])
    if maxval != 255:
        raise ValueError(f"Chỉ hỗ trợ PPM maxval=255 (nhận {maxval})")
    buf = bytearray(raw[pos : pos + width * height * 3])
    r_win = max(1, min(radius, 12))

    for bx1, by1, bx2, by2 in boxes:
        x1 = max(0, min(width, int(bx1)))
        y1 = max(0, min(height, int(by1)))
        x2 = max(0, min(width, int(bx2)))
        y2 = max(0, min(height, int(by2)))
        if x2 <= x1 or y2 <= y1:
            continue
        src = bytes(buf)
        for y in range(y1, y2):
            for x in range(x1, x2):
                acc = [0, 0, 0]
                cnt = 0
                for ky in range(max(y1, y - r_win), min(y2, y + r_win + 1)):
                    for kx in range(max(x1, x - r_win), min(x2, x + r_win + 1)):
                        off = (ky * width + kx) * 3
                        acc[0] += src[off]
                        acc[1] += src[off + 1]
                        acc[2] += src[off + 2]
                        cnt += 1
                off = (y * width + x) * 3
                buf[off] = acc[0] // cnt
                buf[off + 1] = acc[1] // cnt
                buf[off + 2] = acc[2] // cnt

    output_path.parent.mkdir(parents=True, exist_ok=True)
    header = f"P6\n{width} {height}\n255\n".encode("ascii")
    output_path.write_bytes(header + bytes(buf))
    return True


def blur_sensitive_regions(
    input_path: Path,
    output_path: Path,
    boxes: Sequence[Tuple[int, int, int, int]],
    radius: int = 12,
) -> bool:
    """Làm mờ Gaussian các vùng khuôn mặt / biển số trên thiết bị trước khi xuất ảnh đối chứng."""
    in_path = Path(input_path)
    out_path = Path(output_path)
    if Image is None or ImageFilter is None or in_path.suffix.lower() == ".ppm":
        return _blur_ppm_p6(in_path, out_path, boxes, radius=radius)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(in_path) as img:
        rgb = img.convert("RGB")
        w, h = rgb.size
        for bx1, by1, bx2, by2 in boxes:
            x1 = max(0, min(w, int(bx1)))
            y1 = max(0, min(h, int(by1)))
            x2 = max(0, min(w, int(bx2)))
            y2 = max(0, min(h, int(by2)))
            if x2 <= x1 or y2 <= y1:
                continue
            patch = rgb.crop((x1, y1, x2, y2)).filter(ImageFilter.GaussianBlur(radius=radius))
            rgb.paste(patch, (x1, y1))
        rgb.save(out_path)
    return True


class SignDetector(Protocol):
    def detect(self, frame_id: str, image_path: Path) -> Dict[str, Any]:
        """Trả về {'detections': [{'label', 'confidence'}], 'privacy_boxes': [(x1, y1, x2, y2), ...]}."""


class JsonReplayDetector:
    """Bộ phát hiện giả lập đọc từ JSON gắn nhãn sẵn để kiểm thử tái lập offline/CI."""

    def __init__(self, frame_records: Dict[str, Dict[str, Any]]) -> None:
        self.frame_records = frame_records

    def detect(self, frame_id: str, image_path: Path) -> Dict[str, Any]:
        rec = self.frame_records.get(frame_id) or self.frame_records.get(image_path.name) or {}
        return {
            "detections": list(rec.get("detections", [])),
            "privacy_boxes": [tuple(box) for box in rec.get("privacy_boxes", [])],
        }


class OnnxYoloSignDetector:
    """Bộ phát hiện ONNX chạy suy luận cục bộ (lazy-import onnxruntime khi được khởi tạo)."""

    def __init__(
        self,
        model_path: Path,
        class_names: Sequence[str],
        conf_threshold: float = 0.70,
    ) -> None:
        try:
            import onnxruntime as ort  # type: ignore
        except ImportError as exc:  # pragma: no cover - chỉ kích hoạt khi gọi thực tế không có onnxruntime
            raise RuntimeError(
                "Cần cài `onnxruntime` để suy luận ONNX; có thể dùng JsonReplayDetector khi kiểm thử."
            ) from exc
        if Image is None:
            raise RuntimeError("Cần Pillow để tiền xử lý khung hình cho OnnxYoloSignDetector.")
        self.session = ort.InferenceSession(str(model_path), providers=["CPUExecutionProvider"])
        self.input_name = self.session.get_inputs()[0].name
        self.class_names = list(class_names)
        self.conf_threshold = conf_threshold

    def detect(self, frame_id: str, image_path: Path) -> Dict[str, Any]:  # pragma: no cover - cần file .onnx thực tế
        import numpy as np  # type: ignore

        with Image.open(image_path) as img:
            resized = img.convert("RGB").resize((640, 640))
            arr = np.asarray(resized, dtype=np.float32) / 255.0
        tensor = np.transpose(arr, (2, 0, 1))[None, ...]
        outputs = self.session.run(None, {self.input_name: tensor})[0]
        detections: List[Dict[str, Any]] = []
        privacy_boxes: List[Tuple[int, int, int, int]] = []
        for row in outputs:
            score = float(row[4])
            if score < self.conf_threshold:
                continue
            cls_idx = int(row[5])
            if cls_idx < len(self.class_names):
                label = self.class_names[cls_idx]
                if label in ("face", "license_plate"):
                    privacy_boxes.append((int(row[0]), int(row[1]), int(row[2]), int(row[3])))
                else:
                    detections.append({"label": label, "confidence": score})
        return {"detections": detections, "privacy_boxes": privacy_boxes}


@dataclass
class _DedupBucket:
    report: Dict[str, Any]
    confidence: float


class SpatialDeduplicator:
    """Gộp các lần nhìn thấy cùng loại biển trong bán kính 30 m & hướng chênh <= 45°, giữ độ tin cậy cao nhất."""

    def __init__(self, radius_m: float = 30.0, bearing_tol_deg: float = 45.0) -> None:
        self.radius_m = radius_m
        self.bearing_tol_deg = bearing_tol_deg
        self._buckets: List[_DedupBucket] = []

    def add(self, report: Dict[str, Any], confidence: float) -> None:
        kind = report["kind"]
        val = report.get("value")
        lon = float(report["lon"])
        lat = float(report["lat"])
        bearing = float(report.get("bearing", 0))

        for bucket in self._buckets:
            existing = bucket.report
            if existing["kind"] != kind or existing.get("value") != val:
                continue
            dist = haversine_m(float(existing["lat"]), float(existing["lon"]), lat, lon)
            b_diff = circular_angle_diff_deg(float(existing.get("bearing", 0)), bearing)
            if dist <= self.radius_m and b_diff <= self.bearing_tol_deg:
                if confidence > bucket.confidence:
                    bucket.report = dict(report)
                    bucket.confidence = confidence
                return

        self._buckets.append(_DedupBucket(report=dict(report), confidence=confidence))

    def reports(self) -> List[Dict[str, Any]]:
        return [dict(b.report) for b in self._buckets]


def post_report_http(moderation_url: str, report: Dict[str, Any]) -> Dict[str, Any]:
    endpoint = f"{moderation_url.rstrip('/')}/api/reports"
    data = json.dumps(report, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        endpoint,
        data=data,
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def process_dashcam_clip(
    *,
    srt_path: Path,
    frames: Iterable[Dict[str, Any]],
    detector: SignDetector,
    blurred_dir: Path,
    evidence_base_url: str = "https://panoramax.roadsense.vn/blurred",
    reporter_id: str = "cv_dashcam_anon",
    min_confidence: float = 0.70,
    radius_m: float = 30.0,
    bearing_tol_deg: float = 45.0,
    blur_radius: int = 12,
    label_map_path: Path = LABEL_MAP_PATH,
    moderation_store: Any = None,
    moderation_url: Optional[str] = None,
    output_jsonl: Optional[Path] = None,
) -> Dict[str, Any]:
    samples = parse_dashcam_srt(Path(srt_path).read_text(encoding="utf-8"))
    dedup = SpatialDeduplicator(radius_m=radius_m, bearing_tol_deg=bearing_tol_deg)

    processed_frames = 0
    raw_detections = 0
    blurred_files: List[str] = []

    for frame in frames:
        frame_id = str(frame["frame_id"])
        time_s = float(frame["time_s"])
        image_path = Path(frame["image_path"])
        gps = interpolate_gps(samples, time_s)

        out = detector.detect(frame_id, image_path)
        detections = [d for d in out.get("detections", []) if float(d.get("confidence", 0.0)) >= min_confidence]
        privacy_boxes = list(out.get("privacy_boxes", []))
        processed_frames += 1
        if not detections:
            continue

        blurred_path = Path(blurred_dir) / image_path.name
        blurred_ok = blur_sensitive_regions(
            image_path,
            blurred_path,
            privacy_boxes,
            radius=blur_radius,
        )
        if not blurred_ok or not blurred_path.is_file():
            raise RuntimeError(f"Làm mờ cục bộ thất bại cho {image_path}")
        blurred_files.append(str(blurred_path))

        evidence_url = f"{evidence_base_url.rstrip('/')}/{blurred_path.name}"
        for det in detections:
            conf = float(det.get("confidence", min_confidence))
            single_reports = detections_to_moderation_reports(
                [det],
                lon=gps.lon,
                lat=gps.lat,
                bearing=int(round(gps.bearing_deg)) % 360,
                evidence_url=evidence_url,
                faces_and_plates_blurred=True,
                reporter_id=reporter_id,
                min_confidence=min_confidence,
                label_map_path=label_map_path,
            )
            for rep in single_reports:
                raw_detections += 1
                dedup.add(rep, conf)

    final_reports = dedup.reports()
    created_ids: List[str] = []
    if moderation_store is not None:
        for rep in final_reports:
            status, created = moderation_store.create_report(rep)
            if status in (200, 201) and "id" in created:
                created_ids.append(created["id"])
    elif moderation_url:
        for rep in final_reports:
            created = post_report_http(moderation_url, rep)
            if "id" in created:
                created_ids.append(created["id"])

    if output_jsonl is not None:
        out_file = Path(output_jsonl)
        out_file.parent.mkdir(parents=True, exist_ok=True)
        out_file.write_text(
            "\n".join(json.dumps(r, ensure_ascii=False) for r in final_reports) + ("\n" if final_reports else ""),
            encoding="utf-8",
        )

    return {
        "processed_frames": processed_frames,
        "raw_detections": raw_detections,
        "deduplicated_reports": len(final_reports),
        "reports": final_reports,
        "created_ids": created_ids,
        "blurred_files": blurred_files,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Chạy pipeline Dashcam-to-OSM ẩn danh cho RoadSense.")
    parser.add_argument("--srt", required=True, help="Đường dẫn file phụ đề GPS .srt từ camera hành trình")
    parser.add_argument("--frames-manifest", required=True, help="JSON chứa danh sách frames [{frame_id, time_s, image_path}]")
    parser.add_argument("--detections-json", help="JSON giả lập phát hiện cho JsonReplayDetector")
    parser.add_argument("--onnx-model", help="Đường dẫn mô hình ONNX YOLOv8n (tùy chọn)")
    parser.add_argument("--blurred-dir", required=True, help="Thư mục lưu ảnh đối chứng đã làm mờ biển số/khuôn mặt")
    parser.add_argument("--evidence-base-url", default="https://panoramax.roadsense.vn/blurred")
    parser.add_argument("--moderation-url", help="URL máy chủ moderation-web (ví dụ http://127.0.0.1:8787)")
    parser.add_argument("--output-jsonl", help="Ghi các báo cáo đã khử trùng ra file JSONL")
    args = parser.parse_args()

    frames = json.loads(Path(args.frames_manifest).read_text(encoding="utf-8"))
    if args.detections_json:
        det_map = json.loads(Path(args.detections_json).read_text(encoding="utf-8"))
        detector: SignDetector = JsonReplayDetector(det_map)
    elif args.onnx_model:
        detector = OnnxYoloSignDetector(Path(args.onnx_model), class_names=())
    else:
        raise SystemExit("Cần truyền --detections-json hoặc --onnx-model")

    summary = process_dashcam_clip(
        srt_path=Path(args.srt),
        frames=frames,
        detector=detector,
        blurred_dir=Path(args.blurred_dir),
        evidence_base_url=args.evidence_base_url,
        moderation_url=args.moderation_url,
        output_jsonl=Path(args.output_jsonl) if args.output_jsonl else None,
    )
    print(json.dumps({k: v for k, v in summary.items() if k != "reports"}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
