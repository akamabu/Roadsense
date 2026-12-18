/**
 * Bộ giải mã & xử lý hiển thị gói tin `watch-payload` thuần JS (tương thích cả Lite Wearable JS và Node.js ESM tests).
 * Lưu ý ràng buộc Lite Wearable: không dùng Promise/async-await hệ thống hoặc cú pháp ES quá mới gây lỗi runtime JS nhỏ.
 */

export var MAX_WEAR_ENGINE_BYTES = 1024;
export var TARGET_PAYLOAD_BYTES = 256;

var NEXT_KIND_LABELS = {
  spd: "Tốc độ",
  cam: "Camera",
  avg: "Đo TB",
  urb_s: "Khu ĐT",
  urb_e: "Hết ĐT",
  ovt: "Cấm vượt",
  ovt_e: "Hết CV",
  toll: "Thu phí",
  rest: "Dừng nghỉ",
  turn: "Cấm rẽ",
  wt: "Tải trọng"
};

export function utf8ByteLength(str) {
  var bytes = 0;
  for (var i = 0; i < str.length; i++) {
    var code = str.charCodeAt(i);
    if (code < 0x80) {
      bytes += 1;
    } else if (code < 0x800) {
      bytes += 2;
    } else if (code >= 0xd800 && code <= 0xdbff) {
      bytes += 4;
      i++;
    } else {
      bytes += 3;
    }
  }
  return bytes;
}

export function validatePayloadObject(obj) {
  if (!obj || typeof obj !== "object" || Array.isArray(obj)) {
    return "Payload không phải object JSON";
  }
  if (obj.v !== 1) {
    return "Phiên bản giao thức v phải bằng 1";
  }
  if (typeof obj.spd !== "number" || obj.spd < 0 || obj.spd > 250 || Math.floor(obj.spd) !== obj.spd) {
    return "Trường spd không hợp lệ (0..250)";
  }
  if (obj.lim !== undefined && obj.lim !== null) {
    if (typeof obj.lim !== "number" || obj.lim < 5 || obj.lim > 120 || Math.floor(obj.lim) !== obj.lim) {
      return "Trường lim không hợp lệ (5..120 hoặc null)";
    }
  }
  if (typeof obj.lvl !== "number" || obj.lvl < 0 || obj.lvl > 3 || Math.floor(obj.lvl) !== obj.lvl) {
    return "Trường lvl không hợp lệ (0..3)";
  }
  if (obj.nxt !== undefined && obj.nxt !== null) {
    var n = obj.nxt;
    if (typeof n !== "object" || typeof n.k !== "string" || !NEXT_KIND_LABELS[n.k]) {
      return "Mã biển nxt.k không hợp lệ";
    }
    if (typeof n.d !== "number" || n.d < 0 || n.d > 5000 || Math.floor(n.d) !== n.d) {
      return "Khoảng cách nxt.d không hợp lệ (0..5000)";
    }
    if (n.lim !== undefined && n.lim !== null) {
      if (typeof n.lim !== "number" || n.lim < 5 || n.lim > 120 || Math.floor(n.lim) !== n.lim) {
        return "Giá trị nxt.lim không hợp lệ (5..120)";
      }
    }
  }
  return null;
}

export function parseWatchPayload(rawInput) {
  var rawStr = typeof rawInput === "string" ? rawInput : JSON.stringify(rawInput);
  var byteLen = utf8ByteLength(rawStr);
  if (byteLen >= MAX_WEAR_ENGINE_BYTES) {
    return { ok: false, error: "Gói tin vượt quá giới hạn 1 KB Wear Engine (" + byteLen + " B)", byteLen: byteLen };
  }

  var parsed;
  try {
    parsed = typeof rawInput === "string" ? JSON.parse(rawInput) : rawInput;
  } catch (e) {
    return { ok: false, error: "Lỗi cú pháp JSON", byteLen: byteLen };
  }

  var err = validatePayloadObject(parsed);
  if (err) {
    return { ok: false, error: err, byteLen: byteLen };
  }

  return { ok: true, payload: parsed, byteLen: byteLen };
}

export function formatWatchViewState(payload, prevLvl, nowMs, lastVibrateMs) {
  var lvl = payload.lvl;
  var bgColor = "#000000";
  var limitRingColor = "#E53935";
  if (lvl === 3) {
    bgColor = "#8E0000";
    limitRingColor = "#FFFFFF";
  } else if (lvl === 2) {
    bgColor = "#2A1800";
  }

  var nextLabel = "";
  var nextDistanceText = "";
  var nextValueText = "";
  if (payload.nxt) {
    nextLabel = NEXT_KIND_LABELS[payload.nxt.k] || payload.nxt.k;
    nextDistanceText = payload.nxt.d + " m";
    if (payload.nxt.lim !== undefined && payload.nxt.lim !== null) {
      nextValueText = String(payload.nxt.lim);
    }
  }

  var badges = [];
  if (payload.urb === true) {
    badges.push("ĐT");
  }
  if (payload.ovt === true) {
    badges.push("Cấm vượt");
  }

  // Rung khi tăng cấp lên Warning/Overspeed hoặc nhắc rung định kỳ cách >= 3 giây khi đang vượt tốc độ
  var vibrateMode = null;
  var cooldownOk = typeof lastVibrateMs !== "number" || (nowMs - lastVibrateMs) >= 3000;
  if (lvl === 3 && (prevLvl < 3 || cooldownOk)) {
    vibrateMode = "long";
  } else if (lvl === 2 && prevLvl < 2 && (typeof lastVibrateMs !== "number" || (nowMs - lastVibrateMs) >= 1500)) {
    vibrateMode = "short";
  }

  var nextKind = payload.nxt ? payload.nxt.k : null;
  var hapticAlphabet = "none";
  var vibrateSequenceMs = [];
  if (vibrateMode === "long") {
    hapticAlphabet = "overspeed_double";
    vibrateSequenceMs = [220, 90, 220];
  } else if (vibrateMode === "short") {
    if (nextKind === "cam" || nextKind === "avg") {
      hapticAlphabet = "camera_triple";
      vibrateSequenceMs = [80, 60, 80, 60, 80];
    } else {
      hapticAlphabet = "speed_step_down";
      vibrateSequenceMs = [120, 70, 80];
    }
  } else if (
    (lvl <= 1 && prevLvl >= 2) ||
    (lvl === 1 && prevLvl < 1 && (nextKind === "urb_e" || nextKind === "ovt_e"))
  ) {
    hapticAlphabet = "soft_single";
    vibrateSequenceMs = [60];
  }

  return {
    speedText: String(payload.spd),
    limitText: payload.lim !== undefined && payload.lim !== null ? String(payload.lim) : "--",
    lvl: lvl,
    bgColor: bgColor,
    limitRingColor: limitRingColor,
    nextLabel: nextLabel,
    nextDistanceText: nextDistanceText,
    nextValueText: nextValueText,
    badgeText: badges.join(" · "),
    vibrateMode: vibrateMode,
    hapticAlphabet: hapticAlphabet,
    vibrateSequenceMs: vibrateSequenceMs
  };
}
