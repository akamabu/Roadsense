# Kiến trúc RoadSense

Bản nháp v0.1, dựa trên báo cáo nghiên cứu ngày 18/12/2026. Các con số kỹ thuật của Huawei và Apple cần được kiểm thử trên thiết bị thật.

## Tổng quan

```
 OSM PBF ──► data-pipeline ──► gói dữ liệu theo tỉnh ──┐
                                                       ▼
 GPS ──► core (Rust): map matching ► look-ahead ► alert engine
                                                       │
                       ┌───────────────────────────────┼─────────────────────┐
                       ▼                               ▼                     ▼
                 App điện thoại                 Adapter Huawei          Adapter Apple
              (UI, giọng nói, bản đồ)           (Wear Engine)    (WatchConnectivity,
                                                                  Live Activities)
```

`core` (`roadsense-core`) không biết gì về đồng hồ; [`core/roadsense-ffi`](../core/roadsense-ffi/) bọc lõi qua C ABI & JNI dùng chung cho Android và Apple. Về mặt thuật toán, `SpatialRoadGrid` (`spatial_index.rs`) phân hoạch lưới `0.002°` giữ độ trễ map matching `< 1 ms` trên tập 10.000+ đoạn đường; bộ HMM tách tầng dùng `layer`/`bridge`/`tunnel` và chi phí nối đồ thị theo tầng để chống nhảy nhầm giữa cầu vượt trên cao (như Vành đai 3 Hà Nội) với đường trệt bên dưới; ngoài rule nền Thông tư 38/2024, lõi còn hỗ trợ `maxspeed:lanes*`, khung giờ hiệu lực `UTC+7` (`time_window.rs`), đoạn camera tốc độ trung bình (`AverageSpeedZoneState`), cự ly an toàn Điều 11 khi mặt đường trơn/mưa (`+30%`), chỉ dẫn giảm tốc `CoastDownAdvisory`, tổng kết hành trình `TripScorecard` và xuất GPX 1.1 ẩn danh cắt 300 m hai đầu (`trip_scorecard.rs`). Mỗi adapter chuyển trạng thái thành gói tin theo [`watch-payload.schema.json`](../spec/watch-payload.schema.json) (`<= 95 B`, dưới ngưỡng `< 256 B`); công cụ [`tools/cockpit-simulator/`](../tools/cockpit-simulator/) cho phép thử nghiệm đồng bộ 3 màn hình qua chính `libroadsense_ffi.so`.

## Vì sao điện thoại làm phần nặng

| Nền tảng đồng hồ | Ràng buộc chính | Hệ quả |
|---|---|---|
| Huawei WATCH GT / FIT (Lite Wearable) | Chỉ FA model (HML/CSS/JS); không chạy nền (về màn hình chính là bị hủy); không có API bất đồng bộ | Không đặt GPS hay tra cứu trên đồng hồ ([`apps/watch-huawei-lite`](../apps/watch-huawei-lite/)). Khi app đồng hồ không mở, bridge [`apps/android-wear-bridge`](../apps/android-wear-bridge/) tự động chuyển cảnh báo `lvl >= 2` sang kênh thông báo mẫu `NOTIFY` (tối đa 400 ký tự) |
| Huawei WATCH 3/4/5, Ultimate (Smart Wearable) | HarmonyOS Stage Model (ArkTS); có tác vụ nền (`BackgroundMode.LOCATION`) | [`apps/watch-huawei-smart`](../apps/watch-huawei-smart/) ưu tiên nhận P2P từ điện thoại (kèm cảnh báo mất tín hiệu `> 10s`), chỉ bật GPS nền khi người dùng chủ động bật chế độ độc lập |
| Huawei, kênh Wear Engine | Tin P2P tối đa 1 KB; file tối đa 4 MB; đi qua Huawei Health | Gói tin thực tế tối đa **90 B** (`spec/examples/`) và **95 B** (`gpx-replay`), dưới mục tiêu `< 256 B` và giới hạn cứng `< 1024 B` |
| Apple Watch & iPhone | Chạy nền liên tục cần `CLBackgroundActivitySession`; không dùng `HKWorkoutSession` hay `WKExtendedRuntimeSession` để giữ app lái xe chạy nền (dễ bị từ chối duyệt) | [`apps/ios`](../apps/ios/) giữ GPS và đẩy Smart Stack bằng Live Activities ([`RoadSenseLiveActivity`](../apps/ios/WidgetExtension/RoadSenseLiveActivity.swift)); [`apps/watch-apple`](../apps/watch-apple/) chỉ bật `CLBackgroundActivitySession` khi mở app |
| Apple Watch, rung | Mã rung dẫn đường chạy được ở nền chỉ khi có phiên định vị liên tục; cách nhau tối thiểu 100 ms | [`HapticThrottle`](../apps/ios/RoadSenseKit/Sources/RoadSenseKit/HapticThrottle.swift) cưỡng chế khoảng nghỉ `>= 100 ms` giữa các lần rung |

## Mức cảnh báo (`lvl`)

| lvl | Ý nghĩa | Đồng hồ |
|---|---|---|
| 0 | Không có gì | Hiện tốc độ và giới hạn |
| 1 | Thông tin (biển sắp tới còn xa) | Hiện biểu tượng và khoảng cách |
| 2 | Cảnh báo (gần camera, sắp đổi giới hạn) | Rung nhẹ |
| 3 | Đang vượt tốc độ | Đổi màu đỏ, rung mạnh |

## Quyết định thiết kế (ADR rút gọn)

1. **Lõi Rust + binding (UniFFI)** để dùng chung cho Android và iOS. Tham khảo Ferrostar (BSD-3-Clause), không sao chép mã.
2. **Bản đồ nền:** MapLibre + dữ liệu OSM ([`spec/map-style-vn.json`](../spec/map-style-vn.json) đã gắn `© OpenStreetMap contributors` và nhãn `Quần đảo Hoàng Sa`, `Quần đảo Trường Sa`, `Biển Đông`; vẫn cần rà soát pháp lý trước khi phát hành chính thức).
3. **Dữ liệu biển ưu tiên OSM.** Biển nào thiếu thì bổ sung vào OSM (kèm ảnh đối chứng qua `tools/moderation-web` từ nguồn cộng đồng, [`data-pipeline/external-sources`](../data-pipeline/external-sources/README.md) hoặc [`ml/sign-detector`](../ml/sign-detector/README.md)), không giữ cơ sở dữ liệu riêng tách khỏi OSM nếu tránh được.
4. **Bảng tốc độ & cự ly mặc định mã hóa từ Thông tư 38/2024**, không dùng bảng của OSM Wiki; Điều 11 có cộng `+30%` khi bật chế độ mặt đường trơn/mưa (làm tròn lên bội 5 m).
5. **Lọc theo hướng, loại xe, làn & khung giờ VN (`UTC+7`).** Báo nhầm camera chiều ngược lại, đường gom, sai làn hoặc biển theo giờ cao điểm gây khó chịu nhất, nên mỗi biển hỗ trợ `bearing`, `way.direction`, `applies_to.vehicles`, `applies_to.lanes`, `applies_to.time`; đoạn đo tốc độ trung bình (`average_speed_camera`) theo dõi quãng đường/thời gian để tính tốc độ trung bình hiện tại và tốc độ khuyến nghị.
6. **Hết hiệu lực biển:** mỗi biển có `ends_at` (tới nút giao tiếp giáp, tới biển hết lệnh, hoặc không hết).
7. **Thứ tự nền tảng:** Android (`foss` + `huawei`) và Huawei Watch trước (đăng ký Huawei miễn phí), iPhone và Apple Watch sau (Apple Developer $99/năm).

## Đăng ký Wear Engine (Huawei)

1. Tạo HUAWEI ID và xác minh danh tính (cá nhân được).
2. Xin quyền `DEVICE_MANAGER` và `NOTIFY` (thời gian duyệt theo tài liệu: 1-2 tuần).
3. Tích hợp `com.huawei.hms:wearengine:5.0.3.304` đã hoàn tất trong flavor `huawei` (`HuaweiHmsWearEngineTransport`); trước phát hành vẫn cần đăng ký chữ ký SHA-256 của keystore release trên AppGallery Connect.
4. Chạy kiểm tra trước phát hành (pre-release check).
5. Ghi nhận số liệu đo trên đồng hồ vật lý (HAP, RAM, độ trễ, pin, hành vi tắt màn hình) vào [`docs/HUAWEI-LITE-BENCHMARK.md`](HUAWEI-LITE-BENCHMARK.md) (Issue #9).
