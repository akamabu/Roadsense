# Đo đạc Huawei Watch (Lite Wearable) — Issue #9

Tài liệu ghi nhận tách biệt rõ **số liệu đã đo từ mã nguồn/kiểm thử phần mềm** và **số liệu phần cứng trên đồng hồ vật lý** (tuyệt đối không ước lượng khi chưa chạy trên thiết bị thật).

## 1. Số liệu đã kiểm chứng trong phần mềm

| Hạng mục | Kết quả đo được | Nguồn kiểm chứng |
|---|---|---|
| Kích thước gói `watch-payload` (mẫu `spec/examples/`) | Tối đa **90 B** (< 256 B mục tiêu, < 1024 B giới hạn Wear Engine) | `python3 spec/validate_specs.py` & `node --test apps/watch-huawei-lite/tests/*.test.mjs` |
| Kích thước gói `watch-payload` thực tế qua GPX Replay (5 kịch bản) | Tối đa **95 B** | `make test-replay` (`tools/gpx-replay`) |
| Kiểm thử parser & UI state machine JS (`payload.js`) | **3/3 test PASS** | `node --test apps/watch-huawei-lite/tests/*.test.mjs` |
| Độ dài thông báo dự phòng `NOTIFY` (Android bridge) | Tối đa **400 ký tự** (rút gọn tiếng Việt) | [`WatchPayloadCodec.kt`](../apps/android-wear-bridge/src/main/kotlin/dev/roadsense/wear/huawei/WatchPayloadCodec.kt) |

## 2. Bảng đo đạc trên thiết bị vật lý (chờ người bảo trì/cộng tác viên đo)

Môi trường CI/VM không có DevEco Studio Lite Wearable SDK và đồng hồ Huawei vật lý; toàn bộ các chỉ số dưới đây cần giữ nguyên trạng thái **Chờ đo trên thiết bị thật** cho tới khi có nhật ký/video chạy thực tế.

| Model thử nghiệm | HarmonyOS / Firmware | Kích thước gói HAP | RAM khi chạy | Độ trễ điện thoại -> đồng hồ | Tiêu hao pin (%/giờ) | Hành vi khi tắt màn hình / về Home | Ghi chú |
|---|---|---|---|---|---|---|---|
| Huawei WATCH GT 3 | Chờ đo trên thiết bị thật | Chờ đo trên thiết bị thật | Chờ đo trên thiết bị thật | Chờ đo trên thiết bị thật | Chờ đo trên thiết bị thật | Chờ đo trên thiết bị thật | Kiểm tra `brightness.setKeepScreenOn` + P2P `ping` |
| Huawei WATCH GT 4 | Chờ đo trên thiết bị thật | Chờ đo trên thiết bị thật | Chờ đo trên thiết bị thật | Chờ đo trên thiết bị thật | Chờ đo trên thiết bị thật | Chờ đo trên thiết bị thật | Kiểm tra màn hình 466x466 |
| Huawei WATCH GT 5 | Chờ đo trên thiết bị thật | Chờ đo trên thiết bị thật | Chờ đo trên thiết bị thật | Chờ đo trên thiết bị thật | Chờ đo trên thiết bị thật | Chờ đo trên thiết bị thật | Chú ý HarmonyOS 5+ và quyền Wear Engine |
| Huawei WATCH FIT 2 / FIT 3 | Chờ đo trên thiết bị thật | Chờ đo trên thiết bị thật | Chờ đo trên thiết bị thật | Chờ đo trên thiết bị thật | Chờ đo trên thiết bị thật | Chờ đo trên thiết bị thật | Kiểm tra bố cục chữ trên màn hình chữ nhật nếu bổ sung `distroFilter` |

## 3. Quy trình ghi nhận kết quả mới

Khi chạy thử trên đồng hồ thật (Issue #9):
1. Điền thông số thực đo kèm ảnh/video hoặc log `adb logcat` / DevEco Profiler vào bảng mục 2.
2. Cập nhật thêm giới hạn phát hiện mới (ví dụ: giới hạn số lần `vibrator.vibrate`, khoảng thời gian màn hình giữ sáng tối đa, lỗi Wear Engine `errorCode`) vào [`docs/ARCHITECTURE.md`](ARCHITECTURE.md).
