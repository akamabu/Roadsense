import vibrator from "@system.vibrator";
import brightness from "@system.brightness";
import { parseWatchPayload, formatWatchViewState } from "../../common/payload.js";

// Ghi chú tích hợp Wear Engine Lite Wearable SDK:
// Khi build trên DevEco Studio với SDK Huawei Wear Engine, import P2pClient / Peer từ module wearengine
// (ví dụ: import { P2pClient, Message } from "../wearengine/wearengine.js") và gọi trong registerWearEngine().

export default {
  data: {
    connected: false,
    speedText: "--",
    limitText: "--",
    bgColor: "#000000",
    limitRingColor: "#E53935",
    nextLabel: "",
    nextDistanceText: "",
    nextValueText: "",
    badgeText: "",
    lastLvl: 0,
    lastVibrateMs: 0,
    p2pClient: null
  },

  onInit() {
    this.keepScreenAwake(true);
    this.registerWearEngine();
  },

  onDestroy() {
    this.keepScreenAwake(false);
    this.unregisterWearEngine();
  },

  keepScreenAwake(enable) {
    try {
      brightness.setKeepScreenOn({
        keepScreenOn: enable,
        success() {},
        fail(data, code) {
          console.warn("[RoadSenseLite] setKeepScreenOn err=" + code + " " + data);
        }
      });
    } catch (e) {
      console.warn("[RoadSenseLite] brightness API unavailable");
    }
  },

  registerWearEngine() {
    // Khung kết nối P2P chuẩn Huawei Wear Engine trên Lite Wearable:
    // Kiểm tra globalThis.wearEngineP2pClient nếu đã gắn thư viện Wear Engine JS của DevEco.
    if (this.p2pClient && typeof this.p2pClient.registerReceiver === "function") {
      var self = this;
      this.p2pClient.registerReceiver({
        onSuccess() {
          self.connected = true;
        },
        onFailure() {
          self.connected = false;
        },
        onReceiveMessage(message) {
          self.handleIncomingMessage(message && message.data ? message.data : message);
        }
      });
    }
  },

  unregisterWearEngine() {
    if (this.p2pClient && typeof this.p2pClient.unregisterReceiver === "function") {
      try {
        this.p2pClient.unregisterReceiver({
          onSuccess() {},
          onFailure() {}
        });
      } catch (e) {
        console.warn("[RoadSenseLite] unregisterReceiver error");
      }
    }
  },

  handleIncomingMessage(rawData) {
    var result = parseWatchPayload(rawData);
    if (!result.ok) {
      console.warn("[RoadSenseLite] Invalid payload: " + result.error);
      return;
    }

    this.connected = true;
    var nowMs = Date.now();
    var view = formatWatchViewState(result.payload, this.lastLvl, nowMs, this.lastVibrateMs);

    this.speedText = view.speedText;
    this.limitText = view.limitText;
    this.bgColor = view.bgColor;
    this.limitRingColor = view.limitRingColor;
    this.nextLabel = view.nextLabel;
    this.nextDistanceText = view.nextDistanceText;
    this.nextValueText = view.nextValueText;
    this.badgeText = view.badgeText;
    this.lastLvl = view.lvl;

    if (view.vibrateMode) {
      this.lastVibrateMs = nowMs;
      this.triggerVibration(view.vibrateMode);
    }
  },

  triggerVibration(mode) {
    try {
      vibrator.vibrate({
        mode: mode, // "short" hoặc "long" trên Lite Wearable
        success() {},
        fail(data, code) {
          console.warn("[RoadSenseLite] vibrate err=" + code + " " + data);
        }
      });
    } catch (e) {
      console.warn("[RoadSenseLite] vibrator unavailable");
    }
  }
};
