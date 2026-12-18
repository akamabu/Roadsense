# RoadSense

Ứng dụng dẫn đường mã nguồn mở cho ô tô tại Việt Nam, **cảnh báo biển báo và camera giao thông**, chạy trên điện thoại và đồng hồ thông minh (**Huawei Watch**, **Apple Watch**).

> **Trạng thái:** đã hoàn thiện đặc tả (`spec/`), pipeline dữ liệu OSM (`data-pipeline/`), lõi Rust + GPX replay 7 kịch bản (`core/roadsense-core/`, `tools/gpx-replay/`), cầu nối C ABI/JNI (`core/roadsense-ffi/`), ứng dụng Android + bridge Wear Engine (`apps/android/`, `apps/android-wear-bridge/`), prototype Huawei Watch Lite & Smart (`apps/watch-huawei-lite/`, `apps/watch-huawei-smart/`), bộ khung Swift iOS/watchOS (`apps/ios/`, `apps/watch-apple/`), buồng lái mô phỏng 3 màn hình (`tools/cockpit-simulator/`), công cụ web kiểm duyệt cộng đồng (`tools/moderation-web/`) và CI. Các hạng mục cần thiết bị vật lý/SDK độc quyền (đo đạc trên Huawei Watch thật, build `.ipa`/`.hap`, ký AppGallery/Apple Developer, rà soát pháp lý VN) được tách rõ ràng để người bảo trì hoàn tất.

## Mục tiêu

- Cảnh báo sớm, bằng giọng nói và rung cổ tay: tốc độ tối đa, vào/ra khu đông dân cư, cấm vượt/hết cấm vượt, camera giám sát tốc độ và phạt nguội, trạm thu phí, trạm dừng nghỉ.
- Chạy offline theo gói dữ liệu từng tỉnh, có chế độ "lái tự do" (không cần nhập điểm đến).
- Dữ liệu minh bạch: lấy từ OpenStreetMap và các nguồn có giấy phép rõ ràng, cộng đồng cùng kiểm duyệt và đóng góp ngược.

## Nguyên tắc thiết kế

1. **Điện thoại làm phần nặng, đồng hồ chỉ hiển thị.** GPS, map matching, tra cứu biển báo đều nằm trên điện thoại. Đồng hồ nhận gói tin nhỏ (dưới 1 KB) và rung.
2. **Lõi dùng chung, adapter riêng cho từng nền tảng.** Logic cảnh báo viết một lần (Rust), chia sẻ qua C ABI & JNI cho điện thoại/đồng hồ.
3. **Tách giấy phép mã nguồn và dữ liệu.** Xem phần Giấy phép.
4. **An toàn trước tiên.** Không thao tác phức tạp khi đang lái, không có tính năng né chốt kiểm tra nồng độ cồn.

## Cấu trúc repo

```
roadsense/
├─ spec/                      JSON Schema, Thông tư 38/2024, mã QCVN 41, 34 tỉnh (`provinces-vn-34.yaml`), style MapLibre (`map-style-vn.json`) & `validate_specs.py`
├─ core/
│  ├─ roadsense-core/         Lõi Rust: map matching, quy tắc tốc độ, look-ahead & alert engine
│  └─ roadsense-ffi/          C ABI (`roadsense_ffi.h`) & Android JNI bridge + C11 smoke test
├─ data-pipeline/             `osm-completeness`, đóng gói 34 tỉnh (`province-pack` + `build_catalog.py`), & nguồn ngoài Mapillary/Overture (`external-sources`)
├─ ml/
│  └─ sign-detector/          Chuẩn nhãn QCVN 41 CV, `dataset_guard.py` (chặn CC-BY-NC/GPL) & chuyển báo cáo kiểm duyệt bắt buộc làm mờ biển số/mặt
├─ apps/
│  ├─ android/                App Android (`foss` + `huawei` Wear Engine 5.0.3.304, NDK `build-rust-jni.sh`, catalog 34 tỉnh, demo assets, TTS & JNI tests)
│  ├─ android-wear-bridge/    Adapter Kotlin Huawei Wear Engine (P2P + fallback NOTIFY <= 400 ký tự, JUnit tests)
│  ├─ watch-huawei-lite/      Prototype mặt đồng hồ Huawei Lite Wearable (FA model HML/CSS/JS)
│  ├─ watch-huawei-smart/     Prototype Huawei Smart Wearable (HarmonyOS Stage Model ArkTS)
│  ├─ ios/                    Swift Package `RoadSenseKit` (live FFI trên macOS CI), app SwiftUI & Live Activity WidgetExtension
│  └─ watch-apple/            Ứng dụng đồng hành watchOS 10+ & HapticThrottle (>= 100 ms)
├─ tools/
│  ├─ cockpit-simulator/      Buồng lái mô phỏng 3 màn hình (Phone HUD + Huawei Watch + Apple Watch) chạy trực tiếp `libroadsense_ffi.so`
│  ├─ gpx-replay/             CLI phát lại GPX & kiểm định golden tests
│  └─ moderation-web/         Web báo cáo & kiểm duyệt cộng đồng -> xuất GeoJSON / OSM Notes
├─ testdata/                  7 kịch bản GPX golden test (cao tốc, quốc lộ, đô thị, camera, mất GPS hầm, đoạn tốc độ trung bình, vách tốc độ theo làn/giờ)
├─ docs/                      Kiến trúc, nguồn dữ liệu, đối chiếu OSM Wiki/TT38, pháp lý & bảng đo đạc đồng hồ
├─ .github/workflows/         CI 5-job đa nền tảng (`ci.yml`), đóng gói tỉnh (`build-province-packs.yml`) & `osm-completeness.yml`
├─ issues/ & scripts/         Mô tả issue & script tạo issue ban đầu
└─ Makefile                   Tập hợp lệnh kiểm thử toàn bộ (`make test-all`)
```

## Bắt đầu

- Chạy toàn bộ bộ kiểm thử tự động: `make test-all`
- Chạy buồng lái mô phỏng 3 màn hình trực tiếp qua Rust FFI: `make test-simulator && python3 tools/cockpit-simulator/simulator_server.py --port 8770`
- Chạy web kiểm duyệt cộng đồng cục bộ: `python3 tools/moderation-web/moderation_server.py --port 8765`
- Đọc [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), [docs/DATA-SOURCES.md](docs/DATA-SOURCES.md) và [docs/LEGAL.md](docs/LEGAL.md).
- Xem [docs/HUAWEI-LITE-BENCHMARK.md](docs/HUAWEI-LITE-BENCHMARK.md) nếu bạn có đồng hồ Huawei thật để đo đạc cho Issue #9.
- Xem [issues/](issues/) và trang GitHub Issues để chọn việc tiếp theo.

## Giấy phép

- **Mã nguồn:** [MIT](LICENSE).
- **Dữ liệu:** [ODbL 1.0](DATA_LICENSE.md) (kế thừa từ OpenStreetMap). Ứng dụng phải hiển thị "© OpenStreetMap contributors".
- Nguồn và nghĩa vụ ghi nguồn xem [NOTICE](NOTICE).

## Miễn trừ trách nhiệm

RoadSense chỉ hỗ trợ lái xe. Người lái luôn phải tuân thủ biển báo thực tế, tín hiệu giao thông và hiệu lệnh của lực lượng chức năng. Dữ liệu có thể thiếu hoặc lỗi thời.
