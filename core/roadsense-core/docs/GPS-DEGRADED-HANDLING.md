# Xử lý GPS kém, hầm đường bộ, cầu vượt & đường song song

Tài liệu kỹ thuật cho **Issue #6** (`core/roadsense-core/src/map_matcher.rs`).

## 1. Hầm đường bộ & mất tín hiệu GPS (`gps_degraded`)

- **Điều kiện kích hoạt:** `fix.accuracy_m > 35.0 m` (tương ứng `hdop > 7.0`) hoặc khoảng trễ giữa hai điểm liên tiếp `dt > 3.500 ms`.
- **Hành vi:**
  - Nếu đang bám trên một đoạn đường (`matched_road_idx.is_some()`), `MapMatcher` **từ chối nhảy đoạn đường** sang đường trên mặt đất hoặc đường chéo gần đó.
  - Bật cờ `RoadState.gps_degraded = true`, giữ nguyên `osm_way`, `travel_forward`, `in_urban` và giới hạn tốc độ đang áp dụng (`60 km/h` trong hầm ở kịch bản `05-tunnel-gps-loss`).
  - Tịnh tiến vị trí dọc theo tuyến bằng nội suy vận tốc cuối (`dead-reckoning`: `along_m += speed_mps * dt_s`) để tiếp tục đếm khoảng cách tới biển hết cấm ở cửa ra hầm (`DP.134`).
  - Khi nhận được tín hiệu GPS ổn định trở lại (`accuracy_m <= 35.0 m`), hệ thống khôi phục map matching bình thường.

## 2. Đường song song & đường gom

- **Bám đoạn đường:** Ngoài khoảng cách vuông góc `perp_distance_m` và độ lệch hướng `heading_diff * 0.35`, bộ chấm điểm cộng ưu tiên liên tục **`-14,0 m`** nếu giữ nguyên `osm_way` trước đó và **`-10,0 m`** nếu đi sang đoạn đường nối trực tiếp tại nút giao. Nhờ vậy xe đang đi trên trục chính không bị hút sang đường gom cách ~18 m ngay cả khi GPS dao động nhẹ.
- **Lọc biển nhìn trước:** `RoadNetwork::connected_downstream` chỉ duyệt trên các đoạn đường nối tiếp theo hướng lưu thông. Biển báo hoặc camera gắn trên đường gom (khác `osm_way`, không nối tiếp từ làn chính) bị loại bỏ hoàn toàn dù có cùng góc phương vị `bearing` (`testdata/04-parallel-frontage-road`).

## 3. Chiều ngược lại trên đường đôi / hai chiều

- Đoạn một chiều (`oneway = true` / `motorway`) loại bỏ ngay ứng viên có góc lệch hướng `> 75°`.
- Biển báo và camera được lọc đồng thời theo `way.direction` (`forward`/`backward`) và `bearing ± bearing_tol` (`45°`), đảm bảo camera gắn ở chiều ngược lại bị bỏ qua (`testdata/01-expressway-ct01` và `04-parallel-frontage-road`).

## 4. Cầu vượt nhiều tầng (hướng mở rộng sau MVP)

- Dữ liệu hiện sử dụng cơ chế ưu tiên liên tục theo kết nối nút giao ở trên nên khi đang đi trên cầu vượt sẽ không nhảy xuống đường dưới gầm nếu hai đoạn đường không dùng chung nút giao đầu/cuối.
- Giai đoạn tiếp theo có thể đọc thêm thẻ OSM `layer=*` và `bridge=yes`/`tunnel=yes` vào `RoadSegment` để phạt điểm nặng hơn khi chuyển tầng không hợp lệ.
