#include "../include/roadsense_ffi.h"

#include <assert.h>
#include <stdio.h>
#include <string.h>

int main(void) {
    const char *ver = roadsense_version();
    assert(ver != NULL);
    assert(strcmp(ver, "0.1.0") == 0);

    /* Kiểm tra bảng tốc độ mặc định TT 38/2024 qua C ABI */
    assert(roadsense_default_speed_limit_kmh("car_light", "dual_or_oneway_multilane", true) == 60);
    assert(roadsense_default_speed_limit_kmh("car_light", "dual_or_oneway_multilane", false) == 90);
    assert(roadsense_default_speed_limit_kmh("car_light", "motorway", false) == 120);
    assert(roadsense_default_speed_limit_kmh("heavy", "two_way_or_oneway_single", false) == 70);
    assert(roadsense_default_speed_limit_kmh("invalid", "motorway", false) == -1);

    /* Khởi tạo từ golden scenario testdata/01-expressway-ct01 */
    char err_buf[256] = {0};
    RoadSenseHandle *handle = roadsense_engine_new_from_files(
        "testdata/01-expressway-ct01/roads.geojson",
        "testdata/01-expressway-ct01/signs.geojson",
        "car_light",
        false,
        err_buf,
        sizeof(err_buf)
    );
    if (handle == NULL) {
        fprintf(stderr, "Failed to open expressway fixture: %s\n", err_buf);
        return 1;
    }

    int saw_limit_120 = 0;
    int saw_limit_100 = 0;
    int saw_overspeed_lvl3 = 0;

    for (int i = 0; i < 16; ++i) {
        double lat = 10.800000 + i * 0.000450;
        long long ts = 1797580800000LL + (long long)i * 2000LL;
        double spd = (i < 13) ? 95.0 : 108.0;

        char *json = roadsense_engine_process_fix_json(handle, (int64_t)ts, lat, 106.700000, spd, 0.0, 5.0);
        assert(json != NULL);
        assert(strstr(json, "\"watch_payload_minified\":") != NULL);
        if (i == 0 && strstr(json, "\"speed_limit_kmh\":120") != NULL) {
            saw_limit_120 = 1;
        }
        if (strstr(json, "\"speed_limit_kmh\":100") != NULL) {
            saw_limit_100 = 1;
        }
        if (i >= 13 && strstr(json, "\"lvl\":3") != NULL) {
            saw_overspeed_lvl3 = 1;
        }
        roadsense_string_free(json);
    }

    assert(saw_limit_120 == 1);
    assert(saw_limit_100 == 1);
    assert(saw_overspeed_lvl3 == 1);

    /* Đổi sang xe tải nặng, làn xe, đường trơn và kiểm tra Điều 11 */
    assert(roadsense_engine_set_vehicle(handle, "heavy") == 0);
    assert(roadsense_engine_set_vehicle(handle, "unknown") == -1);
    assert(roadsense_engine_set_lane(handle, 1) == 0);
    assert(roadsense_engine_set_lane(handle, 0) == 0);
    assert(roadsense_engine_set_lane(handle, 9) == -1);
    assert(roadsense_engine_set_wet_road(handle, true) == 0);
    assert(roadsense_safe_distance_m(50, false) == -1);
    assert(roadsense_safe_distance_m(100, false) == 70);
    assert(roadsense_safe_distance_m(100, true) == 95);

    char *score_json = roadsense_engine_trip_scorecard_json(handle);
    assert(score_json != NULL);
    assert(strstr(score_json, "\"safety_score\":") != NULL);
    roadsense_string_free(score_json);

    char *gpx_out = roadsense_engine_export_anonymized_gpx(handle, 300.0);
    assert(gpx_out != NULL);
    assert(strstr(gpx_out, "<gpx") != NULL);
    roadsense_string_free(gpx_out);

    roadsense_engine_free(handle);
    roadsense_engine_free(NULL);
    roadsense_string_free(NULL);

    printf("C ABI SMOKE TEST PASSED (roadsense-ffi v%s)\n", ver);
    return 0;
}
