# [spec] Đối chiếu danh mục mã biển QCVN 41:2024 với văn bản chính thức
labels: spec,good first issue

## Bối cảnh
`spec/qcvn41-codes.yaml` được soạn từ báo cáo nghiên cứu và tất cả mã đang ở trạng thái `unverified`. Một số mã (camera, trạm thu phí, DP.127, DP.127d) còn mơ hồ. Việc này không cần biết code.

## Việc cần làm
- Mở PDF chính thức: https://datafiles.chinhphu.vn/cpp/files/vbpq/2024/11/51-bgtvt-kem.pdf
- Với mỗi mã trong YAML: kiểm tra tên, ý nghĩa, và quy tắc hết hiệu lực (tới nút giao tiếp giáp, tới biển hết lệnh). Đổi `status` thành `verified` và ghi số trang.
- Xác định ý nghĩa của `DP.127`, `DP.127d`; bổ sung nếu liên quan.
- Kiểm tra camera có biển chuẩn không (báo cáo nói không có mã riêng; biển phụ S.509 có liên quan không?).
- Bổ sung biển phụ liên quan (S.505 loại xe, S.508 khung giờ).
- Theo dõi QCVN 41:2026/BXD (dự thảo): ghi chú các thay đổi ảnh hưởng mã biển, và kiểm tra đã ký ban hành chưa.

## Tiêu chí hoàn thành
- Không còn mã `unverified` trong phạm vi MVP (tốc độ, khu đông dân cư, cấm vượt).
- Phần còn lại ghi rõ lý do chưa xác minh được.
