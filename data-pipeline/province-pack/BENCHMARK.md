# Kết quả Thử nghiệm & Đo dung lượng Gói dữ liệu Tỉnh (Issue #5)

- **Ngày đo:** 18/12/2026 (`vietnam-latest.osm.pbf`, replication timestamp `2026-12-17T21:20:51Z`, vùng đệm biên giới `--buffer-m 500`)
- **Tổng thời gian trích xuất đồng thời cả 3 tỉnh + dựng SQLite + kiểm định JSON Schema:** `1m37.3s`

## 1. Kiểm chứng ranh giới 34 tỉnh/thành sau sáp nhập 01/07/2025 trên OSM

Lệnh `--list-provinces` quét `admin_level=4`, `boundary=administrative`, `ISO3166-2=VN-*` trong `vietnam-latest.osm.pbf` trả về **đúng 34 tỉnh/thành phố** sau sáp nhập (bao gồm phạm vi mở rộng mới của TP. Hồ Chí Minh `VN-SG`, Tỉnh Lào Cai `VN-02`, Đồng Nai `VN-39`, v.v.).

> Lưu ý tên hiển thị: OSM hiện gắn thẻ `name=Thành phố Đồng Nai` cho `VN-39` và `name=Thành phố Quảng Ninh` cho `VN-13`; khi hiển thị giao diện người dùng cần chuẩn hóa từ bảng tra tên hành chính chính thức thay vì hiển thị nguyên chuỗi `name` thô.

## 2. Số liệu dung lượng & bản ghi thực đo cho 3 tỉnh tiêu biểu

| Tỉnh / Thành phố (`ISO`) | Nhóm địa hình | Số `signs` | Số `roads` | GeoJSON thô (`signs + roads`) | `.geojson.gz` (`signs + roads`) | `pack.sqlite` | Tỷ lệ nén `.gz` vs SQLite |
|---|---|---:|---:|---:|---:|---:|---|
| **TP. Hồ Chí Minh (`VN-SG`)** | Đô thị lớn | 6.259 | 21.162 | 12,37 MiB (`2,19 + 10,18`) | **1,77 MiB** (`137,3 KiB + 1.639,9 KiB`) | 12,62 MiB | Gói `.gz` chỉ bằng **14,0%** SQLite |
| **Tỉnh Lào Cai (`VN-02`)** | Miền núi | 395 | 2.736 | 5,62 MiB (`0,13 + 5,49`) | **1,37 MiB** (`8,3 KiB + 1.392,8 KiB`) | 6,16 MiB | Gói `.gz` chỉ bằng **22,2%** SQLite |
| **Đồng Nai (`VN-39`)** | Cao tốc & Quốc lộ | 1.990 | 6.217 | 5,60 MiB (`0,70 + 4,90`) | **1,07 MiB** (`43,7 KiB + 1.048,4 KiB`) | 6,20 MiB | Gói `.gz` chỉ bằng **17,2%** SQLite |

### Phân bố loại điểm cảnh báo (`counts_by_kind`)

- **`VN-SG` (TP.HCM):** `speed_limit`: 5.474, `no_turn`: 304, `weight_limit`: 270, `toll`: 126, `no_u_turn`: 44, `rest_area`: 38, `urban_start`: 2, `no_overtaking`: 1.
- **`VN-02` (Lào Cai):** `speed_limit`: 328, `rest_area`: 30, `toll`: 28, `no_turn`: 4, `no_u_turn`: 3, `urban_start`: 1, `weight_limit`: 1.
- **`VN-39` (Đồng Nai):** `speed_limit`: 1.810, `toll`: 69, `weight_limit`: 61, `no_turn`: 13, `rest_area`: 13, `no_u_turn`: 11, `urban_start`: 8, `speed_camera`: 4, `no_overtaking`: 1.

## 3. Lựa chọn định dạng cho phát hành

- **Kênh phân phối / tải về thiết bị:** Chọn **`signs.geojson.gz` + `roads.geojson.gz` + `manifest.json` + `ATTRIBUTION.txt`**. Với **1,07–1,77 MiB mỗi tỉnh lớn**, người dùng tải qua mạng di động chỉ mất vài giây và kiểm tra nhanh tính toàn vẹn qua `sha256`.
- **Chỉ mục cục bộ trên điện thoại:** Khi giải nén trên máy hoặc trong bước mở rộng sau MVP, lõi Rust nạp thẳng `signs.geojson.gz` + `roads.geojson.gz` (hỗ trợ `flate2` + `serde_json`), hoặc chuyển sang **FlatGeobuf** / **SQLite R-Tree** nếu số đoạn đường toàn vùng vượt ngưỡng bộ nhớ di động.
