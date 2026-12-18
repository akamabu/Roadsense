# [data] Pipeline PBF -> gói dữ liệu biển báo theo tỉnh, có manifest và checksum
labels: data

## Bối cảnh
App phải chạy offline. Gói theo tỉnh giữ dung lượng nhỏ, tải nhanh, cập nhật độc lập.

## Việc cần làm
- Từ `vietnam-latest.osm.pbf`, trích các điểm/đoạn có `maxspeed`, `traffic_sign`, `speed_camera`, `enforcement`, `toll_booth`, `rest_area`, turn restriction, `maxweight`, và chuyển sang định dạng của `spec/sign-feature.schema.json`.
- Chia theo ranh giới tỉnh (OSM `admin_level=4`). Lưu ý Việt Nam đã sáp nhập còn 34 tỉnh/thành từ 01/07/2025, kiểm tra ranh giới OSM đã cập nhật chưa. Biển nằm sát ranh giới phải có mặt ở cả hai gói.
- Mỗi gói có `manifest.json`: phiên bản, thời điểm trích xuất, số bản ghi, SHA-256, bbox.
- Chọn định dạng gọn (bắt đầu bằng GeoJSON nén, đo dung lượng, cân nhắc FlatGeobuf hoặc SQLite).
- Xuất kèm file ghi nguồn `© OpenStreetMap contributors` (ODbL).
- Validate toàn bộ bản ghi bằng schema.

## Tiêu chí hoàn thành
- Một lệnh tạo ra gói cho một tỉnh bất kỳ.
- Có số liệu dung lượng cho ít nhất 3 tỉnh (một đô thị lớn, một tỉnh miền núi, một tỉnh có cao tốc).
