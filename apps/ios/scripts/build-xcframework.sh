#!/usr/bin/env bash
set -euo pipefail

if [[ "$(uname -s)" != "Darwin" ]]; then
  echo "build-xcframework.sh yêu cầu macOS với Xcode và Apple SDK để biên dịch target Apple." >&2
  exit 1
fi

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
OUT_DIR="${ROOT_DIR}/apps/ios/RoadSenseKit/Binaries"
mkdir -p "${OUT_DIR}"

# Các target phổ biến cho iOS + iOS Simulator (arm64/x86_64)
rustup target add aarch64-apple-ios aarch64-apple-ios-sim x86_64-apple-ios

cargo build --manifest-path "${ROOT_DIR}/Cargo.toml" --release -p roadsense-ffi --target aarch64-apple-ios
cargo build --manifest-path "${ROOT_DIR}/Cargo.toml" --release -p roadsense-ffi --target aarch64-apple-ios-sim
cargo build --manifest-path "${ROOT_DIR}/Cargo.toml" --release -p roadsense-ffi --target x86_64-apple-ios

lipo -create \
  "${ROOT_DIR}/target/aarch64-apple-ios-sim/release/libroadsense_ffi.a" \
  "${ROOT_DIR}/target/x86_64-apple-ios/release/libroadsense_ffi.a" \
  -output "${OUT_DIR}/libroadsense_ffi-sim.a"

rm -rf "${OUT_DIR}/RoadSenseFFI.xcframework"
xcodebuild -create-xcframework \
  -library "${ROOT_DIR}/target/aarch64-apple-ios/release/libroadsense_ffi.a" \
  -headers "${ROOT_DIR}/core/roadsense-ffi/include" \
  -library "${OUT_DIR}/libroadsense_ffi-sim.a" \
  -headers "${ROOT_DIR}/core/roadsense-ffi/include" \
  -output "${OUT_DIR}/RoadSenseFFI.xcframework"

echo "Đã tạo ${OUT_DIR}/RoadSenseFFI.xcframework"
