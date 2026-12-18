use std::ffi::{CStr, CString};
use std::os::raw::c_char;
use std::panic::{catch_unwind, AssertUnwindSafe};
use std::path::Path;
use std::ptr;
use std::sync::Mutex;

use roadsense_core::{
    AlertOutput, GpsFix, OwnedRoadSenseEngine, RoadState, RoadType, SpeedRules, UpcomingSign,
    VehicleClass,
};
use serde::Serialize;

mod jni_bridge;

const ROADSENSE_VERSION_BYTES: &[u8] = b"0.1.0\0";

pub struct RoadSenseHandle {
    pub(crate) engine: Mutex<OwnedRoadSenseEngine>,
}

#[derive(Serialize)]
struct FfiStepEnvelope<'a> {
    state: &'a RoadState,
    upcoming: &'a [UpcomingSign],
    alert: &'a AlertOutput,
    watch_payload_minified: String,
    watch_payload_bytes: usize,
}

pub(crate) fn parse_vehicle_class(raw: &str) -> Result<VehicleClass, String> {
    VehicleClass::from_str_name(raw)
        .ok_or_else(|| format!("Nhóm phương tiện không hợp lệ: '{raw}'"))
}

pub(crate) fn parse_road_type(raw: &str) -> Result<RoadType, String> {
    match raw.trim().to_ascii_lowercase().as_str() {
        "dual_or_oneway_multilane" | "dual" | "multilane" => Ok(RoadType::DualOrOnewayMultilane),
        "two_way_or_oneway_single" | "single" | "two_way" => Ok(RoadType::TwoWayOrOnewaySingle),
        "motorway" | "expressway" => Ok(RoadType::Motorway),
        _ => Err(format!("Loại đường không hợp lệ: '{raw}'")),
    }
}

pub(crate) fn create_handle_from_files(
    roads_path: &str,
    signs_path: &str,
    vehicle_class: &str,
    initial_urban: bool,
) -> Result<RoadSenseHandle, String> {
    let vehicle = parse_vehicle_class(vehicle_class)?;
    let engine = OwnedRoadSenseEngine::from_geojson_files(
        Path::new(roads_path),
        Path::new(signs_path),
        vehicle,
        initial_urban,
    )?;
    Ok(RoadSenseHandle {
        engine: Mutex::new(engine),
    })
}

pub(crate) fn create_handle_from_json(
    roads_json: &str,
    signs_json: &str,
    vehicle_class: &str,
    initial_urban: bool,
) -> Result<RoadSenseHandle, String> {
    let vehicle = parse_vehicle_class(vehicle_class)?;
    let engine = OwnedRoadSenseEngine::from_geojson_strs(
        roads_json,
        signs_json,
        vehicle,
        initial_urban,
    )?;
    Ok(RoadSenseHandle {
        engine: Mutex::new(engine),
    })
}

pub(crate) fn process_fix_envelope_json(
    handle: &RoadSenseHandle,
    fix: GpsFix,
) -> Result<String, String> {
    let mut engine = handle
        .engine
        .lock()
        .map_err(|_| "Mutex của RoadSenseEngine bị poisoned".to_string())?;
    let step = engine.process_fix(fix);
    let watch_minified = step
        .alert
        .watch_payload
        .to_minified_json()
        .map_err(|e| format!("Lỗi tuần tự hóa watch_payload: {e}"))?;
    let watch_bytes = watch_minified.len();
    let envelope = FfiStepEnvelope {
        state: &step.state,
        upcoming: &step.upcoming,
        alert: &step.alert,
        watch_payload_minified: watch_minified,
        watch_payload_bytes: watch_bytes,
    };
    serde_json::to_string(&envelope).map_err(|e| format!("Lỗi tuần tự hóa StepResult JSON: {e}"))
}

pub(crate) fn default_speed_limit_value(
    vehicle_class: &str,
    road_type_str: &str,
    in_urban: bool,
) -> Result<i32, String> {
    let vehicle = parse_vehicle_class(vehicle_class)?;
    let road_type = parse_road_type(road_type_str)?;
    let rules = SpeedRules::embedded().map_err(|e| e.to_string())?;
    rules
        .default_speed(vehicle, in_urban, road_type)
        .map(|lim| lim.max_kmh as i32)
        .ok_or_else(|| "Không tìm thấy quy tắc tốc độ phù hợp".to_string())
}

unsafe fn cstr_to_str<'a>(ptr_arg: *const c_char, name: &str) -> Result<&'a str, String> {
    if ptr_arg.is_null() {
        return Err(format!("Tham số con trỏ '{name}' bị NULL"));
    }
    CStr::from_ptr(ptr_arg)
        .to_str()
        .map_err(|e| format!("Tham số '{name}' không phải UTF-8 hợp lệ: {e}"))
}

unsafe fn write_err(err_buf: *mut c_char, err_buf_len: usize, msg: &str) {
    if err_buf.is_null() || err_buf_len == 0 {
        return;
    }
    let clean = msg.replace('\0', " ");
    let max_copy = err_buf_len - 1;
    let mut end = clean.len().min(max_copy);
    while end > 0 && !clean.is_char_boundary(end) {
        end -= 1;
    }
    ptr::copy_nonoverlapping(clean.as_ptr(), err_buf as *mut u8, end);
    *err_buf.add(end) = 0;
}

unsafe fn clear_err(err_buf: *mut c_char, err_buf_len: usize) {
    if !err_buf.is_null() && err_buf_len > 0 {
        *err_buf = 0;
    }
}

#[no_mangle]
pub extern "C" fn roadsense_version() -> *const c_char {
    ROADSENSE_VERSION_BYTES.as_ptr() as *const c_char
}

#[no_mangle]
pub unsafe extern "C" fn roadsense_engine_new_from_files(
    roads_path: *const c_char,
    signs_path: *const c_char,
    vehicle_class: *const c_char,
    initial_urban: bool,
    err_buf: *mut c_char,
    err_buf_len: usize,
) -> *mut RoadSenseHandle {
    let res = catch_unwind(AssertUnwindSafe(|| {
        clear_err(err_buf, err_buf_len);
        let roads = cstr_to_str(roads_path, "roads_path")?;
        let signs = cstr_to_str(signs_path, "signs_path")?;
        let vehicle = cstr_to_str(vehicle_class, "vehicle_class")?;
        create_handle_from_files(roads, signs, vehicle, initial_urban)
    }));

    match res {
        Ok(Ok(handle)) => Box::into_raw(Box::new(handle)),
        Ok(Err(msg)) => {
            write_err(err_buf, err_buf_len, &msg);
            ptr::null_mut()
        }
        Err(_) => {
            write_err(err_buf, err_buf_len, "Panic nội bộ khi khởi tạo từ tệp");
            ptr::null_mut()
        }
    }
}

#[no_mangle]
pub unsafe extern "C" fn roadsense_engine_new_from_json(
    roads_json: *const c_char,
    signs_json: *const c_char,
    vehicle_class: *const c_char,
    initial_urban: bool,
    err_buf: *mut c_char,
    err_buf_len: usize,
) -> *mut RoadSenseHandle {
    let res = catch_unwind(AssertUnwindSafe(|| {
        clear_err(err_buf, err_buf_len);
        let roads = cstr_to_str(roads_json, "roads_json")?;
        let signs = cstr_to_str(signs_json, "signs_json")?;
        let vehicle = cstr_to_str(vehicle_class, "vehicle_class")?;
        create_handle_from_json(roads, signs, vehicle, initial_urban)
    }));

    match res {
        Ok(Ok(handle)) => Box::into_raw(Box::new(handle)),
        Ok(Err(msg)) => {
            write_err(err_buf, err_buf_len, &msg);
            ptr::null_mut()
        }
        Err(_) => {
            write_err(err_buf, err_buf_len, "Panic nội bộ khi khởi tạo từ JSON");
            ptr::null_mut()
        }
    }
}

#[no_mangle]
pub unsafe extern "C" fn roadsense_engine_set_vehicle(
    handle: *mut RoadSenseHandle,
    vehicle_class: *const c_char,
) -> i32 {
    let res = catch_unwind(AssertUnwindSafe(|| {
        if handle.is_null() {
            return Err("Handle NULL".to_string());
        }
        let v_str = cstr_to_str(vehicle_class, "vehicle_class")?;
        let vehicle = parse_vehicle_class(v_str)?;
        let handle_ref = &*handle;
        let mut guard = handle_ref
            .engine
            .lock()
            .map_err(|_| "Mutex poisoned".to_string())?;
        guard.set_vehicle(vehicle);
        Ok(())
    }));
    match res {
        Ok(Ok(())) => 0,
        _ => -1,
    }
}

#[no_mangle]
pub unsafe extern "C" fn roadsense_engine_set_lane(
    handle: *mut RoadSenseHandle,
    lane: i32,
) -> i32 {
    let res = catch_unwind(AssertUnwindSafe(|| {
        if handle.is_null() {
            return Err("Handle NULL".to_string());
        }
        let parsed = if lane <= 0 {
            None
        } else if lane <= 8 {
            Some(lane as u8)
        } else {
            return Err("Làn vượt giới hạn 1..=8".to_string());
        };
        let handle_ref = &*handle;
        let mut guard = handle_ref
            .engine
            .lock()
            .map_err(|_| "Mutex poisoned".to_string())?;
        guard.set_lane(parsed);
        Ok(())
    }));
    match res {
        Ok(Ok(())) => 0,
        _ => -1,
    }
}

#[no_mangle]
pub unsafe extern "C" fn roadsense_engine_set_wet_road(
    handle: *mut RoadSenseHandle,
    wet_road: bool,
) -> i32 {
    let res = catch_unwind(AssertUnwindSafe(|| {
        if handle.is_null() {
            return Err("Handle NULL".to_string());
        }
        let handle_ref = &*handle;
        let mut guard = handle_ref
            .engine
            .lock()
            .map_err(|_| "Mutex poisoned".to_string())?;
        guard.set_wet_road(wet_road);
        Ok(())
    }));
    match res {
        Ok(Ok(())) => 0,
        _ => -1,
    }
}

#[no_mangle]
pub unsafe extern "C" fn roadsense_engine_process_fix_json(
    handle: *mut RoadSenseHandle,
    timestamp_ms: i64,
    lat: f64,
    lon: f64,
    speed_kmh: f64,
    heading_deg: f64,
    accuracy_m: f64,
) -> *mut c_char {
    let res = catch_unwind(AssertUnwindSafe(|| {
        if handle.is_null() {
            return None;
        }
        let handle_ref = &*handle;
        let json = process_fix_envelope_json(
            handle_ref,
            GpsFix {
                timestamp_ms,
                lat,
                lon,
                speed_kmh,
                heading_deg,
                accuracy_m,
            },
        )
        .ok()?;
        CString::new(json).ok().map(|cs| cs.into_raw())
    }));
    match res {
        Ok(Some(ptr_out)) => ptr_out,
        _ => ptr::null_mut(),
    }
}

#[no_mangle]
pub unsafe extern "C" fn roadsense_default_speed_limit_kmh(
    vehicle_class: *const c_char,
    road_type: *const c_char,
    in_urban: bool,
) -> i32 {
    let res = catch_unwind(AssertUnwindSafe(|| {
        let v_str = cstr_to_str(vehicle_class, "vehicle_class").ok()?;
        let r_str = cstr_to_str(road_type, "road_type").ok()?;
        default_speed_limit_value(v_str, r_str, in_urban).ok()
    }));
    match res {
        Ok(Some(v)) => v,
        _ => -1,
    }
}

#[no_mangle]
pub extern "C" fn roadsense_safe_distance_m(speed_kmh: u16, wet_road: bool) -> i32 {
    let res = catch_unwind(AssertUnwindSafe(|| {
        let rules = SpeedRules::embedded().ok()?;
        rules.safe_distance_with_weather_m(speed_kmh, wet_road).map(|d| d as i32)
    }));
    match res {
        Ok(Some(v)) => v,
        _ => -1,
    }
}

#[no_mangle]
pub unsafe extern "C" fn roadsense_string_free(ptr_arg: *mut c_char) {
    if ptr_arg.is_null() {
        return;
    }
    let _ = catch_unwind(AssertUnwindSafe(|| {
        drop(CString::from_raw(ptr_arg));
    }));
}

#[no_mangle]
pub unsafe extern "C" fn roadsense_engine_trip_scorecard_json(
    handle: *mut RoadSenseHandle,
) -> *mut c_char {
    let res = catch_unwind(AssertUnwindSafe(|| {
        if handle.is_null() {
            return None;
        }
        let handle_ref = &*handle;
        let guard = handle_ref.engine.lock().ok()?;
        let scorecard = guard.trip_scorecard();
        let json = serde_json::to_string(&scorecard).ok()?;
        CString::new(json).ok().map(|cs| cs.into_raw())
    }));
    match res {
        Ok(Some(ptr_out)) => ptr_out,
        _ => ptr::null_mut(),
    }
}

#[no_mangle]
pub unsafe extern "C" fn roadsense_engine_export_anonymized_gpx(
    handle: *mut RoadSenseHandle,
    trim_ends_m: f64,
) -> *mut c_char {
    let res = catch_unwind(AssertUnwindSafe(|| {
        if handle.is_null() {
            return None;
        }
        let handle_ref = &*handle;
        let guard = handle_ref.engine.lock().ok()?;
        let gpx = guard.export_anonymized_gpx(trim_ends_m);
        CString::new(gpx).ok().map(|cs| cs.into_raw())
    }));
    match res {
        Ok(Some(ptr_out)) => ptr_out,
        _ => ptr::null_mut(),
    }
}

#[no_mangle]
pub unsafe extern "C" fn roadsense_engine_free(handle: *mut RoadSenseHandle) {
    if handle.is_null() {
        return;
    }
    let _ = catch_unwind(AssertUnwindSafe(|| {
        drop(Box::from_raw(handle));
    }));
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::ffi::CString;

    #[test]
    fn test_c_abi_version_and_default_speed_limit() {
        unsafe {
            let ver = CStr::from_ptr(roadsense_version()).to_str().unwrap();
            assert_eq!(ver, "0.1.0");

            let car = CString::new("car_light").unwrap();
            let dual = CString::new("dual_or_oneway_multilane").unwrap();
            let mway = CString::new("motorway").unwrap();
            let bad = CString::new("spaceship").unwrap();

            assert_eq!(
                roadsense_default_speed_limit_kmh(car.as_ptr(), dual.as_ptr(), true),
                60
            );
            assert_eq!(
                roadsense_default_speed_limit_kmh(car.as_ptr(), dual.as_ptr(), false),
                90
            );
            assert_eq!(
                roadsense_default_speed_limit_kmh(car.as_ptr(), mway.as_ptr(), false),
                120
            );
            assert_eq!(
                roadsense_default_speed_limit_kmh(bad.as_ptr(), dual.as_ptr(), false),
                -1
            );
            assert_eq!(
                roadsense_default_speed_limit_kmh(ptr::null(), dual.as_ptr(), false),
                -1
            );
        }
    }

    #[test]
    fn test_c_abi_engine_from_json_and_process_fix() {
        let roads = r#"{
            "type": "FeatureCollection",
            "features": [{
                "type": "Feature",
                "geometry": {"type": "LineString", "coordinates": [[106.7000, 10.8000], [106.7000, 10.8200]]},
                "properties": {"osm_way": 77, "highway": "primary", "oneway": false, "is_dual_carriageway": true}
            }]
        }"#;
        let signs = r#"{"type": "FeatureCollection", "features": []}"#;

        let roads_c = CString::new(roads).unwrap();
        let signs_c = CString::new(signs).unwrap();
        let car_c = CString::new("car_light").unwrap();
        let heavy_c = CString::new("heavy").unwrap();
        let mut err_buf = [0 as c_char; 256];

        unsafe {
            let bad_handle = roadsense_engine_new_from_json(
                ptr::null(),
                signs_c.as_ptr(),
                car_c.as_ptr(),
                false,
                err_buf.as_mut_ptr(),
                err_buf.len(),
            );
            assert!(bad_handle.is_null());
            let err_msg = CStr::from_ptr(err_buf.as_ptr()).to_str().unwrap();
            assert!(!err_msg.is_empty());

            let handle = roadsense_engine_new_from_json(
                roads_c.as_ptr(),
                signs_c.as_ptr(),
                car_c.as_ptr(),
                false,
                err_buf.as_mut_ptr(),
                err_buf.len(),
            );
            assert!(!handle.is_null());

            let json_ptr = roadsense_engine_process_fix_json(
                handle,
                1000,
                10.8050,
                106.7000,
                85.0,
                0.0,
                5.0,
            );
            assert!(!json_ptr.is_null());
            let json_str = CStr::from_ptr(json_ptr).to_str().unwrap().to_string();
            let val: serde_json::Value = serde_json::from_str(&json_str).unwrap();
            assert_eq!(val["state"]["speed_limit_kmh"], 90);
            assert!(val["watch_payload_bytes"].as_u64().unwrap() < 256);
            roadsense_string_free(json_ptr);

            assert_eq!(roadsense_engine_set_vehicle(handle, heavy_c.as_ptr()), 0);
            let json_ptr2 = roadsense_engine_process_fix_json(
                handle,
                2000,
                10.8055,
                106.7000,
                85.0,
                0.0,
                5.0,
            );
            let json_str2 = CStr::from_ptr(json_ptr2).to_str().unwrap().to_string();
            let val2: serde_json::Value = serde_json::from_str(&json_str2).unwrap();
            assert_eq!(val2["state"]["speed_limit_kmh"], 80);
            assert_eq!(val2["alert"]["level"], "Overspeed");
            roadsense_string_free(json_ptr2);

            let score_ptr = roadsense_engine_trip_scorecard_json(handle);
            assert!(!score_ptr.is_null());
            let score_str = CStr::from_ptr(score_ptr).to_str().unwrap().to_string();
            let score_val: serde_json::Value = serde_json::from_str(&score_str).unwrap();
            assert!(score_val["safety_score"].as_u64().is_some());
            assert_eq!(score_val["fix_count"], 2);
            roadsense_string_free(score_ptr);

            let gpx_ptr = roadsense_engine_export_anonymized_gpx(handle, 300.0);
            assert!(!gpx_ptr.is_null());
            let gpx_str = CStr::from_ptr(gpx_ptr).to_str().unwrap().to_string();
            assert!(gpx_str.contains("<gpx"));
            roadsense_string_free(gpx_ptr);

            roadsense_engine_free(handle);
        }
    }
}
