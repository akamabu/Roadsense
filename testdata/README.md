# Bộ kịch bản GPX & Golden Tests (`testdata/`)

Chứa 8 kịch bản tổng hợp phục vụ kiểm thử tự động **Issue #6, #7, #8**:

| Thư mục | Kịch bản kiểm chứng chính | Kết quả bắt buộc |
|---|---|---|
| `01-expressway-ct01` | Cao tốc `CT.01` (`120 → 100`), camera thuận & ngược chiều, vượt tốc độ `lvl=3`, trạm thu phí | Bỏ qua camera ngược chiều (`osm:node/102-cam-opp`), phát cảnh báo `lvl=3` khi chạy 108/100 km/h |
| `02-urban-hcm` | Đô thị TP.HCM (`60 → P.127[50]`), hai biển gần nhau, qua nút giao bậc ≥ 3 | Trả giới hạn về `60 km/h` mặc định (TT 38/2024) sau nút giao khi biển 50 không nhắc lại |
| `03-urban-boundary-r420` | Quốc lộ 2 chiều (`80 → R.420 → qua nút giao → R.421`) | Giữ `50 km/h` qua nút giao nội thị (vì `R.420` có hiệu lực vùng), chỉ về `80 km/h` sau `R.421` |
| `04-parallel-frontage-road` | Đường chính `80 km/h` song song đường gom `40 km/h` (cách 18 m, cùng hướng `90°`) + camera ngược chiều | Không báo nhầm 2 biển/camera trên đường gom và 1 camera ngược chiều |
| `05-tunnel-gps-loss` | Hầm đường bộ (`P.127[60]` trước hầm, `hdop` cao lệch về đường mặt đất + mất GPS 10s, ra hầm `DP.134`) | Bật `gps_degraded`, giữ nguyên giới hạn `60 km/h` trong hầm, ra hầm phục hồi `90 km/h` |
| `06-average-speed-zone` | Đo tốc độ trung bình `1000 m` (`80 km/h`), chạy `100 km/h` rồi giảm còn `67 km/h` | Phát `avg_zone_entered`, `avg_zone_overspeed` (tính tốc độ khuyến nghị), và `avg_zone_exited` |
| `07-time-lane-speed-cliff` | Đường trục đa làn lúc `07:30` VN, làn 1, mặt đường ướt | Báo biển `P.127[60]` (làn 1 + giờ cao điểm), lọc bỏ biển làn 2 & biển đêm `22:00-05:00` |
| `08-elevated-ringroad-vanhdai3` | Cầu cạn Vành đai 3 (`layer=1`, `80 km/h`, `maxspeed_lanes=[80,80,60]`) nằm đè trên Khuất Duy Tiến (`layer=0`, `50 km/h`) có GPS trôi 4 m | Không nhảy xuống đường tầng trệt, không báo nhầm biển 50 & camera tầng trệt, chỉ báo camera trên cao `80 km/h` |

## Cách thêm một vết GPX mới

1. Tạo thư mục `testdata/<xx>-<ten-kich-ban>/` chứa 4 tệp:
   - `track.gpx`: Chuỗi `<trkpt lat="..." lon="...">` kèm `<time>` (ISO-8601 UTC) và tùy chọn `<extensions><speed>m/s</speed><hdop>...</hdop></extensions>`.
   - `roads.geojson` và `signs.geojson`: Mạng đường & biển báo khu vực thử nghiệm (tất cả `signs.geojson` phải hợp lệ theo `spec/sign-feature.schema.json`).
   - `expected.json`: Khai báo `vehicle`, `in_urban`, danh sách `events` theo thứ tự, `forbidden_sign_ids` (những biển không được phép báo nhầm) và `final_state`.
2. Thêm mục mới vào vòng lặp kiểm thử hoặc chạy trực tiếp:
   `cargo run -p gpx-replay -- --gpx <track.gpx> --roads <roads.geojson> --signs <signs.geojson> --golden <expected.json>`
3. Chạy `make test-replay` để chắc chắn toàn bộ golden test đạt 100%.
