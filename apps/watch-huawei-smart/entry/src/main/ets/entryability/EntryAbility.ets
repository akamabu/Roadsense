import UIAbility from '@ohos.app.ability.UIAbility';
import window from '@ohos.window';
import hilog from '@ohos.hilog';
import { BackgroundLocationPolicyController } from '../common/WatchPayloadModel';
import { WearEngineReceiver } from '../services/WearEngineReceiver';

const DOMAIN = 0x0410;
const TAG = 'RoadSenseSmartWatch';

export default class EntryAbility extends UIAbility {
  private readonly bgPolicy = new BackgroundLocationPolicyController();
  private readonly receiver = new WearEngineReceiver();

  onCreate(): void {
    hilog.info(DOMAIN, TAG, 'EntryAbility onCreate');
  }

  onWindowStageCreate(windowStage: window.WindowStage): void {
    AppStorage.setOrCreate('wearReceiver', this.receiver);
    AppStorage.setOrCreate('bgPolicy', this.bgPolicy);
    windowStage.loadContent('pages/Index', (err) => {
      if (err && err.code) {
        hilog.error(DOMAIN, TAG, 'Failed to load Index: %{public}s', JSON.stringify(err));
      }
    });
  }

  onForeground(): void {
    this.bgPolicy.onAbilityForeground(true);
  }

  onBackground(): void {
    const keepBg = this.bgPolicy.onAbilityForeground(false);
    hilog.info(DOMAIN, TAG, 'onBackground keepStandaloneLocation=%{public}s', String(keepBg));
  }
}
