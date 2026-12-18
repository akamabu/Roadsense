# RoadSense Community Moderation Web (`tools/moderation-web`)

Công cụ web nhẹ (Python stdlib HTTP server + SQLite + `jsonschema` + `pyyaml`) cho cộng đồng báo cáo biển báo/camera mới, kiểm duyệt hai người độc lập và xuất dữ liệu sạch để **đóng góp ngược về OpenStreetMap**.

## Quy tắc kiểm duyệt tích hợp

1. **Không tự duyệt (Anti-self-approval):** người gửi (`reporter_id`) không thể duyệt báo cáo của chính mình (`HTTP 403`).
2. **Kiểm chứng ảnh đối chứng cho camera:** báo cáo `speed_camera` / `average_speed_camera` bắt buộc có URL ảnh đối chứng (Mapillary/Panoramax/KartaView) trước khi chuyển `approved` (`HTTP 400`).
3. **Chuẩn hóa GeoJSON & OSM Notes:** chỉ các báo cáo `approved` mới được xuất qua `/api/export/geojson` (validate trực tiếp theo [`spec/sign-feature.schema.json`](../../spec/sign-feature.schema.json)) và `/api/export/osm-notes` kèm gợi ý tag OSM chuẩn QCVN 41:2024.
4. **Tuân thủ dữ liệu cá nhân:** chỉ dùng `reporter_id` ẩn danh, không lưu ảnh gốc chứa thông tin cá nhân/biển số xe.

## Chạy cục bộ

```bash
python3 tools/moderation-web/moderation_server.py --port 8765
# Mở trình duyệt tại http://127.0.0.1:8765
```

## Kiểm thử tự động

```bash
python3 -m pytest -v tools/moderation-web/tests
# hoặc:
make test-moderation
```
