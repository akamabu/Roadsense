# RoadSense Watch — Apple Watch (`watchOS 10+`)

Ứng dụng đồng hành trên Apple Watch sử dụng SwiftUI, `WatchConnectivityBridge` từ [`RoadSenseKit`](../ios/RoadSenseKit/Package.swift), kết hợp cùng **Live Activities trên Smart Stack** ([`RoadSenseLiveActivity.swift`](../ios/WidgetExtension/RoadSenseLiveActivity.swift)).

## Tuân thủ quy định App Store Review Guidelines

1. **Không dùng `HKWorkoutSession` hay `WKExtendedRuntimeSession`:** ứng dụng dẫn đường không được lạm dụng phiên tập luyện để giữ chạy nền (Guideline 2.5.4). Thay vào đó:
   - iPhone giữ GPS nền hợp lệ qua `CLLocationManager` + `CLBackgroundActivitySession` và đẩy trạng thái sang Smart Stack của Apple Watch.
   - Trên đồng hồ, `CLBackgroundActivitySession` chỉ bật khi người dùng chủ động bật công tắc `GPS nền` lúc mở app.
2. **Giới hạn haptic (`>= 100 ms`):** [`WatchHapticController.swift`](WatchHapticController.swift) dùng [`HapticThrottle`](../ios/RoadSenseKit/Sources/RoadSenseKit/HapticThrottle.swift) đảm bảo khoảng cách tối thiểu 100 ms giữa hai lần rung và nhắc lại vượt tốc độ tối đa mỗi 3 giây.
3. **Bản quyền dữ liệu:** hiển thị `© OpenStreetMap` ngay trên màn hình chính.

## Trạng thái biên dịch & kiểm thử

- Hợp đồng JSON & logic throttle được kiểm tra trong [`WatchPayloadTests.swift`](../ios/RoadSenseKit/Tests/RoadSenseKitTests/WatchPayloadTests.swift) và đối chiếu header C ABI (`diff -u` trong CI).
- Biên dịch target `watchOS` / chạy Simulator hay Apple Watch thật cần **macOS + Xcode 15+** và tài khoản **Apple Developer ($99/năm)** — chưa khả dụng trên Linux VM/CI.
