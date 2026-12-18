/**
 * Mô hình gói tin & state machine thuần TypeScript (tương thích cả HarmonyOS ArkTS và Node 22 strip-types).
 * Tuân thủ chặt `spec/watch-payload.schema.json`.
 */

export const MAX_WEAR_ENGINE_BYTES = 1024;
export const TARGET_PAYLOAD_BYTES = 256;
export const STALE_SIGNAL_MS = 10_000;

export type NextAlertKind =
  | 'spd'
  | 'cam'
  | 'avg'
  | 'urb_s'
  | 'urb_e'
  | 'ovt'
  | 'ovt_e'
  | 'toll'
  | 'rest'
  | 'turn'
  | 'wt';

export interface WatchNextAlert {
  k: NextAlertKind;
  d: number;
  lim?: number | null;
}

export interface WatchPayload {
  v: number;
  spd: number;
  lim: number | null;
  urb?: boolean;
  ovt?: boolean;
  nxt: WatchNextAlert | null;
  lvl: number;
}

export interface ParsePayloadResult {
  ok: boolean;
  payload?: WatchPayload;
  byteLen: number;
  error?: string;
}

export interface ViewStateOptions {
  nowMs: number;
  lastReceivedMs: number;
  prevLvl: number;
  lastHapticMs: number;
  standaloneMode: boolean;
}

export type TactileCue =
  | 'none'
  | 'soft_single'
  | 'speed_step_down'
  | 'camera_triple'
  | 'overspeed_double';

export interface SmartWatchViewState {
  connected: boolean;
  stale: boolean;
  statusLabel: string;
  speedText: string;
  limitText: string;
  backgroundColor: string;
  limitRingColor: string;
  nextTitle: string;
  nextDistanceText: string;
  badgesText: string;
  lvl: number;
  hapticPattern: 'none' | 'light' | 'strong';
  tactileCue: TactileCue;
  pulsePatternMs: number[];
}

const NEXT_LABELS_VI: Record<string, string> = {
  spd: 'Biển tốc độ',
  cam: 'Camera tốc độ',
  avg: 'Đo tốc độ TB',
  urb_s: 'Vào khu ĐT',
  urb_e: 'Hết khu ĐT',
  ovt: 'Cấm vượt',
  ovt_e: 'Hết cấm vượt',
  toll: 'Trạm thu phí',
  rest: 'Trạm dừng nghỉ',
  turn: 'Cấm rẽ/quay',
  wt: 'Hạn chế tải'
};

export function utf8ByteLength(text: string): number {
  let bytes = 0;
  for (let i = 0; i < text.length; i++) {
    const code = text.charCodeAt(i);
    if (code < 0x80) {
      bytes += 1;
    } else if (code < 0x800) {
      bytes += 2;
    } else if (code >= 0xd800 && code <= 0xdbff) {
      bytes += 4;
      i += 1;
    } else {
      bytes += 3;
    }
  }
  return bytes;
}

export function validateWatchPayload(obj: unknown): string | null {
  if (obj === null || typeof obj !== 'object' || Array.isArray(obj)) {
    return 'Payload phải là JSON object';
  }
  const p = obj as Record<string, unknown>;
  if (p.v !== 1) {
    return 'Phiên bản v phải bằng 1';
  }
  if (typeof p.spd !== 'number' || p.spd < 0 || p.spd > 250 || Math.floor(p.spd) !== p.spd) {
    return 'Trường spd không hợp lệ (0..250)';
  }
  if (p.lim !== null && p.lim !== undefined) {
    if (typeof p.lim !== 'number' || p.lim < 5 || p.lim > 120 || Math.floor(p.lim) !== p.lim) {
      return 'Trường lim không hợp lệ (5..120 hoặc null)';
    }
  }
  if (typeof p.lvl !== 'number' || p.lvl < 0 || p.lvl > 3 || Math.floor(p.lvl) !== p.lvl) {
    return 'Trường lvl không hợp lệ (0..3)';
  }
  if (p.nxt !== null && p.nxt !== undefined) {
    if (typeof p.nxt !== 'object' || Array.isArray(p.nxt)) {
      return 'Trường nxt không hợp lệ';
    }
    const nxt = p.nxt as Record<string, unknown>;
    if (typeof nxt.k !== 'string' || !NEXT_LABELS_VI[nxt.k]) {
      return 'Mã nxt.k không hợp lệ';
    }
    if (typeof nxt.d !== 'number' || nxt.d < 0 || nxt.d > 5000 || Math.floor(nxt.d) !== nxt.d) {
      return 'Khoảng cách nxt.d không hợp lệ (0..5000)';
    }
    if (nxt.lim !== null && nxt.lim !== undefined) {
      if (typeof nxt.lim !== 'number' || nxt.lim < 5 || nxt.lim > 120 || Math.floor(nxt.lim) !== nxt.lim) {
        return 'Giá trị nxt.lim không hợp lệ (5..120)';
      }
    }
  }
  return null;
}

export function parseWatchPayload(rawInput: unknown): ParsePayloadResult {
  const rawStr = typeof rawInput === 'string' ? rawInput : JSON.stringify(rawInput);
  const byteLen = utf8ByteLength(rawStr);
  if (byteLen >= MAX_WEAR_ENGINE_BYTES) {
    return {
      ok: false,
      byteLen,
      error: `Vượt giới hạn 1 KB Wear Engine (${byteLen} B)`
    };
  }

  let parsed: unknown;
  try {
    parsed = typeof rawInput === 'string' ? JSON.parse(rawInput) : rawInput;
  } catch {
    return { ok: false, byteLen, error: 'JSON không hợp lệ' };
  }

  const err = validateWatchPayload(parsed);
  if (err !== null) {
    return { ok: false, byteLen, error: err };
  }

  return { ok: true, payload: parsed as WatchPayload, byteLen };
}

export function buildSmartWatchViewState(
  payload: WatchPayload | null,
  opts: ViewStateOptions
): SmartWatchViewState {
  if (payload === null || opts.lastReceivedMs <= 0) {
    return {
      connected: false,
      stale: false,
      statusLabel: opts.standaloneMode ? 'Định vị độc lập (Watch)' : 'Đang chờ điện thoại',
      speedText: '--',
      limitText: '--',
      backgroundColor: '#000000',
      limitRingColor: '#E53935',
      nextTitle: '',
      nextDistanceText: '',
      badgesText: '',
      lvl: 0,
      hapticPattern: 'none',
      tactileCue: 'none',
      pulsePatternMs: []
    };
  }

  const stale = opts.nowMs - opts.lastReceivedMs > STALE_SIGNAL_MS;
  if (stale) {
    return {
      connected: false,
      stale: true,
      statusLabel: 'Mất tín hiệu điện thoại > 10s',
      speedText: '--',
      limitText: payload.lim !== null ? String(payload.lim) : '--',
      backgroundColor: '#121212',
      limitRingColor: '#757575',
      nextTitle: 'Kiểm tra kết nối Bluetooth',
      nextDistanceText: '',
      badgesText: payload.urb === true ? 'ĐT' : '',
      lvl: 0,
      hapticPattern: 'none',
      tactileCue: 'none',
      pulsePatternMs: []
    };
  }

  const lvl = payload.lvl;
  let backgroundColor = '#000000';
  let limitRingColor = '#E53935';
  if (lvl === 3) {
    backgroundColor = '#8E0000';
    limitRingColor = '#FFFFFF';
  } else if (lvl === 2) {
    backgroundColor = '#2B1A00';
  }

  let nextTitle = '';
  let nextDistanceText = '';
  if (payload.nxt !== null && payload.nxt !== undefined) {
    const baseLabel = NEXT_LABELS_VI[payload.nxt.k] ?? payload.nxt.k;
    const limSuffix =
      payload.nxt.lim !== null && payload.nxt.lim !== undefined ? ` (${payload.nxt.lim})` : '';
    nextTitle = `${baseLabel}${limSuffix}`;
    nextDistanceText = `${payload.nxt.d} m`;
  }

  const badges: string[] = [];
  if (payload.urb === true) {
    badges.push('Khu ĐT');
  }
  if (payload.ovt === true) {
    badges.push('Cấm vượt');
  }

  let hapticPattern: 'none' | 'light' | 'strong' = 'none';
  const strongCooldownOk = opts.nowMs - opts.lastHapticMs >= 3000;
  const lightCooldownOk = opts.nowMs - opts.lastHapticMs >= 1500;
  if (lvl === 3 && (opts.prevLvl < 3 || strongCooldownOk)) {
    hapticPattern = 'strong';
  } else if (lvl === 2 && opts.prevLvl < 2 && lightCooldownOk) {
    hapticPattern = 'light';
  }

  const nextKind = payload.nxt?.k;
  let tactileCue: TactileCue = 'none';
  let pulsePatternMs: number[] = [];
  if (hapticPattern === 'strong') {
    tactileCue = 'overspeed_double';
    pulsePatternMs = [220, 90, 220];
  } else if (hapticPattern === 'light') {
    if (nextKind === 'cam' || nextKind === 'avg') {
      tactileCue = 'camera_triple';
      pulsePatternMs = [80, 60, 80, 60, 80];
    } else {
      tactileCue = 'speed_step_down';
      pulsePatternMs = [120, 70, 80];
    }
  } else if (
    (lvl <= 1 && opts.prevLvl >= 2) ||
    (lvl === 1 && opts.prevLvl < 1 && (nextKind === 'urb_e' || nextKind === 'ovt_e'))
  ) {
    tactileCue = 'soft_single';
    pulsePatternMs = [60];
  }

  return {
    connected: true,
    stale: false,
    statusLabel: opts.standaloneMode ? 'Wear Engine + GPS nền' : 'Đã kết nối điện thoại',
    speedText: String(payload.spd),
    limitText: payload.lim !== null && payload.lim !== undefined ? String(payload.lim) : '--',
    backgroundColor,
    limitRingColor,
    nextTitle,
    nextDistanceText,
    badgesText: badges.join(' · '),
    lvl,
    hapticPattern,
    tactileCue,
    pulsePatternMs
  };
}

/**
 * Chính sách bật định vị nền (`BackgroundMode.LOCATION`) trên Smart Wearable:
 * Chỉ bật khi người dùng chủ động chọn chế độ độc lập trong lúc app đang mở.
 */
export class BackgroundLocationPolicyController {
  private active = false;
  private standaloneRequested = false;

  requestStandaloneMode(enabled: boolean): boolean {
    this.standaloneRequested = enabled;
    this.active = enabled;
    return this.active;
  }

  onAbilityForeground(isForeground: boolean): boolean {
    if (!isForeground && !this.standaloneRequested) {
      this.active = false;
    }
    return this.active;
  }

  isBackgroundLocationActive(): boolean {
    return this.active;
  }
}
