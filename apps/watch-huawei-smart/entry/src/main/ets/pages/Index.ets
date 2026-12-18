import vibrator from '@ohos.vibrator';
import {
  BackgroundLocationPolicyController,
  buildSmartWatchViewState,
  SmartWatchViewState
} from '../common/WatchPayloadModel';
import { WearEngineReceiver } from '../services/WearEngineReceiver';

@Entry
@Component
struct Index {
  @State view: SmartWatchViewState = buildSmartWatchViewState(null, {
    nowMs: 0,
    lastReceivedMs: 0,
    prevLvl: 0,
    lastHapticMs: 0,
    standaloneMode: false
  });
  @State standaloneEnabled: boolean = false;
  private timerId: number = -1;

  aboutToAppear(): void {
    const receiver = AppStorage.get<WearEngineReceiver>('wearReceiver');
    if (receiver) {
      receiver.subscribe((nextView: SmartWatchViewState) => {
        this.view = nextView;
        this.triggerHaptic(nextView.hapticPattern);
      });
    }
    this.timerId = setInterval(() => {
      const rx = AppStorage.get<WearEngineReceiver>('wearReceiver');
      if (rx) {
        this.view = rx.refreshTick(Date.now());
      }
    }, 1000);
  }

  aboutToDisappear(): void {
    if (this.timerId !== -1) {
      clearInterval(this.timerId);
      this.timerId = -1;
    }
  }

  private triggerHaptic(pattern: 'none' | 'light' | 'strong'): void {
    if (pattern === 'none') {
      return;
    }
    const durationMs = pattern === 'strong' ? 350 : 120;
    try {
      vibrator.startVibration(
        { type: 'time', duration: durationMs },
        { id: 0, usage: 'alarm' }
      );
    } catch (_err) {
      // Môi trường preview không có phần cứng rung
    }
  }

  build() {
    Column({ space: 6 }) {
      Text(this.view.statusLabel)
        .fontSize(12)
        .fontColor(this.view.stale ? '#FFAB40' : '#90CAF9')

      Row({ space: 12 }) {
        Column() {
          Text(this.view.speedText)
            .fontSize(48)
            .fontWeight(FontWeight.Bold)
            .fontColor('#FFFFFF')
          Text('km/h')
            .fontSize(12)
            .fontColor('#B0BEC5')
        }

        Column() {
          Text(this.view.limitText)
            .fontSize(26)
            .fontWeight(FontWeight.Bold)
            .fontColor('#111111')
        }
        .width(64)
        .height(64)
        .borderRadius(32)
        .backgroundColor('#FFFFFF')
        .borderWidth(5)
        .borderColor(this.view.limitRingColor)
        .justifyContent(FlexAlign.Center)
      }
      .alignItems(VerticalAlign.Center)

      if (this.view.nextTitle !== '') {
        Text(`${this.view.nextTitle} • ${this.view.nextDistanceText}`)
          .fontSize(14)
          .fontColor('#FFD54F')
          .textAlign(TextAlign.Center)
      }

      if (this.view.badgesText !== '') {
        Text(this.view.badgesText)
          .fontSize(12)
          .fontColor('#80CBC4')
      }

      Toggle({ type: ToggleType.Switch, isOn: this.standaloneEnabled })
        .onChange((isOn: boolean) => {
          this.standaloneEnabled = isOn;
          const policy = AppStorage.get<BackgroundLocationPolicyController>('bgPolicy');
          policy?.requestStandaloneMode(isOn);
          const rx = AppStorage.get<WearEngineReceiver>('wearReceiver');
          rx?.setStandaloneMode(isOn);
        })

      Text('© OpenStreetMap')
        .fontSize(10)
        .fontColor('#90A4AE')
    }
    .width('100%')
    .height('100%')
    .backgroundColor(this.view.backgroundColor)
    .justifyContent(FlexAlign.Center)
    .alignItems(HorizontalAlign.Center)
    .padding(12)
  }
}
