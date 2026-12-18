from __future__ import annotations

import json
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, Tuple

import pytest
from jsonschema import Draft202012Validator, FormatChecker

MODERATION_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = MODERATION_DIR.parents[1]
if str(MODERATION_DIR) not in sys.path:
    sys.path.insert(0, str(MODERATION_DIR))

from moderation_server import create_server  # noqa: E402


def http_json(url: str, method: str = "GET", body: Dict[str, Any] | None = None) -> Tuple[int, Any]:
    data = None if body is None else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data is not None else {},
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        return err.code, json.loads(err.read().decode("utf-8"))


@pytest.fixture()
def server_url(tmp_path: Path):
    server, _ = create_server("127.0.0.1", 0, tmp_path / "test_moderation.db")
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.shutdown()
        server.server_close()


def test_moderation_workflow_schema_validation_and_osm_notes(server_url: str):
    # 1. Trang UI và danh mục QCVN 41:2024
    with urllib.request.urlopen(f"{server_url}/", timeout=5) as resp:
        assert resp.status == 200
        html = resp.read().decode("utf-8")
        assert "RoadSense" in html
        assert "91/2025/QH15" in html

    status, catalog_resp = http_json(f"{server_url}/api/qcvn-codes")
    assert status == 200
    assert any(c["code"] == "P.127" for c in catalog_resp["codes"])

    # 2. Từ chối tọa độ ngoài phạm vi Việt Nam
    bad_status, _ = http_json(
        f"{server_url}/api/reports",
        method="POST",
        body={
            "kind": "speed_limit",
            "qcvn_code": "P.127",
            "lon": 120.5,
            "lat": 35.0,
            "value": 60,
            "reporter_id": "alice",
        },
    )
    assert bad_status == 400

    # 3. Gửi báo cáo P.127 hợp lệ
    s1, speed_report = http_json(
        f"{server_url}/api/reports",
        method="POST",
        body={
            "kind": "speed_limit",
            "qcvn_code": "P.127",
            "lon": 106.7012,
            "lat": 10.8021,
            "value": 60,
            "bearing": 90,
            "osm_way": 123456,
            "ends_at": "next_intersection",
            "reporter_id": "driver_a",
        },
    )
    assert s1 == 201
    rid_speed = speed_report["id"]

    # 4. Cấm tự duyệt (anti-self-approval -> HTTP 403)
    self_status, self_body = http_json(
        f"{server_url}/api/reports/{rid_speed}/review",
        method="POST",
        body={"reviewer_id": "driver_a", "decision": "approve"},
    )
    assert self_status == 403
    assert "tự duyệt" in self_body["error"]

    # 5. Người kiểm duyệt khác duyệt thành công
    ok_status, approved_speed = http_json(
        f"{server_url}/api/reports/{rid_speed}/review",
        method="POST",
        body={"reviewer_id": "moderator_b", "decision": "approve", "note": "Khớp ảnh QCVN"},
    )
    assert ok_status == 200
    assert approved_speed["status"] == "approved"
    assert approved_speed["verified_by"] == 1

    # 6. Camera phạt nguội thiếu URL đối chứng bị từ chối khi duyệt (HTTP 400)
    s2, cam_report = http_json(
        f"{server_url}/api/reports",
        method="POST",
        body={
            "kind": "speed_camera",
            "qcvn_code": None,
            "lon": 105.8412,
            "lat": 21.0245,
            "value": 80,
            "bearing": 180,
            "reporter_id": "driver_c",
        },
    )
    assert s2 == 201
    rid_cam = cam_report["id"]

    no_ev_status, _ = http_json(
        f"{server_url}/api/reports/{rid_cam}/review",
        method="POST",
        body={"reviewer_id": "moderator_b", "decision": "approve"},
    )
    assert no_ev_status == 400

    # Bổ sung URL Mapillary khi duyệt -> thành công
    ev_status, _ = http_json(
        f"{server_url}/api/reports/{rid_cam}/review",
        method="POST",
        body={
            "reviewer_id": "moderator_b",
            "decision": "approve",
            "evidence_url": "https://www.mapillary.com/app/?pKey=99887766",
        },
    )
    assert ev_status == 200

    # 7. Báo cáo bị từ chối không xuất hiện trong GeoJSON xuất ra
    s3, rej_report = http_json(
        f"{server_url}/api/reports",
        method="POST",
        body={
            "kind": "toll",
            "qcvn_code": "IE.472a",
            "lon": 106.75,
            "lat": 10.85,
            "reporter_id": "driver_d",
        },
    )
    assert s3 == 201
    rej_status, _ = http_json(
        f"{server_url}/api/reports/{rej_report['id']}/review",
        method="POST",
        body={"reviewer_id": "moderator_b", "decision": "reject", "note": "Trùng vị trí"},
    )
    assert rej_status == 200

    # 8. Xuất GeoJSON và kiểm tra 100% theo sign-feature.schema.json
    g_status, geojson = http_json(f"{server_url}/api/export/geojson")
    assert g_status == 200
    assert len(geojson["features"]) == 2
    schema = json.loads((REPO_ROOT / "spec" / "sign-feature.schema.json").read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    for feat in geojson["features"]:
        errs = list(validator.iter_errors(feat))
        assert errs == [], f"Schema validation error: {errs}"

    # 9. Xuất OSM Notes cho đóng góp ngược OpenStreetMap
    n_status, notes_resp = http_json(f"{server_url}/api/export/osm-notes")
    assert n_status == 200
    notes = notes_resp["notes"]
    assert len(notes) == 2
    tags_list = [n["osm_tags"] for n in notes]
    assert any(t.get("maxspeed") == "60" and t.get("traffic_sign") == "VN:P.127" for t in tags_list)
    assert any(t.get("highway") == "speed_camera" for t in tags_list)
