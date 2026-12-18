# RoadSense Android App (`dev.roadsense.android`)

Ứng dụng Android (Kotlin + Material 3) đóng vai trò **thiết bị trung tâm**: giữ GPS nền, nạp gói dữ liệu tỉnh offline (`province-pack`), chạy lõi Rust qua JNI ([`RoadSenseNativeBridge`](app/src/main/kotlin/dev/roadsense/android/core/RoadSenseNativeBridge.kt)), phát giọng nói tiếng Việt và đẩy trạng thái sang đồng hồ Huawei qua `:wear-bridge`.

## Cấu trúc module Gradle

- `settings.gradle.kts`: khai báo multi-module `:app` và `:wear-bridge` (`../android-wear-bridge`).
- `app/src/main/kotlin/dev/roadsense/android/`:
  - [`core/RoadSenseNativeBridge.kt`](app/src/main/kotlin/dev/roadsense/android/core/RoadSenseNativeBridge.kt): JNI `external` functions khớp với `core/roadsense-ffi/src/jni_bridge.rs`.
  - [`data/ProvincePackManager.kt`](app/src/main/kotlin/dev/roadsense/android/data/ProvincePackManager.kt) & [`data/ProvinceCatalogClient.kt`](app/src/main/kotlin/dev/roadsense/android/data/ProvinceCatalogClient.kt): xác thực `manifest.json`, SHA-256 của gói tỉnh theo `catalog.json` 34 tỉnh, và hiển thị `ATTRIBUTION.txt`.
  - `app/src/main/assets/demo/`: gói GPX + GeoJSON mẫu (`ct01-*`, `r420-*`) để test ngay trên thiết bị mà không cần tự sao chép file thủ công.
  - `app/src/foss/` & `app/src/huawei/`: tách biệt flavor thuần nguồn mở (`foss`) với flavor liên kết trực tiếp `com.huawei.hms:wearengine:5.0.3.304` (`HuaweiHmsWearEngineTransport` trong `huawei`).
  - [`drive/GpxTrackParser.kt`](app/src/main/kotlin/dev/roadsense/android/drive/GpxTrackParser.kt) & [`drive/FreeDriveController.kt`](app/src/main/kotlin/dev/roadsense/android/drive/FreeDriveController.kt): phát lại GPX và điều phối vòng lặp Lái tự do.
  - [`drive/VoiceAlertSpeaker.kt`](app/src/main/kotlin/dev/roadsense/android/drive/VoiceAlertSpeaker.kt): phát cảnh báo giọng nói tiếng Việt qua `TextToSpeech`.
  - [`service/FreeDriveForegroundService.kt`](app/src/main/kotlin/dev/roadsense/android/service/FreeDriveForegroundService.kt): `ForegroundService` loại `location` chạy nền liên tục khi lái xe.
  - [`ui/MainActivity.kt`](app/src/main/kotlin/dev/roadsense/android/ui/MainActivity.kt): giao diện HUD tương phản cao, chọn nhóm xe Thông tư 38/2024, ghi nguồn `© OpenStreetMap contributors (ODbL 1.0)`.

## Kiểm thử và biên dịch (đã chạy trên VM & CI `android-ndk-and-apks`)

```bash
./apps/android/scripts/build-rust-jni.sh
make test-android
```

- `build-rust-jni.sh`: dùng Android NDK biên dịch chéo `libroadsense_ffi.so` cho `arm64-v8a` và `x86_64` vào `app/src/main/jniLibs/`.
- `:wear-bridge:test`: JUnit kiểm tra mã hóa gói `< 256 B`, giới hạn `< 1024 B`, điều phối P2P và kênh dự phòng `NOTIFY <= 400` ký tự.
- `:app:testFossDebugUnitTest` & `:app:testHuaweiDebugUnitTest`: tải `target/debug/libroadsense_ffi.so` qua JNI trên JVM thật và kiểm thử `ProvinceCatalogClient` + GPX `01-expressway-ct01` / `03-urban-boundary-r420`.
- `:app:assembleFossDebug` & `:app:assembleHuaweiDebug`: đóng gói hai APK nhúng đủ `lib/arm64-v8a/libroadsense_ffi.so` và `lib/x86_64/libroadsense_ffi.so`.

## Lưu ý phát hành trên thiết bị thật

1. Đăng ký SHA-256 của keystore release và xin quyền `DEVICE_MANAGER` / `NOTIFY` trên Huawei AppGallery Connect cho flavor `huawei`.
2. Flavor `foss` có thể phân phối độc lập trên GitHub Releases / F-Droid không kèm SDK độc quyền.
