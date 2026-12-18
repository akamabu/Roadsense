# `roadsense-core` (Lõi định vị & cảnh báo bằng Rust)

Thư viện lõi thuần Rust (giấy phép MIT, dùng chung cho Android/iOS qua UniFFI ở các giai đoạn tiếp theo), cài đặt **Issue #2, #6, #7**.

## Các module chính

1. **`speed_rules` (Issue #2):**
   - Nhúng trực tiếp [`spec/speed-rules-tt38-2024.yaml`](../../spec/speed-rules-tt38-2024.yaml).
   - Cung cấp `SpeedRules::default_speed(vehicle_class, in_urban, road_type)` theo đúng Điều 6, 7, 8, 9 và `safe_distance_m(speed_kmh)` theo Điều 11 Thông tư 38/2024/TT-BGTVT.
2. **`map_matcher` (Issue #6):**
   - Ghép vị trí GPS vào đoạn đường có tính hướng (`oneway`, độ lệch `heading_deg`), khoảng cách vuông góc và điểm thưởng liên tục theo tuyến (tránh nhảy sang đường gom song song hoặc chiều ngược lại).
   - Duyệt hành lang kết nối phía trước (`lookahead_m`), lọc biển theo `bearing`/`bearing_tol`, `way.osm_way`/`way.direction` và `applies_to.vehicles`.
   - Quản lý vòng đời hiệu lực (`ends_at`): `P.127` / `P.125` hết hiệu lực khi đi qua nút giao bậc ≥ 3 hoặc biển hết lệnh; `R.420` giữ hiệu lực xuyên nút giao cho tới `R.421`.
   - Xem xử lý GPS kém / hầm / đường song song tại [`docs/GPS-DEGRADED-HANDLING.md`](docs/GPS-DEGRADED-HANDLING.md).
3. **`alert_engine` (Issue #7):**
   - Tham số cấu hình trong `AlertConfig`:
     - `reaction_time_s` (mặc định `9.0` giây) và `buffer_distance_m` (`120.0` m): cự ly báo động tỷ lệ thuận với tốc độ `clamp(v * t + buffer, min_d, max_d)` (camera `250–950 m`, biển tốc độ/khu dân cư `180–750 m`, cấm rẽ/tải trọng `80–400 m`).
     - `overspeed_margin_kmh` (mặc định `3` km/h): ngưỡng dung sai trước khi chuyển `AlertLevel::Overspeed` (`lvl = 3`).
     - `max_alerts_per_sign` (mặc định `1`): chống báo trùng trong một lần tiếp cận, không báo lại sau khi vừa vượt qua biển.
     - `rearm_after_steps` (mặc định `20` bước không còn thấy biển): chỉ kích hoạt lại nếu quay vòng trở lại đoạn đường đó.
   - Đóng gói `WatchPayload` JSON gọn tuân thủ [`spec/watch-payload.schema.json`](../../spec/watch-payload.schema.json).

## Độ trễ & kích thước đo được (trên VM Linux x86_64, bản debug chưa bật `--release`)

- **Benchmark 1.000 điểm GPS (`cargo test`):** **`5,31 µs/điểm`** (debug unoptimized).
- **Trên 5 kịch bản `gpx-replay`:** trung bình **`11,9–36,1 µs/điểm`**, p95 **`23,6–72,5 µs/điểm`**; kích thước `WatchPayload` lớn nhất **`95 byte`** (dưới ngưỡng mục tiêu 256 B và giới hạn 1.024 B của Huawei Wear Engine).

## Chạy kiểm thử

```bash
cargo test -p roadsense-core -- --nocapture
```
