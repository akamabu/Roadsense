.PHONY: test-spec test-data test-core test-replay test-watch test-all

test-spec:
	python3 spec/validate_specs.py

test-data:
	python3 -m pytest -v data-pipeline/osm-completeness/tests data-pipeline/province-pack/tests

test-core:
	cargo test --workspace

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

test-watch:
	@if [ -d apps/watch-huawei-lite/tests ]; then \
		node --test apps/watch-huawei-lite/tests/*.test.mjs; \
	else \
		echo "apps/watch-huawei-lite/tests chưa được tạo."; \
	fi

test-all: test-spec test-data test-core test-replay test-watch
