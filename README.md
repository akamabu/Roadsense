# RoadSense

Ứng dụng dẫn đường mã nguồn mở cho ô tô tại Việt Nam, **cảnh báo biển báo và camera giao thông**, chạy trên điện thoại và đồng hồ thông minh (**Huawei Watch**, **Apple Watch**).

> **Trạng thái:** đã hoàn thiện nền tảng MVP cho đặc tả (`spec/`), pipeline dữ liệu OSM (`data-pipeline/`), lõi Rust + GPX replay (`core/`, `tools/`), prototype mặt đồng hồ Huawei Lite (`apps/watch-huawei-lite/`), cầu nối Android Wear Engine (`apps/android-wear-bridge/`), tài liệu kiến trúc/pháp lý (`docs/`) và CI. App mobile đầy đủ, Apple Watch và đo đạc trên đồng hồ Huawei vật lý là các bước tiếp theo.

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
├─ spec/                      JSON Schema, bảng tốc độ Thông tư 38/2024, mã biển QCVN 41 & script validate
├─ core/roadsense-core/       Lõi Rust: map matching, quy tắc tốc độ, look-ahead & alert engine
├─ data-pipeline/             Đo độ phủ OSM Việt Nam (`osm-completeness`) & đóng gói dữ liệu theo tỉnh (`province-pack`)
├─ tools/gpx-replay/          CLI phát lại GPX & kiểm định golden tests
├─ testdata/                  5 kịch bản GPX golden test (cao tốc, quốc lộ, đô thị, camera, mất GPS hầm)
├─ apps/watch-huawei-lite/    Prototype mặt đồng hồ Huawei Lite Wearable (FA model HML/CSS/JS)
├─ apps/android-wear-bridge/  Adapter Kotlin cho Huawei Wear Engine (P2P + fallback NOTIFY <= 400 ký tự)
├─ docs/                      Kiến trúc, nguồn dữ liệu, đối chiếu OSM Wiki/TT38, pháp lý & bảng đo đạc đồng hồ
├─ .github/workflows/         CI (`ci.yml`) & đo độ phủ OSM hàng tuần (`osm-completeness.yml`)
├─ issues/ & scripts/         Mô tả issue & script tạo issue ban đầu
└─ Makefile                   Tập hợp lệnh kiểm thử (`test-spec`, `test-data`, `test-core`, `test-replay`, `test-watch`, `test-all`)
```

## Bắt đầu

- Chạy toàn bộ kiểm thử tự động: `make test-all`
- Đọc [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), [docs/DATA-SOURCES.md](docs/DATA-SOURCES.md) và [docs/LEGAL.md](docs/LEGAL.md).
- Xem [docs/HUAWEI-LITE-BENCHMARK.md](docs/HUAWEI-LITE-BENCHMARK.md) nếu bạn có đồng hồ Huawei thật để đo đạc cho Issue #9.
- Xem [issues/](issues/) và trang GitHub Issues để chọn việc tiếp theo.

## Giấy phép

- **Mã nguồn:** [MIT](LICENSE).
- **Dữ liệu:** [ODbL 1.0](DATA_LICENSE.md) (kế thừa từ OpenStreetMap). Ứng dụng phải hiển thị "© OpenStreetMap contributors".
- Nguồn và nghĩa vụ ghi nguồn xem [NOTICE](NOTICE).

## Miễn trừ trách nhiệm

RoadSense chỉ hỗ trợ lái xe. Người lái luôn phải tuân thủ biển báo thực tế, tín hiệu giao thông và hiệu lệnh của lực lượng chức năng. Dữ liệu có thể thiếu hoặc lỗi thời.
