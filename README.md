# RoadSense

Ứng dụng dẫn đường mã nguồn mở cho ô tô tại Việt Nam, **cảnh báo biển báo và camera giao thông**, chạy trên điện thoại và đồng hồ thông minh (**Huawei Watch**, **Apple Watch**).

> **Trạng thái:** giai đoạn thiết kế. Repo hiện có đặc tả (spec), tài liệu kiến trúc và danh sách việc đầu tiên. Chưa có bản chạy được.

## Mục tiêu

- Cảnh báo sớm, bằng giọng nói và rung cổ tay: tốc độ tối đa, vào/ra khu đông dân cư, cấm vượt/hết cấm vượt, camera giám sát tốc độ và phạt nguội, trạm thu phí, trạm dừng nghỉ.
- Chạy offline theo gói dữ liệu từng tỉnh, có chế độ "lái tự do" (không cần nhập điểm đến).
- Dữ liệu minh bạch: lấy từ OpenStreetMap và các nguồn có giấy phép rõ ràng, cộng đồng cùng kiểm duyệt và đóng góp ngược.

## Nguyên tắc thiết kế

1. **Điện thoại làm phần nặng, đồng hồ chỉ hiển thị.** GPS, map matching, tra cứu biển báo đều nằm trên điện thoại. Đồng hồ nhận gói tin nhỏ (dưới 1 KB) và rung.
2. **Lõi dùng chung, adapter riêng cho từng nền tảng.** Logic cảnh báo viết một lần (Rust), mỗi loại đồng hồ chỉ là một adapter.
3. **Tách giấy phép mã nguồn và dữ liệu.** Xem phần Giấy phép.
4. **An toàn trước tiên.** Không thao tác phức tạp khi đang lái, không có tính năng né chốt kiểm tra nồng độ cồn.

## Cấu trúc repo

```
roadsense/
├─ spec/           JSON Schema, bảng tốc độ Thông tư 38/2024, danh mục mã biển QCVN 41
├─ core/           (sắp có) lõi Rust: map matching, look-ahead, alert engine
├─ data-pipeline/  (sắp có) Geofabrik PBF -> gói dữ liệu theo tỉnh
├─ apps/           (sắp có) android, ios, watch-huawei-lite, watch-huawei-smart, watch-apple
├─ tools/          (sắp có) phát lại GPX, web kiểm duyệt
├─ docs/           kiến trúc, nguồn dữ liệu
├─ issues/         10 issue đầu tiên (xem scripts/create-issues.sh)
└─ scripts/
```

## Bắt đầu

- Đọc [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) và [docs/DATA-SOURCES.md](docs/DATA-SOURCES.md).
- Xem [issues/](issues/) để chọn việc. Các issue có nhãn `good first issue` dành cho người mới.
- Tạo issue lên GitHub: `./scripts/create-issues.sh` (cần GitHub CLI `gh`).

## Giấy phép

- **Mã nguồn:** [MIT](LICENSE).
- **Dữ liệu:** [ODbL 1.0](DATA_LICENSE.md) (kế thừa từ OpenStreetMap). Ứng dụng phải hiển thị "© OpenStreetMap contributors".
- Nguồn và nghĩa vụ ghi nguồn xem [NOTICE](NOTICE).

## Miễn trừ trách nhiệm

RoadSense chỉ hỗ trợ lái xe. Người lái luôn phải tuân thủ biển báo thực tế, tín hiệu giao thông và hiệu lệnh của lực lượng chức năng. Dữ liệu có thể thiếu hoặc lỗi thời.
