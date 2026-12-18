.PHONY: test-spec test-data test-core test-ffi test-replay test-simulator test-watch build-android-native test-android test-moderation test-ml test-all

test-spec:
	python3 spec/validate_specs.py

test-data:
	python3 -m pytest -v data-pipeline/osm-completeness/tests data-pipeline/province-pack/tests data-pipeline/external-sources/tests

test-core:
	cargo test --workspace

test-ffi:
	cargo build -p roadsense-ffi
	diff -u core/roadsense-ffi/include/roadsense_ffi.h apps/ios/RoadSenseKit/Sources/CRoadSenseFFI/include/roadsense_ffi.h
	@bin=$$(mktemp) && \
	trap 'rm -f "$$bin"' EXIT && \
	gcc -std=c11 -Wall -Wextra -Werror core/roadsense-ffi/tests/c_abi_smoke.c \
		-Icore/roadsense-ffi/include -Ltarget/debug -lroadsense_ffi -o "$$bin" && \
	LD_LIBRARY_PATH=target/debug "$$bin"
	@if command -v clang >/dev/null 2>&1; then \
		clang -std=c11 -Wall -Wextra -Werror -fsyntax-only core/roadsense-ffi/include/roadsense_ffi.h; \
	fi

test-replay:
	cargo build -p gpx-replay
	@for d in testdata/0*; do \
		echo "=== Golden replay: $$d ==="; \
		cargo run -q -p gpx-replay -- \
			--gpx "$$d/track.gpx" \
			--roads "$$d/roads.geojson" \
			--signs "$$d/signs.geojson" \
			--golden "$$d/expected.json"; \
	done

test-simulator:
	cargo build -p roadsense-ffi
	python3 -m unittest discover -s tools/cockpit-simulator/tests -v

test-watch:
	node --test apps/watch-huawei-lite/tests/*.test.mjs apps/watch-huawei-smart/tests/*.test.mjs

build-android-native:
	./apps/android/scripts/build-rust-jni.sh

test-android:
	cargo build -p roadsense-ffi
	gradle -p apps/android --no-daemon :wear-bridge:test :app:testFossDebugUnitTest :app:testHuaweiDebugUnitTest :app:assembleFossDebug :app:assembleHuaweiDebug

test-moderation:
	python3 -m pytest -v tools/moderation-web/tests

test-ml:
	python3 -m pytest -v ml/sign-detector/tests

test-all: test-spec test-data test-core test-ffi test-replay test-simulator test-watch test-android test-moderation test-ml
