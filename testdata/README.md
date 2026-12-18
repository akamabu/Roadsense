# Bộ kịch bản GPX & Golden Tests (`testdata/`)

Chứa 5 kịch bản tổng hợp phục vụ kiểm thử tự động **Issue #6, #7, #8**:

| Thư mục | Kịch bản kiểm chứng chính | Kết quả bắt buộc |
|---|---|---|
| `01-expressway-ct01` | Cao tốc `CT.01` (`120 → 100`), camera thuận & ngược chiều, vượt tốc độ `lvl=3`, trạm thu phí | Bỏ qua camera ngược chiều (`osm:node/102-cam-opp`), phát cảnh báo `lvl=3` khi chạy 108/100 km/h |
| `02-urban-hcm` | Đô thị TP.HCM (`60 → P.127[50]`), hai biển gần nhau, qua nút giao bậc ≥ 3 | Trả giới hạn về `60 km/h` mặc định (TT 38/2024) sau nút giao khi biển 50 không nhắc lại |
| `03-urban-boundary-r420` | Quốc lộ 2 chiều (`80 → R.420 → qua nút giao → R.421`) | Giữ `50 km/h` qua nút giao nội thị (vì `R.420` có hiệu lực vùng), chỉ về `80 km/h` sau `R.421` |
| `04-parallel-frontage-road` | Đường chính `80 km/h` song song đường gom `40 km/h` (cách 18 m, cùng hướng `90°`) + camera ngược chiều | Không báo nhầm 2 biển/camera trên đường gom và 1 camera ngược chiều |
| `05-tunnel-gps-loss` | Hầm đường bộ (`P.127[60]` trước hầm, `hdop` cao lệch về đường mặt đất + mất GPS 10s, ra hầm `DP.134`) | Bật `gps_degraded`, giữ nguyên giới hạn `60 km/h` trong hầm, ra hầm phục hồi `90 km/h` |

## Cách thêm một vết GPX mới

1. Tạo thư mục `testdata/<xx>-<ten-kich-ban>/` chứa 4 tệp:
   - `track.gpx`: Chuỗi `<trkpt lat="..." lon="...">` kèm `<time>` (ISO-8601 UTC) và tùy chọn `<extensions><speed>m/s</speed><hdop>...</hdop></extensions>`.
   - `roads.geojson` và `signs.geojson`: Mạng đường & biển báo khu vực thử nghiệm (tất cả `signs.geojson` phải hợp lệ theo `spec/sign-feature.schema.json`).
   - `expected.json`: Khai báo `vehicle`, `in_urban`, danh sách `events` theo thứ tự, `forbidden_sign_ids` (những biển không được phép báo nhầm) và `final_state`.
2. Thêm mục mới vào vòng lặp kiểm thử hoặc chạy trực tiếp:
   `cargo run -p gpx-replay -- --gpx <track.gpx> --roads <roads.geojson> --signs <signs.geojson> --golden <expected.json>`
3. Chạy `make test-replay` để chắc chắn toàn bộ golden test đạt 100%.
