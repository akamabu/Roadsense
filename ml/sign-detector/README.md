# RoadSense Traffic-Sign Detector Pipeline (`ml/sign-detector`)

Khung chuẩn hóa nhãn CV và kiểm soát tuân thủ giấy phép/quyền riêng tư cho bài toán nhận diện biển báo Việt Nam (QCVN 41:2024) từ ảnh hành trình/đường phố:

- [`qcvn41_label_map.yaml`](qcvn41_label_map.yaml): 21 lớp ưu tiên (P.127 tốc độ 40–120, DP.134/DP.135, R.420/R.421, P.125/P.126/DP.133, P.123a/b, P.124a, P.115, I.431, IE.472a), đối chiếu 100% với [`spec/qcvn41-codes.yaml`](../../spec/qcvn41-codes.yaml) và [`spec/sign-feature.schema.json`](../../spec/sign-feature.schema.json).
- [`dataset_guard.py`](dataset_guard.py): chặn tự động mọi dataset có giấy phép `CC-BY-NC*` (ví dụ Zalo AI 2025), `GPL`/`AGPL` hoặc không rõ giấy phép; chỉ cho phép các bộ dữ liệu tương thích MIT (`CC-BY-4.0`, `MIT`, `Apache-2.0`, `ODbL-1.0`).
- [`inference_to_report.py`](inference_to_report.py): chuyển dự đoán của mô hình ONNX/YOLO thành báo cáo gửi [`tools/moderation-web`](../../tools/moderation-web/README.md), bắt buộc cờ `faces_and_plates_blurred=True` theo Luật Bảo vệ dữ liệu cá nhân 91/2025/QH15.

## Kiểm thử

```bash
python3 -m pytest -v ml/sign-detector/tests
# hoặc:
make test-ml
```
