#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
FFI_MANIFEST="${ROOT_DIR}/core/roadsense-ffi/Cargo.toml"
JNILIBS_DIR="${ROOT_DIR}/apps/android/app/src/main/jniLibs"

PROFILE="release"
if [[ "${1:-}" == "--debug" ]]; then
  PROFILE="debug"
fi

resolve_ndk() {
  if [[ -n "${ANDROID_NDK_HOME:-}" && -d "${ANDROID_NDK_HOME}" ]]; then
    echo "${ANDROID_NDK_HOME}"
    return 0
  fi
  if [[ -n "${ANDROID_NDK_LATEST_HOME:-}" && -d "${ANDROID_NDK_LATEST_HOME}" ]]; then
    echo "${ANDROID_NDK_LATEST_HOME}"
    return 0
  fi
  local sdk_dir="${ANDROID_HOME:-${ANDROID_SDK_ROOT:-/opt/android-sdk}}"
  if [[ -d "${sdk_dir}/ndk" ]]; then
    local latest
    latest="$(ls -1d "${sdk_dir}/ndk/"* 2>/dev/null | sort -V | tail -n 1 || true)"
    if [[ -n "${latest}" && -d "${latest}" ]]; then
      echo "${latest}"
      return 0
    fi
  fi
  return 1
}

NDK_DIR="$(resolve_ndk || true)"
if [[ -z "${NDK_DIR}" ]]; then
  echo "Không tìm thấy Android NDK (ANDROID_NDK_HOME / ANDROID_HOME/ndk)." >&2
  exit 1
fi

HOST_OS="$(uname -s | tr '[:upper:]' '[:lower:]')"
HOST_ARCH="$(uname -m)"
if [[ "${HOST_OS}" == "linux" && "${HOST_ARCH}" == "x86_64" ]]; then
  HOST_TAG="linux-x86_64"
elif [[ "${HOST_OS}" == "darwin" ]]; then
  HOST_TAG="$(ls -1 "${NDK_DIR}/toolchains/llvm/prebuilt" | head -n 1)"
else
  HOST_TAG="$(ls -1 "${NDK_DIR}/toolchains/llvm/prebuilt" | head -n 1)"
fi

TOOLCHAIN_BIN="${NDK_DIR}/toolchains/llvm/prebuilt/${HOST_TAG}/bin"
if [[ ! -d "${TOOLCHAIN_BIN}" ]]; then
  echo "Không tìm thấy LLVM toolchain tại ${TOOLCHAIN_BIN}" >&2
  exit 1
fi

rustup target add aarch64-linux-android x86_64-linux-android >/dev/null 2>&1 || true

build_abi() {
  local rust_target="$1"
  local abi_dir="$2"
  local clang_prefix="$3"
  local env_upper="$4"

  local cc_bin="${TOOLCHAIN_BIN}/${clang_prefix}-clang"
  local cxx_bin="${TOOLCHAIN_BIN}/${clang_prefix}-clang++"
  local ar_bin="${TOOLCHAIN_BIN}/llvm-ar"

  echo "Đang biên dịch roadsense-ffi (${PROFILE}) cho ${abi_dir} (${rust_target})..."
  env \
    "CARGO_TARGET_${env_upper}_LINKER=${cc_bin}" \
    "CC_${rust_target//-/_}=${cc_bin}" \
    "CXX_${rust_target//-/_}=${cxx_bin}" \
    "AR_${rust_target//-/_}=${ar_bin}" \
    cargo build --manifest-path "${ROOT_DIR}/Cargo.toml" -p roadsense-ffi --target "${rust_target}" \
      $([[ "${PROFILE}" == "release" ]] && echo "--release" || true)

  mkdir -p "${JNILIBS_DIR}/${abi_dir}"
  cp "${ROOT_DIR}/target/${rust_target}/${PROFILE}/libroadsense_ffi.so" \
    "${JNILIBS_DIR}/${abi_dir}/libroadsense_ffi.so"
}

build_abi "aarch64-linux-android" "arm64-v8a" "aarch64-linux-android26" "AARCH64_LINUX_ANDROID"
build_abi "x86_64-linux-android" "x86_64" "x86_64-linux-android26" "X86_64_LINUX_ANDROID"

ls -lh "${JNILIBS_DIR}"/*/libroadsense_ffi.so
