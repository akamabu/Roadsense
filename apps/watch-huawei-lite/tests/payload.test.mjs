import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

import {
  formatWatchViewState,
  MAX_WEAR_ENGINE_BYTES,
  parseWatchPayload,
  TARGET_PAYLOAD_BYTES
} from "../entry/src/main/js/default/common/payload.js";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(__dirname, "../../..");

test("tất cả watch-payload mẫu hợp lệ đều parse thành công và < 256 B", () => {
  const files = [
    path.join(repoRoot, "spec/examples/watch-payload.json"),
    ...fs
      .readdirSync(path.join(repoRoot, "spec/examples/valid"))
      .filter((f) => f.startsWith("watch-") && f.endsWith(".json"))
      .map((f) => path.join(repoRoot, "spec/examples/valid", f))
  ];

  assert.ok(files.length >= 4);
  for (const filePath of files) {
    const raw = fs.readFileSync(filePath, "utf8").trim();
    const res = parseWatchPayload(raw);
    assert.equal(res.ok, true, `${path.basename(filePath)} failed: ${res.error}`);
    assert.ok(res.byteLen < TARGET_PAYLOAD_BYTES, `${path.basename(filePath)} = ${res.byteLen} B >= 256 B`);
    assert.ok(res.byteLen < MAX_WEAR_ENGINE_BYTES);
  }
});

test("từ chối gói tin vượt quá 1 KB Wear Engine hoặc sai schema", () => {
  const huge = JSON.stringify({ v: 1, spd: 60, lim: 60, lvl: 1, pad: "x".repeat(1100) });
  const resHuge = parseWatchPayload(huge);
  assert.equal(resHuge.ok, false);

  const badLvl = parseWatchPayload(JSON.stringify({ v: 1, spd: 60, lvl: 5 }));
  assert.equal(badLvl.ok, false);

  const badKind = parseWatchPayload(
    JSON.stringify({ v: 1, spd: 60, nxt: { k: "invalid", d: 100 }, lvl: 1 })
  );
  assert.equal(badKind.ok, false);
});

test("formatWatchViewState đổi màu đỏ và rung đúng ngưỡng theo lvl", () => {
  // Lên mức 2 (Warning) -> rung short
  const p2 = parseWatchPayload({ v: 1, spd: 58, lim: 60, nxt: { k: "cam", d: 300, lim: 60 }, lvl: 2 }).payload;
  const v2 = formatWatchViewState(p2, 0, 10_000, 0);
  assert.equal(v2.nextLabel, "Camera");
  assert.equal(v2.nextDistanceText, "300 m");
  assert.equal(v2.vibrateMode, "short");
  assert.equal(v2.hapticAlphabet, "camera_triple");
  assert.deepEqual(v2.vibrateSequenceMs, [80, 60, 80, 60, 80]);

  // Giữ nguyên mức 2 -> không rung lặp ngay lập tức
  const v2Repeat = formatWatchViewState(p2, 2, 10_500, 10_000);
  assert.equal(v2Repeat.vibrateMode, null);
  assert.equal(v2Repeat.hapticAlphabet, "none");

  // Sắp giảm tốc độ -> speed_step_down
  const pSpd = parseWatchPayload({ v: 1, spd: 85, lim: 90, nxt: { k: "spd", d: 220, lim: 60 }, lvl: 2 }).payload;
  const vSpd = formatWatchViewState(pSpd, 0, 11_800, 0);
  assert.equal(vSpd.hapticAlphabet, "speed_step_down");
  assert.deepEqual(vSpd.vibrateSequenceMs, [120, 70, 80]);

  // Ra khỏi khu đông dân cư từ trạng thái bình thường -> soft_single
  const pOut = parseWatchPayload({ v: 1, spd: 50, lim: 50, nxt: { k: "urb_e", d: 180 }, lvl: 1 }).payload;
  const vOut = formatWatchViewState(pOut, 0, 11_900, 0);
  assert.equal(vOut.hapticAlphabet, "soft_single");
  assert.deepEqual(vOut.vibrateSequenceMs, [60]);

  // Vượt tốc độ (lvl 3) -> nền đỏ đậm + rung long + overspeed_double
  const p3 = parseWatchPayload({ v: 1, spd: 72, lim: 60, urb: true, ovt: true, nxt: null, lvl: 3 }).payload;
  const v3 = formatWatchViewState(p3, 2, 12_000, 10_000);
  assert.equal(v3.bgColor, "#8E0000");
  assert.equal(v3.badgeText, "ĐT · Cấm vượt");
  assert.equal(v3.vibrateMode, "long");
  assert.equal(v3.hapticAlphabet, "overspeed_double");
  assert.deepEqual(v3.vibrateSequenceMs, [220, 90, 220]);
});
