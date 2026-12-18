# RoadSense Watch — Huawei Lite Wearable (`dev.roadsense.watch.lite`)

Prototype mặt đồng hồ cảnh báo tốc độ và biển báo cho **Huawei WATCH GT / WATCH FIT** (Lite Wearable, HarmonyOS FA model sử dụng HML/CSS/JS).

## Ràng buộc kiến trúc Lite Wearable

1. **FA Model thuần HML/CSS/JS:** `entry/src/main/js/default/` dùng cú pháp ES5/ES6 cơ bản trong [`payload.js`](entry/src/main/js/default/common/payload.js), không phụ thuộc `Promise`/`async-await` hệ thống.
2. **Không chạy nền:** khi người dùng thoát app về mặt đồng hồ chính, `onDestroy()` chạy và dừng nhận P2P. Khi đó bridge phía điện thoại ([`HuaweiWearEngineAdapter.kt`](../android-wear-bridge/src/main/kotlin/dev/roadsense/wear/huawei/HuaweiWearEngineAdapter.kt)) tự động chuyển cảnh báo `lvl >= 2` sang kênh thông báo mẫu Wear Engine (`NOTIFY`, tối đa 400 ký tự).
3. **Ngân sách gói tin Wear Engine:** giới hạn cứng `< 1024 B`, mục tiêu `< 256 B`; gói tin thực tế từ `spec/examples/` và `gpx-replay` đạt tối đa **90–95 B**.

## Cấu trúc thư mục

- [`config.json`](config.json): cấu hình `bundleName = "dev.roadsense.watch.lite"`, `deviceType = ["liteWearable"]`, `apiVersion` 6, hỗ trợ màn hình tròn `466*466` / `454*454`.
- [`entry/src/main/js/default/common/payload.js`](entry/src/main/js/default/common/payload.js): parse/validate gói `watch-payload` (`MAX_WEAR_ENGINE_BYTES = 1024`) và tính trạng thái hiển thị + ngưỡng rung (`formatWatchViewState`).
- [`entry/src/main/js/default/pages/index/`](entry/src/main/js/default/pages/index/index.hml): giao diện chữ lớn (tốc độ hiện tại, vòng giới hạn, biển sắp tới + khoảng cách, huy hiệu ĐT/Cấm vượt), giữ sáng màn hình bằng `@system.brightness` và rung bằng `@system.vibrator`.
- [`tests/payload.test.mjs`](tests/payload.test.mjs): kiểm thử Node ESM cho parser và state machine UI.

## Kiểm thử nhanh trên máy phát triển

```bash
node --test apps/watch-huawei-lite/tests/*.test.mjs
# hoặc từ thư mục gốc repo:
make test-watch
```

## Build & cài thử lên đồng hồ thật (DevEco Studio)

Môi trường Linux VM hiện tại không có DevEco Studio SDK hay đồng hồ vật lý. Để đóng gói `.hap` và thử trên WATCH GT 3/4/5 hoặc WATCH FIT thật:

1. Mở thư mục `apps/watch-huawei-lite` trong **DevEco Studio** (chọn Lite Wearable API 6 SDK).
2. Tích hợp module JavaScript Wear Engine từ Huawei Developers vào [`index.js`](entry/src/main/js/default/pages/index/index.js) tại `registerWearEngine()` (`P2pClient` + `registerReceiver`), trỏ peer về package app Android kèm chữ ký SHA-256 đã đăng ký trên AppGallery Connect.
3. Ký gói `.hap` bằng keystore test và sideload qua **Huawei Health** (DevEco Assistant) hoặc HDC nếu model hỗ trợ.
4. Đo đạc kích thước HAP, RAM, độ trễ, pin và cập nhật số liệu vào [`docs/HUAWEI-LITE-BENCHMARK.md`](../../docs/HUAWEI-LITE-BENCHMARK.md).
