# Đo độ phủ OpenStreetMap Việt Nam

Công cụ phục vụ **Issue #1**: đo tỷ lệ gắn thẻ `maxspeed`, `lanes`, `oneway`, cùng số lượng nút `traffic_sign` (`R.420`, `R.421`, `P.125`, `P.127`) và `highway=speed_camera` trên hệ thống **cao tốc** và **quốc lộ** Việt Nam từ dữ liệu Geofabrik.

## Cài đặt

```bash
python3 -m pip install -r data-pipeline/osm-completeness/requirements.txt
```

## Chạy bằng một lệnh

Tải `vietnam-latest.osm.pbf` từ [Geofabrik Vietnam](https://download.geofabrik.de/asia/vietnam/) vào thư mục `.cache/` (đã nằm trong `.gitignore`) và xuất báo cáo:

```bash
python3 data-pipeline/osm-completeness/measure_osm_completeness.py --download
```

Nếu muốn tải lại bản PBF mới nhất:

```bash
python3 data-pipeline/osm-completeness/measure_osm_completeness.py --force-download
```

Kết quả được ghi vào `data-pipeline/osm-completeness/reports/`:

- `summary.csv`: Tổng hợp theo nhóm **cao tốc** (`highway=motorway`) và **quốc lộ** (`highway=trunk|primary` có `ref` bắt đầu bằng `QL` hoặc `CT`).
- `routes.csv`: Chi tiết từng mã tuyến (`CT.01`, `QL.1A`, `QL.5`, `QL.51`, v.v.).
- `latest-report.md`: Báo cáo tiếng Việt kèm đối chiếu mốc thực tế và thống kê biển báo/camera toàn quốc.

## Quy ước đo và giải thích cột

- **Đường đôi 2 chiều (`est_centerline_km`):** Trên OSM, cao tốc và nhiều đoạn quốc lộ có dải phân cách được vẽ thành 2 `way` song song cho 2 chiều. Vì vậy `length_km` (tổng chiều dài hình học) có thể lớn gần gấp 2 lần lý trình thực tế. Cột `est_centerline_km` chia đôi các đoạn một chiều (`oneway=yes`/`-1` hoặc `motorway`) để ước lượng chiều dài tim đường đối chiếu với số liệu quốc gia.
- **`maxspeed_pct`:** Tính trên `maxspeed`, `maxspeed:forward` hoặc `maxspeed:backward`.
- **`lanes_pct` / `oneway_pct`:** Tính trên `lanes` (`lanes:forward`/`backward`) và thẻ `oneway` tường minh.
- **Biển báo & camera theo tuyến:** Đếm cả nút gắn trực tiếp trên `way` và nút đặt cạnh đường trong bán kính mặc định `25 m` (`--sign-radius-m`).
- **Không gộp nhánh dẫn:** Các `way` dạng `motorway_link`, `trunk_link`, `primary_link` được loại trừ khỏi chiều dài tuyến chính.

## Chạy unit test

```bash
pytest -v data-pipeline/osm-completeness/tests
```

## Theo dõi lịch sử

Để xem biến động tỷ lệ gắn thẻ theo thời gian trong quá khứ ngoài các bản chạy hàng tuần của GitHub Actions, tham khảo **HeiGIT ohsome API / OQAPI Country Dashboard**: <https://heigit.org/introducing-the-new-oqapi-country-dashboard/>.
