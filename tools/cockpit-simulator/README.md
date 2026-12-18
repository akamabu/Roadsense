# Buồng lái mô phỏng 3 màn hình (`tools/cockpit-simulator`)

Công cụ mô phỏng khoang lái tương tác nối **trực tiếp vào lõi Rust thật (`roadsense-ffi`)** qua `ctypes`, đồng bộ theo thời gian thực trên 3 màn hình:

1. **Android HUD:** Tốc độ tức thời, biển vector QCVN 41:2024, vòng cung nhả ga êm (`coast_down`), cự ly an toàn Điều 11 TT 38/2024, dải đo tốc độ trung bình (`average_speed_zone`), nút đảo gương **HUD kính lái** (`scaleX = -1`), chế độ **Gia đình đang ngủ** (tắt TTS, chỉ rung đồng hồ), **Đường trơn/mưa**, và **Ghim 1 chạm** xuất JSON tương thích `tools/moderation-web`.
2. **Huawei Watch (mặt tròn):** Hiển thị theo đúng gói tin JSON `< 256 B`, hỗ trợ kiểm thử tình huống đứt kênh P2P để chuyển sang thông báo dự phòng `NOTIFY <= 400 ký tự` và mô phỏng tiết tấu rung `Haptic Alphabet`.
3. **Apple Watch Smart Stack:** Live Activity gọn nhẹ + kiểm chứng bộ lọc rung `HapticThrottle >= 100 ms`.

## Chạy cục bộ

```bash
cargo build -p roadsense-ffi
python3 tools/cockpit-simulator/simulator_server.py --port 8787
```

Sau đó mở trình duyệt tại `http://127.0.0.1:8787`.

## Kiểm thử tự động

```bash
cargo build -p roadsense-ffi
python3 -m unittest discover -s tools/cockpit-simulator/tests -v
```
