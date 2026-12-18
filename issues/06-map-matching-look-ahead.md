# [core] Map matching và tìm biển phía trước theo hướng di chuyển
labels: core

## Bối cảnh
Lỗi gây khó chịu nhất của app cảnh báo là báo nhầm camera/biển ở chiều ngược lại hoặc ở đường gom song song. Cần ghép vị trí GPS vào đúng đoạn đường và đúng chiều.

## Việc cần làm
- Cài map matching đơn giản (ví dụ HMM hoặc gần nhất kèm hướng) từ chuỗi GPS (lat, lon, tốc độ, hướng, độ chính xác) vào các `way` của gói dữ liệu.
- Với vị trí đã ghép, tìm các biển trong cự ly N mét phía trước theo tuyến (nếu đang dẫn đường) hoặc theo hướng đi (nếu lái tự do), lọc theo `bearing`, `way.direction`, `applies_to.vehicles`.
- Xử lý quy tắc hết hiệu lực (`ends_at`): giữ giới hạn tốc độ hiện tại cho tới khi gặp nút giao tiếp giáp hoặc biển hết lệnh.
- Trả về "trạng thái đường hiện tại" (giới hạn tốc độ, đang trong khu đông dân cư không, cấm vượt không) và danh sách biển sắp tới.
- Tài liệu hóa cách xử lý khi GPS kém (hầm, cầu vượt, đường song song).

## Tiêu chí hoàn thành
- Test với các vết GPX (xem issue #8): không báo camera chiều ngược lại, không báo ở đường gom.
- Độ trễ xử lý mỗi điểm GPS đo được và ghi lại.
