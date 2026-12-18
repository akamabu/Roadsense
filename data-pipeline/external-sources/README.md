# Nguồn dữ liệu mở bên ngoài (`external-sources`)

Bộ công cụ bổ sung dữ liệu tham chiếu hợp pháp cho RoadSense:

1. **Mapillary Graph API v4 ([`mapillary_ingest.py`](mapillary_ingest.py)):**
   - Truy vấn `map_features` phát hiện biển báo giao thông từ ảnh Mapillary (giấy phép ảnh `CC BY-SA 4.0`, được Mapillary cấp phép rõ ràng để trích xuất đóng góp vào OpenStreetMap).
   - Ánh xạ sang `spec/sign-feature.schema.json` và đẩy ứng viên sang [`tools/moderation-web`](../../tools/moderation-web/README.md) kèm `evidence_url` để kiểm duyệt 2 người trước khi góp vào OSM.
2. **Overture Maps Transportation ([`overture_compare.py`](overture_compare.py)):**
   - Dùng DuckDB đọc GeoParquet lớp `transportation/segment` (`ODbL 1.0`), thống kê tỷ lệ đoạn đường có `speed_limits` tại Việt Nam và đối chiếu với báo cáo OSM (`osm-completeness`).

## Kiểm thử

```bash
python3 -m pytest -v data-pipeline/external-sources/tests
```
