# RoadSense Watch — Huawei Smart Wearable (ArkTS Stage Model)

Prototype mặt đồng hồ cho dòng **Huawei WATCH 3 / 4 / 5 / Ultimate** sử dụng **HarmonyOS Stage Model (ArkTS)**. Khác với dòng Lite Wearable (`apps/watch-huawei-lite`), Smart Wearable cho phép chạy nền `backgroundModes: ["location"]`, tuy nhiên RoadSense vẫn **ưu tiên nhận dữ liệu từ điện thoại** qua Wear Engine P2P và chỉ bật GPS độc lập trên đồng hồ khi người lái chủ động bật công tắc.

## Thành phần

- [`AppScope/app.json5`](AppScope/app.json5): `bundleName = "dev.roadsense.watch.smart"`.
- [`entry/src/main/module.json5`](entry/src/main/module.json5): khai báo `deviceTypes: ["wearable"]`, `backgroundModes: ["location"]` và quyền `KEEP_BACKGROUND_RUNNING`, `VIBRATE`, `LOCATION`.
- [`entry/src/main/ets/common/WatchPayloadModel.ts`](entry/src/main/ets/common/WatchPayloadModel.ts): parser gói `watch-payload` (`< 1024 B`), tính trạng thái hiển thị OLED, cơ chế phát hiện mất tín hiệu điện thoại `> 10 giây` (`STALE_SIGNAL_MS = 10_000`) và `BackgroundLocationPolicyController`.
- [`entry/src/main/ets/services/WearEngineReceiver.ets`](entry/src/main/ets/services/WearEngineReceiver.ets) & [`entryability/EntryAbility.ets`](entry/src/main/ets/entryability/EntryAbility.ets): vòng đời Stage Model nhận payload và cập nhật UI.
- [`entry/src/main/ets/pages/Index.ets`](entry/src/main/ets/pages/Index.ets): giao diện ArkTS hiển thị tốc độ, biển giới hạn tròn, cảnh báo rung `light`/`strong`, nút bật chế độ độc lập và `© OpenStreetMap`.

## Kiểm thử nhanh logic (Node 22)

```bash
node --experimental-strip-types --test apps/watch-huawei-smart/tests/*.test.mjs
# hoặc từ thư mục gốc:
make test-watch
```

## Build & chạy trên thiết bị thật (DevEco Studio)

Môi trường Linux VM không có DevEco Studio HarmonyOS SDK hay đồng hồ vật lý. Khi mở project trên **DevEco Studio**:
1. Gắn `@hms.core.wearEngine` vào `WearEngineReceiver.ets` (xem hướng dẫn đăng ký SHA-256 và quyền tại [`docs/ARCHITECTURE.md`](../../docs/ARCHITECTURE.md)).
2. Đóng gói `.hap` và thử nghiệm thực tế trên WATCH 3/4/5 / Ultimate.
