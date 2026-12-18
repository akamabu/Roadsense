# [core] Alert engine: khoảng cách báo theo tốc độ, chống báo trùng, mức cảnh báo
labels: core

## Bối cảnh
Cảnh báo phải đủ sớm để kịp phản ứng nhưng không làm người lái bị làm phiền. Dự thảo quy chuẩn mới cũng nghiêng về việc đặt biển theo tốc độ khai thác.

## Việc cần làm
- Cài engine nhận (trạng thái đường, danh sách biển sắp tới, tốc độ xe, hồ sơ xe) và phát ra sự kiện cảnh báo với `lvl` 0-3 (xem docs/ARCHITECTURE.md).
- Khoảng cách báo tăng theo tốc độ (ví dụ theo thời gian phản ứng khoảng 8-10 giây, giới hạn dưới/trên), cho phép người dùng chỉnh theo loại biển.
- Chống báo trùng: mỗi biển báo tối đa theo ngưỡng cấu hình, không báo lại khi vừa vượt qua.
- Sự kiện tách khỏi kênh phát (giọng nói, rung, payload) để các adapter dùng chung.
- Chuyển sự kiện thành payload theo `spec/watch-payload.schema.json` và validate.

## Tiêu chí hoàn thành
- Unit test và golden test (issue #8) cho các kịch bản: vào khu đông dân cư, camera phía trước, đang vượt tốc độ, hai biển gần nhau.
- Tài liệu các tham số có thể chỉnh.
