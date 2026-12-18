# RoadSense Android App (`dev.roadsense.android`)

Ứng dụng Android (Kotlin + Material 3) đóng vai trò **thiết bị trung tâm**: giữ GPS nền, nạp gói dữ liệu tỉnh offline (`province-pack`), chạy lõi Rust qua JNI ([`RoadSenseNativeBridge`](app/src/main/kotlin/dev/roadsense/android/core/RoadSenseNativeBridge.kt)), phát giọng nói tiếng Việt và đẩy trạng thái sang đồng hồ Huawei qua `:wear-bridge`.

## Cấu trúc module Gradle

- `settings.gradle.kts`: khai báo multi-module `:app` và `:wear-bridge` (`../android-wear-bridge`).
- `app/src/main/kotlin/dev/roadsense/android/`:
  - [`core/RoadSenseNativeBridge.kt`](app/src/main/kotlin/dev/roadsense/android/core/RoadSenseNativeBridge.kt): JNI `external` functions khớp với `core/roadsense-ffi/src/jni_bridge.rs`.
  - [`data/ProvincePackManager.kt`](app/src/main/kotlin/dev/roadsense/android/data/ProvincePackManager.kt): xác thực `manifest.json`, SHA-256 của `roads.geojson.gz`/`signs.geojson.gz` và `ATTRIBUTION.txt`.
  - [`drive/GpxTrackParser.kt`](app/src/main/kotlin/dev/roadsense/android/drive/GpxTrackParser.kt) & [`drive/FreeDriveController.kt`](app/src/main/kotlin/dev/roadsense/android/drive/FreeDriveController.kt): phát lại GPX và điều phối vòng lặp Lái tự do.
  - [`drive/VoiceAlertSpeaker.kt`](app/src/main/kotlin/dev/roadsense/android/drive/VoiceAlertSpeaker.kt): phát cảnh báo giọng nói tiếng Việt qua `TextToSpeech`.
  - [`service/FreeDriveForegroundService.kt`](app/src/main/kotlin/dev/roadsense/android/service/FreeDriveForegroundService.kt): `ForegroundService` loại `location` chạy nền liên tục khi lái xe.
  - [`ui/MainActivity.kt`](app/src/main/kotlin/dev/roadsense/android/ui/MainActivity.kt): giao diện HUD tương phản cao, chọn nhóm xe Thông tư 38/2024, ghi nguồn `© OpenStreetMap contributors (ODbL 1.0)`.

## Kiểm thử và biên dịch (đã chạy trên CI/VM)

```bash
cargo build -p roadsense-ffi
gradle -p apps/android :wear-bridge:test :app:testDebugUnitTest :app:assembleDebug
```

- `:wear-bridge:test`: JUnit kiểm tra mã hóa gói `< 256 B`, giới hạn `< 1024 B`, điều phối P2P và kênh dự phòng `NOTIFY <= 400` ký tự.
- `:app:testDebugUnitTest`: tải trực tiếp `target/debug/libroadsense_ffi.so` qua JNI trên JVM thật và chạy lại kịch bản GPX `01-expressway-ct01` và `03-urban-boundary-r420`.
- `:app:assembleDebug`: đóng gói APK debug (`app/build/outputs/apk/debug/app-debug.apk`).

## Đóng gói thư viện native cho thiết bị Android thật

Do môi trường CI Linux tiêu chuẩn chưa cài sẵn Android NDK, file APK debug trên CI chưa nhúng `.so` theo từng ABI. Trước khi cài APK lên điện thoại thật:

1. Cài Android NDK + `cargo-ndk`, sau đó biên dịch `libroadsense_ffi.so`:
   ```bash
   cargo ndk -t arm64-v8a -t armeabi-v7a -t x86_64 -o apps/android/app/src/main/jniLibs build --release -p roadsense-ffi
   ```
2. Gắn Huawei Wear Engine AAR (`com.huawei.hms:wearengine`) vào module đồng hồ thật (thay thế `AndroidStubWearEngineTransport` trong `MainActivity.kt`) và đăng ký chữ ký SHA-256 trên AppGallery Connect.
