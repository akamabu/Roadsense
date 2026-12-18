import http.client
import json
import sys
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent.parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from simulator_server import CockpitSimulatorManager, create_app_handler


class CockpitSimulatorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.manager = CockpitSimulatorManager()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.manager.close_all()

    def test_loads_all_seven_testdata_scenarios(self) -> None:
        scenarios = self.manager.list_public_scenarios()
        ids = {s["id"] for s in scenarios}
        self.assertGreaterEqual(len(scenarios), 8)
        self.assertIn("01-expressway-ct01", ids)
        self.assertIn("06-average-speed-zone", ids)
        self.assertIn("07-time-lane-speed-cliff", ids)
        self.assertIn("08-elevated-ringroad-vanhdai3", ids)

    def test_live_ffi_average_speed_and_watch_fallback_and_quick_pin(self) -> None:
        info = self.manager.create_session("06-average-speed-zone")
        sid = info["session_id"]
        try:
            saw_avg = False
            saw_overspeed = False
            fallback_seen = False
            for idx in range(info["track_len"]):
                res = self.manager.step_session(
                    sid,
                    index=idx,
                    p2p_connected=(idx < 10),
                    quiet_watch_only=True,
                )
                self.assertLess(res["envelope"]["watch_payload_bytes"], 256)
                self.assertIsNone(res["tts_output_vi"])
                state = res["envelope"]["state"]
                if state.get("average_speed_zone"):
                    saw_avg = True
                    if state["average_speed_zone"]["is_over_limit"]:
                        saw_overspeed = True
                if not (idx < 10) and res["huawei_delivery"]["channel"] == "NOTIFY_FALLBACK":
                    fallback_seen = True
                    self.assertLessEqual(len(res["huawei_delivery"]["fallback_text"]), 400)

            self.assertTrue(saw_avg)
            self.assertTrue(saw_overspeed)
            self.assertTrue(fallback_seen)

            pin = self.manager.create_quick_pin(sid, kind="speed_camera", suggested_value=100)
            self.assertEqual(pin["draft"]["kind"], "speed_camera")
            self.assertEqual(pin["draft"]["source"], "user_report")
            self.assertIn("mapillary:sim-", pin["draft"]["evidence_url"])
        finally:
            self.manager.close_session(sid)

    def test_live_ffi_lane_time_and_wet_road_via_http(self) -> None:
        server = ThreadingHTTPServer(("127.0.0.1", 0), create_app_handler(self.manager))
        port = server.server_address[1]
        th = threading.Thread(target=server.serve_forever, daemon=True)
        th.start()
        try:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            conn.request("GET", "/api/scenarios")
            resp = conn.getresponse()
            self.assertEqual(resp.status, 200)
            sc_data = json.loads(resp.read().decode("utf-8"))
            self.assertGreaterEqual(len(sc_data["scenarios"]), 8)

            conn.request(
                "POST",
                "/api/session",
                body=json.dumps({"scenario_id": "07-time-lane-speed-cliff"}),
                headers={"Content-Type": "application/json"},
            )
            sess_resp = conn.getresponse()
            self.assertEqual(sess_resp.status, 200)
            sid = json.loads(sess_resp.read().decode("utf-8"))["session_id"]

            seen_sign_ids = set()
            saw_wet_safe = False
            for idx in range(33):
                conn.request(
                    "POST",
                    "/api/step",
                    body=json.dumps({"session_id": sid, "index": idx, "lane": 1, "wet_road": True}),
                    headers={"Content-Type": "application/json"},
                )
                step_resp = conn.getresponse()
                self.assertEqual(step_resp.status, 200)
                payload = json.loads(step_resp.read().decode("utf-8"))
                if payload["envelope"]["state"].get("safe_distance_m") == 75:
                    saw_wet_safe = True
                for ev in payload["envelope"]["alert"]["events"]:
                    if ev.get("sign_id"):
                        seen_sign_ids.add(ev["sign_id"])

            self.assertTrue(saw_wet_safe)
            self.assertIn("osm:node/701-spd60-l1-peak", seen_sign_ids)
            self.assertNotIn("osm:node/701-spd40-l2-only", seen_sign_ids)
            self.assertNotIn("osm:node/701-noturn-night", seen_sign_ids)

            conn.request("GET", f"/api/scorecard?session_id={sid}")
            sc_resp = conn.getresponse()
            self.assertEqual(sc_resp.status, 200)
            sc_payload = json.loads(sc_resp.read().decode("utf-8"))
            self.assertIn("safety_score", sc_payload["scorecard"])
            self.assertIn("<gpx", sc_payload["anonymized_gpx"])

            # Scenario 08 elevated Ring Road 3 anti-jump + lane 3 speed 60 km/h
            conn.request(
                "POST",
                "/api/session",
                body=json.dumps({"scenario_id": "08-elevated-ringroad-vanhdai3"}),
                headers={"Content-Type": "application/json"},
            )
            s8_resp = conn.getresponse()
            self.assertEqual(s8_resp.status, 200)
            s8_sid = json.loads(s8_resp.read().decode("utf-8"))["session_id"]

            for idx in range(15):
                lane_val = 3 if idx >= 10 else 1
                conn.request(
                    "POST",
                    "/api/step",
                    body=json.dumps({"session_id": s8_sid, "index": idx, "lane": lane_val}),
                    headers={"Content-Type": "application/json"},
                )
                step_r = conn.getresponse()
                self.assertEqual(step_r.status, 200)
                st = json.loads(step_r.read().decode("utf-8"))["envelope"]["state"]
                self.assertTrue(st["on_elevated_way"])
                self.assertEqual(st["road_layer"], 1)
                self.assertEqual(st["matched_way"], 801)
                self.assertEqual(st["speed_limit_kmh"], 60 if idx >= 10 else 80)
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
