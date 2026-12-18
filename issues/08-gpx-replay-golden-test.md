# [tools] Công cụ phát lại GPX và golden test cho cảnh báo
labels: tools

## Bối cảnh
Không thể kiểm thử cảnh báo bằng cách lái xe mỗi lần sửa code. Cần phát lại vết GPS đã ghi và so sánh với kết quả mong đợi.

## Việc cần làm
- Viết công cụ dòng lệnh nhận file GPX và gói dữ liệu, phát lại theo thời gian thực hoặc tua nhanh, in ra các sự kiện cảnh báo kèm thời điểm.
- Tạo thư mục `testdata/` có ít nhất 5 vết GPX (có thể tổng hợp nhân tạo) và file kết quả mong đợi: cao tốc, đô thị, ranh giới khu đông dân cư, đường gom song song, hầm.
- Tích hợp vào CI: lệch kết quả mong đợi thì fail.
- Tham khảo cách SrednaBG phát lại GPX cho cả Android và iOS.

## Tiêu chí hoàn thành
- `make test-replay` (hoặc tương đương) chạy được trong CI.
- Hướng dẫn thêm vết mới trong README của thư mục.
