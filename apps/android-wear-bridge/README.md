# RoadSense Android Wear Engine Bridge

Cầu nối Kotlin phía ứng dụng Android để chuyển `WatchPayload` từ `roadsense-core` sang đồng hồ Huawei qua **Huawei Wear Engine SDK**.

## Các thành phần đã có

- [`WatchPayloadCodec.kt`](src/main/kotlin/dev/roadsense/wear/huawei/WatchPayloadCodec.kt):
  - Mô hình `WatchPayload` / `WatchNextAlert` khớp `spec/watch-payload.schema.json`.
  - `encodeMinifiedJson()` xuất JSON nén, kiểm tra chặt giới hạn cứng `< 1024 B` và cờ `isWithinTargetBudget()` (`< 256 B`).
  - `formatFallbackNotification()` sinh thông báo mẫu tiếng Việt `<= 400` ký tự cho kênh `NOTIFY`.
- [`HuaweiWearEngineAdapter.kt`](src/main/kotlin/dev/roadsense/wear/huawei/HuaweiWearEngineAdapter.kt):
  - Ưu tiên gửi P2P (`pingWatchApp` + `sendP2pBytes`) khi app Lite Wearable (`dev.roadsense.watch.lite`) đang mở.
  - Tự động chuyển sang kênh dự phòng `NOTIFY` (kèm cooldown chống spam 8 giây) khi app đồng hồ bị đóng/hủy và mức cảnh báo `lvl >= 2`.

## Tích hợp Huawei Wear Engine SDK trong Android Studio / Gradle

Môi trường build offline chưa chứa AAR đóng nguồn của Huawei nên phần giao tiếp HMS được tách sau interface `WearEngineTransport`. Khi tích hợp vào module app Android thật:

1. Khai báo repository Huawei Maven trong `settings.gradle.kts` / `build.gradle.kts`:
   - `maven { url = uri("https://developer.huawei.com/repo/") }`
2. Thêm dependency `com.huawei.hms:wearengine:<version>` (kiểm tra phiên bản mới nhất trên Huawei Developers / AppGallery Connect).
3. Khởi tạo các client từ `HiWear`:
   - `HiWear.getAuthClient(activity)` xin quyền `Permission.DEVICE_MANAGER` và `Permission.NOTIFY` trước khi gọi `DeviceClient` / `P2pClient` / `NotifyClient`.
   - `HiWear.getDeviceClient(context).bondedDevices` để tìm đồng hồ đang ghép đôi và kết nối qua Huawei Health.
   - `HiWear.getP2pClient(context)` đặt `setPeerPkgName("dev.roadsense.watch.lite")` và `setPeerFingerPrint("<SHA256_CUA_APP_DONG_HO>")`, sau đó gọi `ping(...)` và `send(...)`.
   - `HiWear.getNotifyClient(context).notify(...)` dùng `NotificationTemplate` của phiên bản SDK đã chọn khi `ping` thất bại (app Lite Wearable không mở).

## Yêu cầu trên AppGallery Connect

Xem checklist chi tiết ở [docs/ARCHITECTURE.md](../../docs/ARCHITECTURE.md#đăng-ký-wear-engine-huawei):
- Xác minh danh tính HUAWEI ID.
- Xin quyền `DEVICE_MANAGER` và `NOTIFY`.
- Đăng ký SHA-256 certificate fingerprint cho app Android và `dev.roadsense.watch.lite`.

## Trạng thái kiểm thử

- Mã Kotlin được biên dịch và kiểm thử bằng Gradle + JUnit 4 (`gradle -p apps/android :wear-bridge:test`):
  - [`WatchPayloadCodecTest.kt`](src/test/kotlin/dev/roadsense/wear/huawei/WatchPayloadCodecTest.kt): kiểm tra 11 mã `nxt.k`, ngân sách `< 256 B`, giới hạn cứng `< 1024 B`, từ chối trường sai schema và định dạng thông báo dự phòng tiếng Việt `<= 400` ký tự.
  - [`HuaweiWearEngineAdapterTest.kt`](src/test/kotlin/dev/roadsense/wear/huawei/HuaweiWearEngineAdapterTest.kt): kiểm tra cache `ping`, tự chuyển sang `NOTIFY` khi app đồng hồ đóng (`lvl >= 2`), bỏ qua `lvl < 2`, cooldown 8 giây và vượt ngưỡng khi tăng từ `lvl=2` lên `lvl=3`.
- Tích hợp end-to-end với lõi Rust qua JNI được kiểm thử tại `:app:testDebugUnitTest` ([`RoadSenseJniEndToEndTest.kt`](../android/app/src/test/kotlin/dev/roadsense/android/RoadSenseJniEndToEndTest.kt)).
- Gắn AAR chính thức `com.huawei.hms:wearengine` và đo trên đồng hồ Huawei vật lý tiếp tục theo dõi tại Issue #9.
