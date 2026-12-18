/*
 * RoadSense FFI C ABI Header (MIT License)
 * Copyright (c) 2026 RoadSense contributors
 */

#ifndef ROADSENSE_FFI_H
#define ROADSENSE_FFI_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef struct RoadSenseHandle RoadSenseHandle;

/**
 * Trả về chuỗi phiên bản tĩnh của thư viện (không giải phóng con trỏ này).
 */
const char *roadsense_version(void);

/**
 * Khởi tạo engine từ tệp GeoJSON hoặc `.geojson.gz` trên thiết bị.
 * Trả về NULL nếu lỗi và ghi thông báo lỗi UTF-8 vào err_buf (nếu khác NULL).
 */
RoadSenseHandle *roadsense_engine_new_from_files(
    const char *roads_path,
    const char *signs_path,
    const char *vehicle_class,
    bool initial_urban,
    char *err_buf,
    size_t err_buf_len
);

/**
 * Khởi tạo engine trực tiếp từ chuỗi JSON FeatureCollection trong bộ nhớ.
 * Trả về NULL nếu lỗi và ghi thông báo lỗi UTF-8 vào err_buf (nếu khác NULL).
 */
RoadSenseHandle *roadsense_engine_new_from_json(
    const char *roads_json,
    const char *signs_json,
    const char *vehicle_class,
    bool initial_urban,
    char *err_buf,
    size_t err_buf_len
);

/**
 * Cập nhật nhóm phương tiện theo Thông tư 38/2024 khi xe đang chạy.
 * Trả về 0 nếu thành công, -1 nếu handle hoặc vehicle_class không hợp lệ.
 */
int32_t roadsense_engine_set_vehicle(
    RoadSenseHandle *handle,
    const char *vehicle_class
);

/**
 * Cập nhật làn xe hiện tại (1..=8), truyền <= 0 để xóa lọc theo làn.
 * Trả về 0 nếu thành công, -1 nếu handle NULL hoặc làn > 8.
 */
int32_t roadsense_engine_set_lane(
    RoadSenseHandle *handle,
    int32_t lane
);

/**
 * Bật/tắt chế độ mặt đường trơn/mưa (+30% cự ly an toàn và cảnh báo nhả ga sớm hơn).
 * Trả về 0 nếu thành công, -1 nếu handle NULL.
 */
int32_t roadsense_engine_set_wet_road(
    RoadSenseHandle *handle,
    bool wet_road
);

/**
 * Xử lý một điểm GPS và trả về JSON chứa state, upcoming, alert, watch_payload_minified, watch_payload_bytes.
 * Người gọi PHẢI giải phóng chuỗi trả về bằng `roadsense_string_free`. Trả về NULL nếu handle NULL.
 */
char *roadsense_engine_process_fix_json(
    RoadSenseHandle *handle,
    int64_t timestamp_ms,
    double lat,
    double lon,
    double speed_kmh,
    double heading_deg,
    double accuracy_m
);

/**
 * Tra cứu tốc độ tối đa mặc định theo Thông tư 38/2024/TT-BGTVT (km/h).
 * road_type: "dual_or_oneway_multilane", "two_way_or_oneway_single", "motorway".
 * Trả về -1 nếu tham số không hợp lệ.
 */
int32_t roadsense_default_speed_limit_kmh(
    const char *vehicle_class,
    const char *road_type,
    bool in_urban
);

/**
 * Tra cứu cự ly an toàn tối thiểu (mét) theo Điều 11 Thông tư 38/2024/TT-BGTVT.
 * Trả về -1 nếu tốc độ < 60 km/h hoặc ngoài phạm vi bảng quy tắc.
 */
int32_t roadsense_safe_distance_m(
    uint16_t speed_kmh,
    bool wet_road
);

/**
 * Giải phóng chuỗi JSON được cấp phát bởi `roadsense_engine_process_fix_json`
 * hoặc các hàm trả chuỗi của engine.
 */
void roadsense_string_free(char *ptr);

/**
 * Trả về JSON tổng kết điểm an toàn chuyến đi (TripScorecard).
 * Người gọi PHẢI giải phóng bằng `roadsense_string_free`. Trả về NULL nếu handle NULL.
 */
char *roadsense_engine_trip_scorecard_json(RoadSenseHandle *handle);

/**
 * Xuất chuỗi GPX 1.1 ẩn danh tự cắt bỏ `trim_ends_m` mét ở hai đầu hành trình.
 * Người gọi PHẢI giải phóng bằng `roadsense_string_free`. Trả về NULL nếu handle NULL.
 */
char *roadsense_engine_export_anonymized_gpx(
    RoadSenseHandle *handle,
    double trim_ends_m
);

/**
 * Giải phóng RoadSenseHandle được tạo bởi `roadsense_engine_new_*`.
 */
void roadsense_engine_free(RoadSenseHandle *handle);

#ifdef __cplusplus
}
#endif

#endif /* ROADSENSE_FFI_H */
