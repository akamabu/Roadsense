# RoadSense iOS App & `RoadSenseKit`

Bộ khung ứng dụng iOS (SwiftUI + `CoreLocation` + `AVSpeechSynthesizer` + `WatchConnectivity` + `ActivityKit`) dùng chung lõi Rust [`roadsense-ffi`](../../core/roadsense-ffi/README.md) thông qua Swift Package [`RoadSenseKit`](RoadSenseKit/Package.swift).

## Quy tắc App Store & kiến trúc Apple

- **Chạy nền hợp lệ (`CLBackgroundActivitySession`):** App iPhone dùng `CLLocationManager` với `activityType = .automotiveNavigation` kết hợp `CLBackgroundActivitySession` (iOS 17+). **Không dùng** `HKWorkoutSession` hay `WKExtendedRuntimeSession` để giữ ứng dụng dẫn đường chạy nền (dễ bị từ chối khi xét duyệt App Store).
- **Smart Stack trên Apple Watch:** [`RoadSenseLiveActivity.swift`](WidgetExtension/RoadSenseLiveActivity.swift) khai báo `.supplementalActivityFamilies([.small])` giúp đồng hồ hiển thị tốc độ/giới hạn/biển sắp tới tự động trên Smart Stack mà không phải tự giữ GPS trên đồng hồ.
- **Nhất quán C ABI header:** [`RoadSenseKit/Sources/CRoadSenseFFI/include/roadsense_ffi.h`](RoadSenseKit/Sources/CRoadSenseFFI/include/roadsense_ffi.h) được kiểm tra bằng `diff -u` giống hệt file gốc tại `core/roadsense-ffi/include/roadsense_ffi.h`.

## Biên dịch và kiểm thử (yêu cầu macOS + Xcode)

Môi trường Linux VM hiện tại **không** có Xcode/Apple SDK nên mã Swift chưa được biên dịch hay chạy `swift test` trên CI Linux. Trên máy macOS có cài Xcode 15+ và tài khoản Apple Developer ($99/năm để thử thiết bị thật/TestFlight):

```bash
chmod +x apps/ios/scripts/build-xcframework.sh
./apps/ios/scripts/build-xcframework.sh
swift test --package-path apps/ios/RoadSenseKit
```
