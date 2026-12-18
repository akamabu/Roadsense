# RoadSense iOS App & `RoadSenseKit`

Bộ khung ứng dụng iOS (SwiftUI + `CoreLocation` + `AVSpeechSynthesizer` + `WatchConnectivity` + `ActivityKit`) dùng chung lõi Rust [`roadsense-ffi`](../../core/roadsense-ffi/README.md) thông qua Swift Package [`RoadSenseKit`](RoadSenseKit/Package.swift).

## Quy tắc App Store & kiến trúc Apple

- **Chạy nền hợp lệ (`CLBackgroundActivitySession`):** App iPhone dùng `CLLocationManager` với `activityType = .automotiveNavigation` kết hợp `CLBackgroundActivitySession` (iOS 17+). **Không dùng** `HKWorkoutSession` hay `WKExtendedRuntimeSession` để giữ ứng dụng dẫn đường chạy nền (dễ bị từ chối khi xét duyệt App Store).
- **Smart Stack trên Apple Watch:** [`RoadSenseLiveActivity.swift`](WidgetExtension/RoadSenseLiveActivity.swift) khai báo `.supplementalActivityFamilies([.small])` giúp đồng hồ hiển thị tốc độ/giới hạn/biển sắp tới tự động trên Smart Stack mà không phải tự giữ GPS trên đồng hồ.
- **Nhất quán C ABI header:** [`RoadSenseKit/Sources/CRoadSenseFFI/include/roadsense_ffi.h`](RoadSenseKit/Sources/CRoadSenseFFI/include/roadsense_ffi.h) được kiểm tra bằng `diff -u` giống hệt file gốc tại `core/roadsense-ffi/include/roadsense_ffi.h`.
- **FFI mở rộng & Haptic Alphabet:** [`RoadSenseEngineBridge.swift`](RoadSenseKit/Sources/RoadSenseKit/RoadSenseEngineBridge.swift) cung cấp `setLane`, `setWetRoad`, `safeDistanceM`, và `NativeAverageSpeedZone`; [`HapticThrottle.swift`](RoadSenseKit/Sources/RoadSenseKit/HapticThrottle.swift) bổ sung bộ ngôn ngữ rung `TactilePattern` (`soft_single`, `speed_step_down`, `camera_triple`, `overspeed_double`) vẫn giữ khoảng nghỉ tối thiểu `>= 100 ms`.

## Biên dịch và kiểm thử (`RoadSenseKit` live Rust FFI)

Swift Package [`RoadSenseKit`](RoadSenseKit/Package.swift) liên kết trực tiếp thư viện động `roadsense_ffi` thông qua module hệ thống `CRoadSenseFFI` và được kiểm thử tự động trên runner `macos-15` trong job `macos-apple-kit` của CI:

```bash
cargo build -p roadsense-ffi
LIBRARY_PATH="$(pwd)/target/debug" DYLD_LIBRARY_PATH="$(pwd)/target/debug" \
swift test --package-path apps/ios/RoadSenseKit \
  -Xlinker -L"$(pwd)/target/debug" -Xlinker -lroadsense_ffi -Xlinker -rpath -Xlinker "$(pwd)/target/debug"
```

Lưu ý: VM Linux không có Xcode/watchOS SDK; build app iOS/watchOS đầy đủ lên thiết bị thật hoặc TestFlight vẫn cần macOS cục bộ có Xcode 15+ và tài khoản Apple Developer ($99/năm).

```bash
chmod +x apps/ios/scripts/build-xcframework.sh
./apps/ios/scripts/build-xcframework.sh
```
