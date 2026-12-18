import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

import {
  BackgroundLocationPolicyController,
  buildSmartWatchViewState,
  MAX_WEAR_ENGINE_BYTES,
  parseWatchPayload,
  STALE_SIGNAL_MS
} from "../entry/src/main/ets/common/WatchPayloadModel.ts";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.resolve(__dirname, "../../..");

test("tất cả watch-payload mẫu hợp lệ parse qua WatchPayloadModel.ts và < 256 B", () => {
  const files = [
    path.join(REPO_ROOT, "spec/examples/watch-payload.json"),
    ...fs
      .readdirSync(path.join(REPO_ROOT, "spec/examples/valid"))
      .filter((name) => name.startsWith("watch-") && name.endsWith(".json"))
      .map((name) => path.join(REPO_ROOT, "spec/examples/valid", name))
  ];
  assert.ok(files.length >= 4);

  for (const filePath of files) {
    const raw = fs.readFileSync(filePath, "utf8").trim();
    const parsed = parseWatchPayload(raw);
    assert.equal(parsed.ok, true, `${path.basename(filePath)} failed: ${parsed.error}`);
    assert.ok(parsed.byteLen < 256, `${path.basename(filePath)} exceeded 256 B: ${parsed.byteLen}`);
  }
});

test("từ chối gói tin >= 1024 B hoặc trường sai schema", () => {
  const oversized = JSON.stringify({
    v: 1,
    spd: 60,
    lim: 60,
    nxt: { k: "cam", d: 100 },
    lvl: 2,
    pad: "x".repeat(MAX_WEAR_ENGINE_BYTES)
  });
  assert.equal(parseWatchPayload(oversized).ok, false);
  assert.equal(parseWatchPayload({ v: 2, spd: 50, lim: 50, lvl: 0 }).ok, false);
  assert.equal(parseWatchPayload({ v: 1, spd: 50, lim: 50, nxt: { k: "unknown", d: 10 }, lvl: 1 }).ok, false);
});

test("phát hiện mất tín hiệu > 10 giây (staleness) và tắt nền đỏ vượt tốc độ", () => {
  const payload = { v: 1, spd: 110, lim: 100, nxt: { k: "cam", d: 350, lim: 100 }, lvl: 3 };
  const live = buildSmartWatchViewState(payload, {
    nowMs: 10_000,
    lastReceivedMs: 9_500,
    prevLvl: 2,
    lastHapticMs: 0,
    standaloneMode: false
  });
  assert.equal(live.stale, false);
  assert.equal(live.backgroundColor, "#8E0000");
  assert.equal(live.hapticPattern, "strong");
  assert.equal(live.tactileCue, "overspeed_double");
  assert.deepEqual(live.pulsePatternMs, [220, 90, 220]);

  const camWarn = buildSmartWatchViewState(
    { v: 1, spd: 80, lim: 80, nxt: { k: "cam", d: 300, lim: 80 }, lvl: 2 },
    { nowMs: 12_000, lastReceivedMs: 11_900, prevLvl: 0, lastHapticMs: 0, standaloneMode: false }
  );
  assert.equal(camWarn.tactileCue, "camera_triple");
  assert.deepEqual(camWarn.pulsePatternMs, [80, 60, 80, 60, 80]);

  const staleView = buildSmartWatchViewState(payload, {
    nowMs: 9_500 + STALE_SIGNAL_MS + 500,
    lastReceivedMs: 9_500,
    prevLvl: 3,
    lastHapticMs: 10_000,
    standaloneMode: false
  });
  assert.equal(staleView.stale, true);
  assert.equal(staleView.connected, false);
  assert.equal(staleView.speedText, "--");
  assert.equal(staleView.hapticPattern, "none");
  assert.equal(staleView.tactileCue, "none");
  assert.equal(staleView.backgroundColor, "#121212");
});

test("chính sách BackgroundMode.LOCATION chỉ duy trì khi bật chế độ độc lập", () => {
  const policy = new BackgroundLocationPolicyController();
  assert.equal(policy.isBackgroundLocationActive(), false);
  policy.onAbilityForeground(false);
  assert.equal(policy.isBackgroundLocationActive(), false);

  policy.requestStandaloneMode(true);
  assert.equal(policy.isBackgroundLocationActive(), true);
  policy.onAbilityForeground(false);
  assert.equal(policy.isBackgroundLocationActive(), true);

  policy.requestStandaloneMode(false);
  assert.equal(policy.isBackgroundLocationActive(), false);
});
