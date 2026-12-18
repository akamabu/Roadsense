# Đặc tả dữ liệu và giao thức RoadSense (`spec/`)

Thư mục này là **hợp đồng chung** giữa pipeline dữ liệu (`data-pipeline/`), lõi Rust (`core/`) và các adapter điện thoại/đồng hồ (`apps/`).

## Danh mục tệp

- [`sign-feature.schema.json`](sign-feature.schema.json): JSON Schema (Draft 2020-12) cho điểm biển báo/camera dạng GeoJSON Feature (`v1.0.0`).
- [`watch-payload.schema.json`](watch-payload.schema.json): JSON Schema (Draft 2020-12) cho gói tin P2P điện thoại → đồng hồ (`v1.0.0`). Giới hạn cứng **< 1.024 byte** (Wear Engine P2P), mục tiêu **< 256 byte**.
- [`qcvn41-codes.yaml`](qcvn41-codes.yaml): Danh mục mã biển QCVN 41:2024/BGTVT đã đối chiếu số trang PDF chính thức.
- [`speed-rules-tt38-2024.yaml`](speed-rules-tt38-2024.yaml): Bảng tốc độ mặc định và khoảng cách an toàn theo Thông tư 38/2024/TT-BGTVT (đã đối chiếu Điều 6, 7, 8, 9, 11).
- [`validate_specs.py`](validate_specs.py): Công cụ kiểm tra schema, kích thước payload, các ví dụ hợp lệ/không hợp lệ và đối chiếu chéo với hai file YAML.

## Quy tắc đánh số phiên bản & tương thích ngược

Áp dụng **SemVer (`MAJOR.MINOR.PATCH`)** cho JSON Schema và giao thức `watch-payload` (trường `"v"`):

1. **`PATCH` (ví dụ `1.0.0` → `1.0.1`):** Chỉ sửa mô tả, ví dụ, hoặc nới lỏng ghi chú mà không đổi tập bản ghi hợp lệ.
2. **`MINOR` (ví dụ `1.0.0` → `1.1.0`):** Chỉ được phép thay đổi **tương thích ngược**:
   - Thêm thuộc tính mới **không nằm trong `required`** (bên nhận cũ bỏ qua trường lạ nếu xử lý trên code, hoặc schema mới giữ `v: 1` với trường tùy chọn mới).
   - Mở rộng `enum` thêm mã mới ở nơi bên tiêu thụ có nhánh mặc định (fallback).
   - Tuyệt đối không khiến gói tin `watch-payload` vượt 256 byte.
3. **`MAJOR` (tăng số `v` trong `watch-payload` hoặc đổi cấu trúc `sign-feature`):**
   - Bất kỳ thay đổi phá vỡ tương thích ngược nào: thêm trường `required`, xóa/đổi tên trường, thu hẹp `enum` hoặc `pattern`, hay đổi kiểu dữ liệu.
   - Bắt buộc nâng trường `"v"` trên `watch-payload` và hỗ trợ chuyển tiếp song song ít nhất một chu kỳ phát hành gói tỉnh.

## Cách chạy kiểm tra cục bộ

```bash
python3 spec/validate_specs.py
```

Khi thêm hoặc sửa bất kỳ trường nào trong schema:
1. Cập nhật tệp `.schema.json` và tài liệu này.
2. Bổ sung ít nhất 1 ví dụ mới vào `spec/examples/valid/` và 1 ví dụ vi phạm vào `spec/examples/invalid/`.
3. Chạy `python3 spec/validate_specs.py` và kiểm tra kích thước JSON nén của toàn bộ `watch-*.json`.
