# Pipeline Đóng gói Dữ liệu theo Tỉnh (`province-pack`)

Công cụ phục vụ **Issue #5**: trích xuất dữ liệu biển báo, camera, trạm thu phí/dừng nghỉ, cấm rẽ/quay đầu, hạn chế tải trọng và mạng đường bộ từ `vietnam-latest.osm.pbf` thành gói offline độc lập cho từng tỉnh/thành Việt Nam.

## Cài đặt

```bash
python3 -m pip install -r data-pipeline/province-pack/requirements.txt
```

## Sử dụng bằng một lệnh

1. **Liệt kê danh sách 34 tỉnh/thành trong PBF (`admin_level=4`):**

```bash
python3 data-pipeline/province-pack/build_province_pack.py --list-provinces
```

2. **Đóng gói một hoặc nhiều tỉnh bất kỳ:**

```bash
python3 data-pipeline/province-pack/build_province_pack.py --province VN-SG
python3 data-pipeline/province-pack/build_province_pack.py --province VN-SG VN-02 VN-39 --sqlite
```

Có thể truyền mã `ISO3166-2` (`VN-SG`, `VN-02`, `VN-39`) hoặc tên/slug (`ho-chi-minh`, `lao-cai`, `dong-nai`). Nếu cần chỉnh độ rộng vùng đệm qua ranh giới tỉnh (mặc định `500` mét để biển nằm sát ranh giới xuất hiện trong cả hai tỉnh), dùng `--buffer-m 500`.

## Cấu trúc mỗi gói đầu ra (`data-pipeline/province-pack/out/<iso>-<slug>/`)

- `signs.geojson.gz`: GeoJSON `FeatureCollection` các điểm cảnh báo đã kiểm định **100%** theo [`spec/sign-feature.schema.json`](../../spec/sign-feature.schema.json).
- `roads.geojson.gz`: GeoJSON `FeatureCollection` (`LineString`) mạng đường bộ phục vụ map matching ngoại tuyến trong lõi Rust (`core/`).
- `manifest.json`: Chứa `pack_version`, `schema_version`, `province_iso`, `osm_timestamp`, `border_buffer_m`, `bbox`, `sign_count`, `road_count`, `counts_by_kind`, giấy phép `ODbL-1.0` và danh sách kích thước + `sha256` từng tệp.
- `ATTRIBUTION.txt`: Ghi nguồn bắt buộc `© OpenStreetMap contributors` kèm liên kết ODbL 1.0.
- `pack.sqlite` *(tùy chọn khi truyền `--sqlite`)*: Cơ sở dữ liệu SQLite để so sánh dung lượng hoặc nạp trực tiếp.

## Kiểm thử

```bash
pytest -v data-pipeline/province-pack/tests
```
