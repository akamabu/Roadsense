# RoadSense FFI (`roadsense-ffi`)

Lớp giao tiếp đa nền tảng (C ABI & Android JNI) bọc [`roadsense-core`](../roadsense-core/README.md), cho phép Android (Kotlin/JNI), iOS và watchOS (Swift qua `CRoadSenseFFI`) dùng chung hoàn toàn một lõi định vị/cảnh báo Rust.

## Thành phần

- [`include/roadsense_ffi.h`](include/roadsense_ffi.h): Header C99/C11 thuần (giấy phép MIT) định nghĩa `RoadSenseHandle`, các hàm khởi tạo từ GeoJSON/`.geojson.gz` hoặc chuỗi JSON, xử lý điểm GPS trả JSON kết quả (gồm `watch_payload_minified` và `watch_payload_bytes`), tra cứu tốc độ mặc định TT 38/2024 và giải phóng bộ nhớ.
- [`src/lib.rs`](src/lib.rs): Triển khai C ABI bọc `std::panic::catch_unwind` và `Mutex<OwnedRoadSenseEngine>`, kèm unit test Rust.
- [`src/jni_bridge.rs`](src/jni_bridge.rs): Cầu nối JNI cho lớp Kotlin `dev.roadsense.android.core.RoadSenseNativeBridge`.
- [`tests/c_abi_smoke.c`](tests/c_abi_smoke.c): Kiểm thử tích hợp bằng C11 biên dịch qua `gcc` với `-Wall -Wextra -Werror`.

## Biên dịch & kiểm thử trên Linux / CI

```bash
cargo test --workspace
cargo build -p roadsense-ffi
gcc -std=c11 -Wall -Wextra -Werror core/roadsense-ffi/tests/c_abi_smoke.c \
  -Icore/roadsense-ffi/include -Ltarget/debug -lroadsense_ffi \
  -o /tmp/c_abi_smoke
LD_LIBRARY_PATH=target/debug /tmp/c_abi_smoke
```

## Biên dịch cho thiết bị di động (khi build app release)

- **Android (ABI `arm64-v8a`, `armeabi-v7a`, `x86_64`)**: cần cài Android NDK và `cargo-ndk`:
  ```bash
  cargo ndk -t arm64-v8a -t armeabi-v7a -t x86_64 -o apps/android/app/src/main/jniLibs build --release -p roadsense-ffi
  ```
- **iOS / watchOS (`XCFramework`)**: cần macOS với Xcode; xem [`apps/ios/scripts/build-xcframework.sh`](../../apps/ios/scripts/build-xcframework.sh).
