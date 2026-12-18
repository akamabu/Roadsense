# RoadSense Android App (`dev.roadsense.android`)

Ứng dụng Android (Kotlin + Material 3) đóng vai trò **thiết bị trung tâm**: giữ GPS nền, nạp gói dữ liệu tỉnh offline (`province-pack`), chạy lõi Rust qua JNI ([`RoadSenseNativeBridge`](app/src/main/kotlin/dev/roadsense/android/core/RoadSenseNativeBridge.kt)), phát giọng nói tiếng Việt và đẩy trạng thái sang đồng hồ Huawei qua `:wear-bridge`.

## Cấu trúc module Gradle

- `settings.gradle.kts`: khai báo multi-module `:app` và `:wear-bridge` (`../android-wear-bridge`).
- `app/src/main/kotlin/dev/roadsense/android/`:
  - [`core/RoadSenseNativeBridge.kt`](app/src/main/kotlin/dev/roadsense/android/core/RoadSenseNativeBridge.kt): JNI `external` functions khớp với `core/roadsense-ffi/src/jni_bridge.rs` (gồm cả `nativeTripScorecardJson` và `nativeExportAnonymizedGpx`).
  - [`data/ProvincePackRepository.kt`](app/src/main/kotlin/dev/roadsense/android/data/ProvincePackRepository.kt), [`data/AutoProvinceSwitcher.kt`](app/src/main/kotlin/dev/roadsense/android/data/AutoProvinceSwitcher.kt), [`data/MapStyleValidator.kt`](app/src/main/kotlin/dev/roadsense/android/data/MapStyleValidator.kt) & [`data/QuickPinModerationUploader.kt`](app/src/main/kotlin/dev/roadsense/android/data/QuickPinModerationUploader.kt): tải gói tỉnh qua HTTPS kèm kiểm tra SHA-256 nguyên tử, tự chuyển gói tỉnh khi qua biên giới (hysteresis vùng đệm 500 m), xác thực nhãn chủ quyền Hoàng Sa/Trường Sa/Biển Đông, và đẩy Quick Pin lên máy chủ kiểm duyệt (bắt buộc làm mờ biển số/mặt).
  - [`service/FloatingBubbleHudService.kt`](app/src/main/kotlin/dev/roadsense/android/service/FloatingBubbleHudService.kt): bong bóng HUD nổi (`TYPE_APPLICATION_OVERLAY`) hiển thị đè trên Google Maps/Grab.
  - `app/src/main/assets/{demo/,map-style-vn.json,provinces-vn-34.json}`: style chủ quyền, danh mục 34 tỉnh/thành hợp nhất và bộ GPX + GeoJSON mẫu chạy ngay không cần mạng.
  - `app/src/foss/` & `app/src/huawei/`: tách biệt flavor thuần nguồn mở (`foss`) với flavor liên kết trực tiếp `com.huawei.hms:wearengine:5.0.3.304`.
  - [`drive/GpxTrackParser.kt`](app/src/main/kotlin/dev/roadsense/android/drive/GpxTrackParser.kt), [`drive/FreeDriveController.kt`](app/src/main/kotlin/dev/roadsense/android/drive/FreeDriveController.kt) & [`drive/VoiceAlertSpeaker.kt`](app/src/main/kotlin/dev/roadsense/android/drive/VoiceAlertSpeaker.kt): phát lại GPX, lọc theo làn, đường trơn/mưa, đo tốc độ trung bình đoạn và TTS tiếng Việt.
  - [`ui/TacticalMapView.kt`](app/src/main/kotlin/dev/roadsense/android/ui/TacticalMapView.kt), [`ui/CarHudPresenter.kt`](app/src/main/kotlin/dev/roadsense/android/ui/CarHudPresenter.kt), [`ui/ProvinceManagerActivity.kt`](app/src/main/kotlin/dev/roadsense/android/ui/ProvinceManagerActivity.kt), [`ui/QuickPinReviewActivity.kt`](app/src/main/kotlin/dev/roadsense/android/ui/QuickPinReviewActivity.kt) & [`ui/MainActivity.kt`](app/src/main/kotlin/dev/roadsense/android/ui/MainActivity.kt): bản đồ chiến thuật offline phân tầng cầu vượt/tầng trệt, chế độ Picture-in-Picture & Car Mode, HUD Kính lái (`scaleX = -1f`), Coast-Down Arc, Tổng kết an toàn & xuất GPX ẩn danh.

## Kiểm thử và biên dịch (đã chạy trên VM & CI `android-ndk-and-apks`)

```bash
./apps/android/scripts/build-rust-jni.sh
make test-android
```

- `build-rust-jni.sh`: dùng Android NDK biên dịch chéo `libroadsense_ffi.so` cho `arm64-v8a` và `x86_64` vào `app/src/main/jniLibs/`.
- `:wear-bridge:test`: JUnit kiểm tra mã hóa gói `< 256 B`, giới hạn `< 1024 B`, điều phối P2P và kênh dự phòng `NOTIFY <= 400` ký tự.
- `:app:testFossDebugUnitTest` & `:app:testHuaweiDebugUnitTest`: tải `target/debug/libroadsense_ffi.so` qua JNI trên JVM thật và kiểm thử `ProvinceCatalogClient`, GPX golden replay, [`QuickPinAndCraftsmanshipTest.kt`](app/src/test/kotlin/dev/roadsense/android/QuickPinAndCraftsmanshipTest.kt), và [`RealWorldFeaturesTest.kt`](app/src/test/kotlin/dev/roadsense/android/RealWorldFeaturesTest.kt).
- `:app:assembleFossDebug` & `:app:assembleHuaweiDebug`: đóng gói hai APK nhúng đủ `lib/arm64-v8a/libroadsense_ffi.so` và `lib/x86_64/libroadsense_ffi.so`.

## Lưu ý phát hành trên thiết bị thật

1. Đăng ký SHA-256 của keystore release và xin quyền `DEVICE_MANAGER` / `NOTIFY` trên Huawei AppGallery Connect cho flavor `huawei`.
2. Flavor `foss` có thể phân phối độc lập trên GitHub Releases / F-Droid không kèm SDK độc quyền.
