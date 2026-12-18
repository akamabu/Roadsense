# [data] Đo độ phủ maxspeed, traffic_sign, speed_camera của OSM Việt Nam
labels: data

## Bối cảnh
OSM là nguồn dữ liệu chính của MVP, nhưng chưa biết nó đầy đủ đến đâu ở Việt Nam. Cần một con số làm mốc (KPI) và theo dõi theo thời gian.

## Việc cần làm
- Tải `vietnam-latest.osm.pbf` từ Geofabrik (https://download.geofabrik.de/asia/vietnam/).
- Viết script (pyosmium/osmium-tool + DuckDB hoặc PostGIS) lọc:
  - Cao tốc: `highway=motorway`
  - Quốc lộ: `highway=trunk|primary` có `ref` bắt đầu bằng QL hoặc CT
- Tính cho từng tuyến (CT.01, QL.1A, QL.5, QL.51...):
  - % chiều dài có `maxspeed` (tính cả `maxspeed:forward` và `maxspeed:backward`)
  - % chiều dài có `lanes` và `oneway`
  - số nút có `traffic_sign` (đặc biệt R.420, R.421, P.125, P.127) và số `highway=speed_camera`
  - ngày sửa gần nhất
- Xuất báo cáo CSV và Markdown.
- Thêm workflow GitHub Actions chạy hàng tuần.
- So sánh với mốc thực tế (cao tốc khoảng 3.000 km, 172 tuyến quốc lộ khoảng 29.800 km; cần kiểm tra lại nguồn). Lưu ý đường đôi vẽ 2 chiều nên chiều dài hình học có thể gấp đôi.

## Tiêu chí hoàn thành
- Chạy được bằng một lệnh, kết quả lặp lại được.
- README của script mô tả cách chạy.
- Có báo cáo đầu tiên được commit hoặc đính kèm issue.

## Gợi ý
HeiGIT ohsome API / OQAPI dùng để xem biến động theo thời gian.
