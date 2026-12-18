# [spec] Hoàn thiện và kiểm thử JSON Schema cho sign feature và watch payload
labels: spec

## Bối cảnh
Hai schema nháp nằm trong `spec/`. Chúng là hợp đồng giữa pipeline dữ liệu, lõi và các adapter đồng hồ, nên cần chặt chẽ.

## Việc cần làm
- Review `spec/sign-feature.schema.json` và `spec/watch-payload.schema.json`: thiếu trường nào (loại xe, đoạn đo tốc độ trung bình có điểm đầu/cuối, biển phụ...)?
- Thêm thêm ví dụ hợp lệ và không hợp lệ cho từng `kind`.
- Viết script validate trong CI (ví dụ Python `jsonschema` hoặc `ajv`).
- Thêm kiểm tra kích thước: mọi payload mẫu phải nhỏ hơn 1 KB (giới hạn Wear Engine), mục tiêu dưới 256 byte.
- Chốt cách đánh số phiên bản schema và quy tắc tương thích ngược.

## Tiêu chí hoàn thành
- CI fail khi ví dụ không hợp lệ hoặc payload quá lớn.
- Tài liệu ngắn về cách thay đổi schema.
