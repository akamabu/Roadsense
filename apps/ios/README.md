# RoadSense iOS App & `RoadSenseKit`

Bộ khung ứng dụng iOS (SwiftUI + `CoreLocation` + `AVSpeechSynthesizer` + `WatchConnectivity` + `ActivityKit`) dùng chung lõi Rust [`roadsense-ffi`](../../core/roadsense-ffi/README.md) thông qua Swift Package [`RoadSenseKit`](RoadSenseKit/Package.swift).

## Quy tắc App Store & kiến trúc Apple

- **Chạy nền hợp lệ (`CLBackgroundActivitySession`):** App iPhone dùng `CLLocationManager` với `activityType = .automotiveNavigation` kết hợp `CLBackgroundActivitySession` (iOS 17+). **Không dùng** `HKWorkoutSession` hay `WKExtendedRuntimeSession` để giữ ứng dụng dẫn đường chạy nền (dễ bị từ chối khi xét duyệt App Store).
- **Smart Stack trên Apple Watch:** [`RoadSenseLiveActivity.swift`](WidgetExtension/RoadSenseLiveActivity.swift) khai báo `.supplementalActivityFamilies([.small])` giúp đồng hồ hiển thị tốc độ/giới hạn/biển sắp tới tự động trên Smart Stack mà không phải tự giữ GPS trên đồng hồ.
- **Nhất quán C ABI header:** [`RoadSenseKit/Sources/CRoadSenseFFI/include/roadsense_ffi.h`](RoadSenseKit/Sources/CRoadSenseFFI/include/roadsense_ffi.h) được kiểm tra bằng `diff -u` giống hệt file gốc tại `core/roadsense-ffi/include/roadsense_ffi.h`.
- **FFI mở rộng & Haptic Alphabet:** [`RoadSenseEngineBridge.swift`](RoadSenseKit/Sources/RoadSenseKit/RoadSenseEngineBridge.swift) hỗ trợ phân tầng cầu vượt (`roadLayer`, `onElevatedWay`), `setLane`, `setWetRoad`, `safeDistanceM`, `NativeCoastDownAdvisory`, `NativeTripScorecard` và `exportAnonymizedGpx`; [`QuickPinDraft.swift`](RoadSenseKit/Sources/RoadSenseKit/QuickPinDraft.swift) quản lý hàng đợi ghim nhanh kèm rào cản làm mờ riêng tư Luật 91/2025/QH15; [`HapticThrottle.swift`](RoadSenseKit/Sources/RoadSenseKit/HapticThrottle.swift) bổ sung từ vựng rung `TactilePattern` (`soft_single`, `speed_step_down`, `camera_triple`, `overspeed_double`) với khoảng nghỉ `>= 100 ms`.
- **Đồng bộ trải nghiệm lái & XcodeGen:** [`FreeDriveView.swift`](App/FreeDriveView.swift) và [`QcvnSignViews.swift`](App/QcvnSignViews.swift) hiển thị biển QCVN 41, thanh `CoastDownArcGauge`, HUD Kính lái, chế độ *Chỉ Watch (Gia đình ngủ)*, Quick Pin và bảng Tổng kết an toàn; đồng hồ [`WatchDashboardView.swift`](../watch-apple/WatchDashboardView.swift) cảnh báo khi mất tín hiệu iPhone `> 10 s`; manifest [`project.yml`](project.yml) sinh project Xcode qua `xcodegen generate`.

## Biên dịch và kiểm thử (`RoadSenseKit` live Rust FFI)

Swift Package [`RoadSenseKit`](RoadSenseKit/Package.swift) liên kết trực tiếp thư viện động `roadsense_ffi` thông qua module hệ thống `CRoadSenseFFI` và được kiểm thử tự động trên runner `macos-15` trong job `macos-apple-kit` của CI:

```bash
cargo build -p roadsense-ffi
LIBRARY_PATH="$(pwd)/target/debug" DYLD_LIBRARY_PATH="$(pwd)/target/debug" \
swift test --package-path apps/ios/RoadSenseKit \
  -Xlinker -L"$(pwd)/target/debug" -Xlinker -lroadsense_ffi -Xlinker -rpath -Xlinker "$(pwd)/target/debug"
```

Lưu ý: VM Linux không có Xcode/watchOS SDK; trên macOS có Xcode 15+ và XcodeGen, sinh project iOS + Widget + watchOS bằng:

```bash
chmod +x apps/ios/scripts/build-xcframework.sh
./apps/ios/scripts/build-xcframework.sh
cd apps/ios && xcodegen generate
```
