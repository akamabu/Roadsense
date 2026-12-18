# [watch] Prototype Huawei Watch (Lite Wearable): hiển thị tốc độ, giới hạn và rung
labels: watch,huawei

## Bối cảnh
Dòng WATCH GT/FIT chạy app dạng FA model (HML/CSS/JS), không chạy nền, và chưa có số liệu công khai về RAM hay dung lượng gói. Cần thử trên thiết bị thật trước khi chốt thiết kế.

## Việc cần làm
- Tạo app đồng hồ hiển thị: tốc độ hiện tại, giới hạn, biểu tượng và khoảng cách biển sắp tới, đổi màu khi vượt tốc độ, rung theo `lvl`.
- Nhận gói tin theo `spec/watch-payload.schema.json` từ app điện thoại qua Wear Engine (P2P).
- Cài kênh dự phòng: khi app đồng hồ không mở, điện thoại gửi thông báo mẫu (tối đa 400 ký tự).
- Đăng ký quyền `DEVICE_MANAGER`, `NOTIFY` và chữ ký SHA-256 trên AppGallery Connect (xem docs/ARCHITECTURE.md).
- Đo và ghi lại trên thiết bị thật: kích thước gói HAP, RAM, độ trễ từ điện thoại tới đồng hồ, hiệu ứng pin, phản ứng khi tắt màn hình.
- Ghi lại danh sách model đã thử (GT 3/4/5, FIT...).

## Tiêu chí hoàn thành
- Video hoặc ảnh chụp chạy được trên ít nhất một thiết bị thật.
- Bảng số liệu đo và danh sách giới hạn phát hiện thêm, cập nhật vào docs/ARCHITECTURE.md.
