# Công cụ phát lại GPX (`gpx-replay`)

Công cụ dòng lệnh (Issue #8) phát lại vết GPS (`.gpx`) qua `roadsense-core` ở tốc độ tức thì hoặc theo thời gian thực/tua nhanh, đo độ trễ xử lý và kiểm chứng đối chiếu golden test trong CI.

## Cách chạy

```bash
# Chạy một kịch bản kèm kiểm tra golden test
cargo run -p gpx-replay -- \
  --gpx testdata/01-expressway-ct01/track.gpx \
  --roads testdata/01-expressway-ct01/roads.geojson \
  --signs testdata/01-expressway-ct01/signs.geojson \
  --golden testdata/01-expressway-ct01/expected.json

# Phát lại theo tốc độ 10x hoặc thời gian thực (1x)
cargo run -p gpx-replay -- \
  --gpx testdata/03-urban-boundary-r420/track.gpx \
  --roads testdata/03-urban-boundary-r420/roads.geojson \
  --signs testdata/03-urban-boundary-r420/signs.geojson \
  --speed-factor 10
```

Hoặc chạy toàn bộ 5 kịch bản trong một lệnh:

```bash
make test-replay
```

## Tham khảo phát lại GPX trên app Android & iOS

Tham khảo cách tiếp cận tách biệt bộ test của **SrednaBG** (MIT, <https://github.com/demosten-com/SrednaBG>):
- **Android:** Ở bản debug có thể phát broadcast GPS giả lập (`mock=true`) tạm thời bỏ qua FusedLocationProvider trong lúc test trên máy ảo (`adb`).
- **iOS:** Ở Xcode Simulator dùng `xcrun simctl location <udid> start track.gpx` để `CLLocationManager` tự nội suy `speed` và `course` đúng như thiết bị thật mà không cần hook vào app.
- Ở tầng lõi Rust (`core/`), `gpx-replay` đọc thẳng `<trkpt>` để kiểm thử logic thuật toán chỉ trong vài mili-giây trên CI trước khi đưa lên thiết bị.
