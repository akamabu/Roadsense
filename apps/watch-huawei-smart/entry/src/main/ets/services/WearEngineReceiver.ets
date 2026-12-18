import {
  buildSmartWatchViewState,
  parseWatchPayload,
  SmartWatchViewState,
  WatchPayload
} from '../common/WatchPayloadModel';

export type ViewStateListener = (state: SmartWatchViewState) => void;

/**
 * Lớp điều phối Wear Engine Stage Model trên Huawei WATCH 3/4/5 / Ultimate.
 * Trong DevEco Studio, gắn `@hms.core.wearEngine` (`wearEngine.getP2pClient(context)`)
 * vào hàm `attachP2pClient` để chuyển thẳng chuỗi JSON nhận được vào `onRawPayload`.
 */
export class WearEngineReceiver {
  private lastPayload: WatchPayload | null = null;
  private lastReceivedMs = 0;
  private lastLvl = 0;
  private lastHapticMs = 0;
  private standaloneMode = false;
  private listeners: ViewStateListener[] = [];

  subscribe(listener: ViewStateListener): void {
    this.listeners.push(listener);
  }

  setStandaloneMode(enabled: boolean): void {
    this.standaloneMode = enabled;
  }

  onRawPayload(rawJson: string, nowMs: number = Date.now()): SmartWatchViewState | null {
    const res = parseWatchPayload(rawJson);
    if (!res.ok || !res.payload) {
      return null;
    }
    this.lastPayload = res.payload;
    this.lastReceivedMs = nowMs;

    const view = buildSmartWatchViewState(this.lastPayload, {
      nowMs,
      lastReceivedMs: this.lastReceivedMs,
      prevLvl: this.lastLvl,
      lastHapticMs: this.lastHapticMs,
      standaloneMode: this.standaloneMode
    });
    this.lastLvl = view.lvl;
    if (view.hapticPattern !== 'none') {
      this.lastHapticMs = nowMs;
    }
    for (const listener of this.listeners) {
      listener(view);
    }
    return view;
  }

  refreshTick(nowMs: number = Date.now()): SmartWatchViewState {
    const view = buildSmartWatchViewState(this.lastPayload, {
      nowMs,
      lastReceivedMs: this.lastReceivedMs,
      prevLvl: this.lastLvl,
      lastHapticMs: this.lastHapticMs,
      standaloneMode: this.standaloneMode
    });
    for (const listener of this.listeners) {
      listener(view);
    }
    return view;
  }
}
