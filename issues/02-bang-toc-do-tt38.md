# [spec] Mã hóa bảng tốc độ mặc định Thông tư 38/2024 thành YAML kèm unit test
labels: spec

## Bối cảnh
Khi đoạn đường không có biển hoặc tag `maxspeed`, app phải suy ra tốc độ theo luật. File `spec/speed-rules-tt38-2024.yaml` hiện là bản nháp chưa đối chiếu văn bản gốc. Trang OSM Wiki mục Việt Nam được cho là sai/lỗi thời so với Thông tư này, nên không dùng làm nguồn.

## Việc cần làm
- Đối chiếu từng con số trong YAML với toàn văn Thông tư 38/2024/TT-BGTVT (Điều 6, 7, 9, 11). Sửa YAML và ghi số điều khoản.
- Viết hàm `default_speed(vehicle_class, in_urban, road_type)` (ngôn ngữ của lõi) đọc YAML.
- Viết unit test cho từng ô của bảng, cả trường hợp biên (ví dụ đường một chiều 1 làn, cao tốc).
- Kiểm tra dự thảo sửa đổi tháng 11/2026 và ghi chú nếu có thay đổi.
- Nếu xác minh OSM Wiki sai, mở thảo luận sửa trang Wiki.

## Tiêu chí hoàn thành
- `verified: true` trong meta, mỗi giá trị có trích dẫn điều khoản.
- Test pass trong CI.
