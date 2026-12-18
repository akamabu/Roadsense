use std::panic::{catch_unwind, AssertUnwindSafe};

use jni::objects::{JClass, JString};
use jni::sys::{jboolean, jdouble, jint, jlong, jstring, JNI_FALSE, JNI_TRUE};
use jni::JNIEnv;
use roadsense_core::GpsFix;

use crate::{
    create_handle_from_files, create_handle_from_json, default_speed_limit_value,
    parse_vehicle_class, process_fix_envelope_json, RoadSenseHandle,
};

fn get_string_arg(env: &mut JNIEnv, s: &JString, name: &str) -> Result<String, String> {
    if s.is_null() {
        return Err(format!("Tham số String '{name}' bị NULL"));
    }
    env.get_string(s)
        .map_err(|e| format!("Lỗi đọc chuỗi JNI '{name}': {e}"))?
        .to_str()
        .map(|v| v.to_string())
        .map_err(|e| format!("Chuỗi '{name}' không phải UTF-8 hợp lệ: {e}"))
}

fn throw_illegal_arg(env: &mut JNIEnv, msg: &str) {
    if !env.exception_check().unwrap_or(false) {
        let _ = env.throw_new("java/lang/IllegalArgumentException", msg);
    }
}

fn throw_runtime(env: &mut JNIEnv, msg: &str) {
    if !env.exception_check().unwrap_or(false) {
        let _ = env.throw_new("java/lang/RuntimeException", msg);
    }
}

#[no_mangle]
pub extern "system" fn Java_dev_roadsense_android_core_RoadSenseNativeBridge_nativeVersion(
    mut env: JNIEnv,
    _class: JClass,
) -> jstring {
    match env.new_string("0.1.0") {
        Ok(s) => s.into_raw(),
        Err(e) => {
            throw_runtime(&mut env, &format!("Không thể tạo chuỗi phiên bản: {e}"));
            std::ptr::null_mut()
        }
    }
}

#[no_mangle]
pub extern "system" fn Java_dev_roadsense_android_core_RoadSenseNativeBridge_nativeCreateFromFiles(
    mut env: JNIEnv,
    _class: JClass,
    roads_path: JString,
    signs_path: JString,
    vehicle_class: JString,
    initial_urban: jboolean,
) -> jlong {
    let res = catch_unwind(AssertUnwindSafe(|| {
        let r_path = get_string_arg(&mut env, &roads_path, "roadsPath")?;
        let s_path = get_string_arg(&mut env, &signs_path, "signsPath")?;
        let v_cls = get_string_arg(&mut env, &vehicle_class, "vehicleClass")?;
        let urban = initial_urban == JNI_TRUE;
        create_handle_from_files(&r_path, &s_path, &v_cls, urban)
    }));

    match res {
        Ok(Ok(handle)) => Box::into_raw(Box::new(handle)) as jlong,
        Ok(Err(msg)) => {
            throw_illegal_arg(&mut env, &msg);
            0
        }
        Err(_) => {
            throw_runtime(&mut env, "Panic nội bộ trong nativeCreateFromFiles");
            0
        }
    }
}

#[no_mangle]
pub extern "system" fn Java_dev_roadsense_android_core_RoadSenseNativeBridge_nativeCreateFromJson(
    mut env: JNIEnv,
    _class: JClass,
    roads_json: JString,
    signs_json: JString,
    vehicle_class: JString,
    initial_urban: jboolean,
) -> jlong {
    let res = catch_unwind(AssertUnwindSafe(|| {
        let r_json = get_string_arg(&mut env, &roads_json, "roadsJson")?;
        let s_json = get_string_arg(&mut env, &signs_json, "signsJson")?;
        let v_cls = get_string_arg(&mut env, &vehicle_class, "vehicleClass")?;
        let urban = initial_urban == JNI_TRUE;
        create_handle_from_json(&r_json, &s_json, &v_cls, urban)
    }));

    match res {
        Ok(Ok(handle)) => Box::into_raw(Box::new(handle)) as jlong,
        Ok(Err(msg)) => {
            throw_illegal_arg(&mut env, &msg);
            0
        }
        Err(_) => {
            throw_runtime(&mut env, "Panic nội bộ trong nativeCreateFromJson");
            0
        }
    }
}

#[no_mangle]
pub extern "system" fn Java_dev_roadsense_android_core_RoadSenseNativeBridge_nativeSetVehicle(
    mut env: JNIEnv,
    _class: JClass,
    handle_ptr: jlong,
    vehicle_class: JString,
) -> jboolean {
    let res = catch_unwind(AssertUnwindSafe(|| {
        if handle_ptr == 0 {
            return Err("Handle native đã đóng hoặc bằng 0".to_string());
        }
        let v_cls = get_string_arg(&mut env, &vehicle_class, "vehicleClass")?;
        let vehicle = parse_vehicle_class(&v_cls)?;
        let handle = unsafe { &*(handle_ptr as *const RoadSenseHandle) };
        let mut guard = handle
            .engine
            .lock()
            .map_err(|_| "Mutex RoadSenseEngine bị poisoned".to_string())?;
        guard.set_vehicle(vehicle);
        Ok(JNI_TRUE)
    }));

    match res {
        Ok(Ok(flag)) => flag,
        Ok(Err(msg)) => {
            throw_illegal_arg(&mut env, &msg);
            JNI_FALSE
        }
        Err(_) => {
            throw_runtime(&mut env, "Panic nội bộ trong nativeSetVehicle");
            JNI_FALSE
        }
    }
}

#[no_mangle]
pub extern "system" fn Java_dev_roadsense_android_core_RoadSenseNativeBridge_nativeProcessFixJson(
    mut env: JNIEnv,
    _class: JClass,
    handle_ptr: jlong,
    timestamp_ms: jlong,
    lat: jdouble,
    lon: jdouble,
    speed_kmh: jdouble,
    heading_deg: jdouble,
    accuracy_m: jdouble,
) -> jstring {
    let res = catch_unwind(AssertUnwindSafe(|| -> Result<String, String> {
        if handle_ptr == 0 {
            return Err("Handle native đã đóng hoặc bằng 0".to_string());
        }
        let handle = unsafe { &*(handle_ptr as *const RoadSenseHandle) };
        process_fix_envelope_json(
            handle,
            GpsFix {
                timestamp_ms,
                lat,
                lon,
                speed_kmh,
                heading_deg,
                accuracy_m,
            },
        )
    }));

    match res {
        Ok(Ok(json)) => match env.new_string(json) {
            Ok(jstr) => jstr.into_raw(),
            Err(e) => {
                throw_runtime(&mut env, &format!("Lỗi cấp phát chuỗi JNI trả về: {e}"));
                std::ptr::null_mut()
            }
        },
        Ok(Err(msg)) => {
            throw_illegal_arg(&mut env, &msg);
            std::ptr::null_mut()
        }
        Err(_) => {
            throw_runtime(&mut env, "Panic nội bộ trong nativeProcessFixJson");
            std::ptr::null_mut()
        }
    }
}

#[no_mangle]
pub extern "system" fn Java_dev_roadsense_android_core_RoadSenseNativeBridge_nativeDefaultSpeedLimitKmh(
    mut env: JNIEnv,
    _class: JClass,
    vehicle_class: JString,
    road_type: JString,
    in_urban: jboolean,
) -> jint {
    let res = catch_unwind(AssertUnwindSafe(|| {
        let v_cls = get_string_arg(&mut env, &vehicle_class, "vehicleClass")?;
        let r_type = get_string_arg(&mut env, &road_type, "roadType")?;
        let urban = in_urban == JNI_TRUE;
        default_speed_limit_value(&v_cls, &r_type, urban)
    }));

    match res {
        Ok(Ok(val)) => val as jint,
        Ok(Err(msg)) => {
            throw_illegal_arg(&mut env, &msg);
            -1
        }
        Err(_) => {
            throw_runtime(&mut env, "Panic nội bộ trong nativeDefaultSpeedLimitKmh");
            -1
        }
    }
}

#[no_mangle]
pub extern "system" fn Java_dev_roadsense_android_core_RoadSenseNativeBridge_nativeSetLane(
    mut env: JNIEnv,
    _class: JClass,
    handle_ptr: jlong,
    lane: jint,
) -> jboolean {
    let res = catch_unwind(AssertUnwindSafe(|| {
        if handle_ptr == 0 {
            return Err("Handle native đã đóng hoặc bằng 0".to_string());
        }
        let parsed = if lane <= 0 {
            None
        } else if lane <= 8 {
            Some(lane as u8)
        } else {
            return Err("Làn xe phải nằm trong khoảng 1..=8".to_string());
        };
        let handle = unsafe { &*(handle_ptr as *const RoadSenseHandle) };
        let mut guard = handle
            .engine
            .lock()
            .map_err(|_| "Mutex RoadSenseEngine bị poisoned".to_string())?;
        guard.set_lane(parsed);
        Ok(JNI_TRUE)
    }));

    match res {
        Ok(Ok(flag)) => flag,
        Ok(Err(msg)) => {
            throw_illegal_arg(&mut env, &msg);
            JNI_FALSE
        }
        Err(_) => {
            throw_runtime(&mut env, "Panic nội bộ trong nativeSetLane");
            JNI_FALSE
        }
    }
}

#[no_mangle]
pub extern "system" fn Java_dev_roadsense_android_core_RoadSenseNativeBridge_nativeSetWetRoad(
    mut env: JNIEnv,
    _class: JClass,
    handle_ptr: jlong,
    wet_road: jboolean,
) -> jboolean {
    let res = catch_unwind(AssertUnwindSafe(|| {
        if handle_ptr == 0 {
            return Err("Handle native đã đóng hoặc bằng 0".to_string());
        }
        let handle = unsafe { &*(handle_ptr as *const RoadSenseHandle) };
        let mut guard = handle
            .engine
            .lock()
            .map_err(|_| "Mutex RoadSenseEngine bị poisoned".to_string())?;
        guard.set_wet_road(wet_road == JNI_TRUE);
        Ok(JNI_TRUE)
    }));

    match res {
        Ok(Ok(flag)) => flag,
        Ok(Err(msg)) => {
            throw_illegal_arg(&mut env, &msg);
            JNI_FALSE
        }
        Err(_) => {
            throw_runtime(&mut env, "Panic nội bộ trong nativeSetWetRoad");
            JNI_FALSE
        }
    }
}

#[no_mangle]
pub extern "system" fn Java_dev_roadsense_android_core_RoadSenseNativeBridge_nativeSafeDistanceM(
    _env: JNIEnv,
    _class: JClass,
    speed_kmh: jint,
    wet_road: jboolean,
) -> jint {
    if speed_kmh < 0 || speed_kmh > u16::MAX as i32 {
        return -1;
    }
    crate::roadsense_safe_distance_m(speed_kmh as u16, wet_road == JNI_TRUE) as jint
}

#[no_mangle]
pub extern "system" fn Java_dev_roadsense_android_core_RoadSenseNativeBridge_nativeTripScorecardJson(
    mut env: JNIEnv,
    _class: JClass,
    handle_ptr: jlong,
) -> jstring {
    let res = catch_unwind(AssertUnwindSafe(|| -> Result<String, String> {
        if handle_ptr == 0 {
            return Err("Handle native đã đóng hoặc bằng 0".to_string());
        }
        let handle = unsafe { &*(handle_ptr as *const RoadSenseHandle) };
        let guard = handle
            .engine
            .lock()
            .map_err(|_| "Mutex RoadSenseEngine bị poisoned".to_string())?;
        let scorecard = guard.trip_scorecard();
        serde_json::to_string(&scorecard).map_err(|e| format!("Lỗi serialize TripScorecard: {e}"))
    }));

    match res {
        Ok(Ok(json)) => match env.new_string(json) {
            Ok(jstr) => jstr.into_raw(),
            Err(e) => {
                throw_runtime(&mut env, &format!("Lỗi cấp phát chuỗi JNI TripScorecard: {e}"));
                std::ptr::null_mut()
            }
        },
        Ok(Err(msg)) => {
            throw_illegal_arg(&mut env, &msg);
            std::ptr::null_mut()
        }
        Err(_) => {
            throw_runtime(&mut env, "Panic nội bộ trong nativeTripScorecardJson");
            std::ptr::null_mut()
        }
    }
}

#[no_mangle]
pub extern "system" fn Java_dev_roadsense_android_core_RoadSenseNativeBridge_nativeExportAnonymizedGpx(
    mut env: JNIEnv,
    _class: JClass,
    handle_ptr: jlong,
    trim_ends_m: jdouble,
) -> jstring {
    let res = catch_unwind(AssertUnwindSafe(|| -> Result<String, String> {
        if handle_ptr == 0 {
            return Err("Handle native đã đóng hoặc bằng 0".to_string());
        }
        let handle = unsafe { &*(handle_ptr as *const RoadSenseHandle) };
        let guard = handle
            .engine
            .lock()
            .map_err(|_| "Mutex RoadSenseEngine bị poisoned".to_string())?;
        Ok(guard.export_anonymized_gpx(trim_ends_m))
    }));

    match res {
        Ok(Ok(gpx)) => match env.new_string(gpx) {
            Ok(jstr) => jstr.into_raw(),
            Err(e) => {
                throw_runtime(&mut env, &format!("Lỗi cấp phát chuỗi JNI GPX: {e}"));
                std::ptr::null_mut()
            }
        },
        Ok(Err(msg)) => {
            throw_illegal_arg(&mut env, &msg);
            std::ptr::null_mut()
        }
        Err(_) => {
            throw_runtime(&mut env, "Panic nội bộ trong nativeExportAnonymizedGpx");
            std::ptr::null_mut()
        }
    }
}

#[no_mangle]
pub extern "system" fn Java_dev_roadsense_android_core_RoadSenseNativeBridge_nativeDestroy(
    _env: JNIEnv,
    _class: JClass,
    handle_ptr: jlong,
) {
    if handle_ptr == 0 {
        return;
    }
    let _ = catch_unwind(AssertUnwindSafe(|| unsafe {
        drop(Box::from_raw(handle_ptr as *mut RoadSenseHandle));
    }));
}
