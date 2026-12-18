use std::collections::HashSet;
use std::path::PathBuf;
use std::thread;
use std::time::{Duration, Instant};

use clap::Parser;
use roadsense_core::geo::{bearing_deg, haversine_m};
use roadsense_core::{
    AlertConfig, GpsFix, MapConfig, RoadNetwork, RoadSenseEngine, SpeedRules, VehicleClass,
};
use serde::{Deserialize, Serialize};

#[derive(Parser, Debug)]
#[command(name = "gpx-replay", about = "Phát lại vết GPX và chạy golden test cho RoadSense")]
struct Cli {
    #[arg(long, help = "Tệp .gpx đầu vào")]
    gpx: PathBuf,
    #[arg(long, help = "Tệp đường bộ roads.geojson hoặc roads.geojson.gz")]
    roads: PathBuf,
    #[arg(long, help = "Tệp biển báo signs.geojson hoặc signs.geojson.gz")]
    signs: PathBuf,
    #[arg(long, default_value = "car_light", help = "Nhóm phương tiện theo TT 38/2024")]
    vehicle: String,
    #[arg(long, default_value_t = false, help = "Bắt đầu hành trình trong khu đông dân cư")]
    in_urban: bool,
    #[arg(long, help = "Làn đường đang chạy (1..=8) để kiểm tra biển phụ theo làn")]
    lane: Option<u8>,
    #[arg(long, default_value_t = false, help = "Bật chế độ mặt đường trơn/mưa (+30% cự ly an toàn)")]
    wet_road: bool,
    #[arg(long, default_value_t = 0.0, help = "Hệ số tốc độ phát (0 = tức thì, 1 = thời gian thực, 10 = 10x)")]
    speed_factor: f64,
    #[arg(long, help = "Tệp expected.json để kiểm tra golden test")]
    golden: Option<PathBuf>,
    #[arg(long, help = "Xuất danh sách sự kiện JSON ra tệp")]
    json_out: Option<PathBuf>,
    #[arg(long, default_value_t = false, help = "Không in từng sự kiện ra stdout")]
    quiet: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
struct RecordedEvent {
    timestamp_ms: i64,
    event_type: String,
    sign_id: Option<String>,
    level: u8,
    distance_m: Option<u16>,
    limit_kmh: Option<u16>,
    message_vi: String,
}

#[derive(Debug, Clone, Deserialize)]
struct ExpectedEvent {
    event_type: String,
    #[serde(default)]
    sign_id: Option<String>,
    #[serde(default)]
    level: Option<u8>,
    #[serde(default)]
    limit_kmh: Option<u16>,
}

#[derive(Debug, Clone, Deserialize)]
struct ExpectedFinalState {
    #[serde(default)]
    speed_limit_kmh: Option<u16>,
    #[serde(default)]
    in_urban: Option<bool>,
    #[serde(default)]
    no_overtaking: Option<bool>,
}

#[derive(Debug, Clone, Deserialize)]
struct GoldenSpec {
    #[serde(default)]
    vehicle: Option<String>,
    #[serde(default)]
    in_urban: Option<bool>,
    #[serde(default)]
    lane: Option<u8>,
    #[serde(default)]
    wet_road: Option<bool>,
    #[serde(default)]
    expect_avg_zone_seen: Option<bool>,
    events: Vec<ExpectedEvent>,
    #[serde(default)]
    forbidden_sign_ids: Vec<String>,
    #[serde(default)]
    min_degraded_steps: Option<usize>,
    #[serde(default)]
    final_state: Option<ExpectedFinalState>,
}

#[derive(Debug, Clone, Serialize)]
struct ReplaySummary {
    fix_count: usize,
    event_count: usize,
    degraded_steps: usize,
    saw_avg_zone: bool,
    max_watch_payload_bytes: usize,
    avg_latency_us: f64,
    p95_latency_us: f64,
    events: Vec<RecordedEvent>,
}

fn extract_attr(tag_open: &str, name: &str) -> Option<f64> {
    for quote in ['"', '\''] {
        let needle = format!("{name}={quote}");
        if let Some(start) = tag_open.find(&needle) {
            let rest = &tag_open[start + needle.len()..];
            if let Some(end) = rest.find(quote) {
                return rest[..end].trim().parse::<f64>().ok();
            }
        }
    }
    None
}

fn extract_tag_text(block: &str, tag: &str) -> Option<String> {
    let open = format!("<{tag}>");
    let close = format!("</{tag}>");
    let s = block.find(&open)? + open.len();
    let e = block[s..].find(&close)? + s;
    Some(block[s..e].trim().to_string())
}

/// Chuyển đổi chuỗi ISO-8601 UTC (ví dụ `2026-12-18T08:00:00Z`) thành milliseconds.
fn parse_iso8601_ms(ts: &str) -> Option<i64> {
    let s = ts.trim().trim_end_matches('Z');
    let (date_part, time_part) = s.split_once('T')?;
    let mut d_it = date_part.split('-');
    let y: i64 = d_it.next()?.parse().ok()?;
    let m: i64 = d_it.next()?.parse().ok()?;
    let d: i64 = d_it.next()?.parse().ok()?;

    let mut t_it = time_part.split(':');
    let hh: i64 = t_it.next()?.parse().ok()?;
    let mm: i64 = t_it.next()?.parse().ok()?;
    let sec_str = t_it.next()?;
    let (ss, ms) = match sec_str.split_once('.') {
        Some((sec, frac)) => {
            let s_val: i64 = sec.parse().ok()?;
            let mut f = frac.chars().take(3).collect::<String>();
            while f.len() < 3 {
                f.push('0');
            }
            let ms_val: i64 = f.parse().ok()?;
            (s_val, ms_val)
        }
        None => (sec_str.parse::<i64>().ok()?, 0),
    };

    // Thuật toán Howard Hinnant đổi ngày dương lịch sang ngày kể từ 1970-01-01
    let y_adj = if m <= 2 { y - 1 } else { y };
    let era = if y_adj >= 0 { y_adj } else { y_adj - 399 } / 400;
    let yoe = y_adj - era * 400;
    let doy = (153 * (m + if m > 2 { -3 } else { 9 }) + 2) / 5 + d - 1;
    let doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    let days = era * 146_097 + doe - 719_468;

    Some((days * 86_400 + hh * 3_600 + mm * 60 + ss) * 1000 + ms)
}

fn parse_gpx(path: &PathBuf) -> Result<Vec<GpsFix>, String> {
    let raw = std::fs::read_to_string(path).map_err(|e| format!("Lỗi đọc GPX {}: {e}", path.display()))?;
    let mut raw_points: Vec<(f64, f64, i64, Option<f64>, Option<f64>, f64)> = Vec::new();
    let mut cursor = 0usize;
    let mut synthetic_ts = 1_766_000_000_000_i64;

    while let Some(rel_start) = raw[cursor..].find("<trkpt") {
        let start = cursor + rel_start;
        let Some(tag_end_rel) = raw[start..].find('>') else {
            break;
        };
        let tag_open = &raw[start..start + tag_end_rel + 1];
        let lat = extract_attr(tag_open, "lat").ok_or("trkpt thiếu lat")?;
        let lon = extract_attr(tag_open, "lon").ok_or("trkpt thiếu lon")?;

        let (block, next_pos) = if tag_open.ends_with("/>") {
            ("", start + tag_end_rel + 1)
        } else if let Some(close_rel) = raw[start..].find("</trkpt>") {
            (
                &raw[start + tag_end_rel + 1..start + close_rel],
                start + close_rel + "</trkpt>".len(),
            )
        } else {
            break;
        };
        cursor = next_pos;

        let ts_ms = extract_tag_text(block, "time")
            .and_then(|s| parse_iso8601_ms(&s))
            .unwrap_or_else(|| {
                synthetic_ts += 1000;
                synthetic_ts
            });

        // Thẻ <speed> chuẩn GPX tính bằng m/s; <speed_kmh> nếu dùng km/h
        let speed_kmh = extract_tag_text(block, "speed_kmh")
            .and_then(|s| s.parse::<f64>().ok())
            .or_else(|| {
                extract_tag_text(block, "speed")
                    .and_then(|s| s.parse::<f64>().ok())
                    .map(|mps| mps * 3.6)
            });

        let course = extract_tag_text(block, "course")
            .and_then(|s| s.parse::<f64>().ok());

        let accuracy_m = extract_tag_text(block, "accuracy")
            .and_then(|s| s.parse::<f64>().ok())
            .or_else(|| {
                extract_tag_text(block, "hdop")
                    .and_then(|s| s.parse::<f64>().ok())
                    .map(|hdop| hdop * 5.0)
            })
            .unwrap_or(5.0);

        raw_points.push((lat, lon, ts_ms, speed_kmh, course, accuracy_m));
    }

    if raw_points.is_empty() {
        return Err(format!("Không tìm thấy điểm <trkpt> nào trong {}", path.display()));
    }

    let mut fixes = Vec::with_capacity(raw_points.len());
    for i in 0..raw_points.len() {
        let (lat, lon, ts_ms, spd_opt, crs_opt, acc) = raw_points[i];
        let speed_kmh = spd_opt.unwrap_or_else(|| {
            if i == 0 {
                if raw_points.len() > 1 {
                    let dt = ((raw_points[1].2 - ts_ms).max(1) as f64) / 1000.0;
                    (haversine_m(lat, lon, raw_points[1].0, raw_points[1].1) / dt) * 3.6
                } else {
                    0.0
                }
            } else {
                let dt = ((ts_ms - raw_points[i - 1].2).max(1) as f64) / 1000.0;
                (haversine_m(raw_points[i - 1].0, raw_points[i - 1].1, lat, lon) / dt) * 3.6
            }
        });

        let heading_deg = crs_opt.unwrap_or_else(|| {
            if i + 1 < raw_points.len() {
                bearing_deg(lat, lon, raw_points[i + 1].0, raw_points[i + 1].1)
            } else if i > 0 {
                bearing_deg(raw_points[i - 1].0, raw_points[i - 1].1, lat, lon)
            } else {
                0.0
            }
        });

        fixes.push(GpsFix {
            timestamp_ms: ts_ms,
            lat,
            lon,
            speed_kmh,
            heading_deg,
            accuracy_m: acc,
        });
    }
    Ok(fixes)
}

fn verify_golden(
    spec: &GoldenSpec,
    summary: &ReplaySummary,
    final_state: &roadsense_core::RoadState,
) -> Result<(), Vec<String>> {
    let mut errs = Vec::new();

    if summary.max_watch_payload_bytes >= 256 {
        errs.push(format!(
            "Watch payload lớn nhất = {} B vượt ngưỡng mục tiêu 256 B",
            summary.max_watch_payload_bytes
        ));
    }

    let forbidden: HashSet<&str> = spec.forbidden_sign_ids.iter().map(|s| s.as_str()).collect();
    for ev in &summary.events {
        if let Some(sid) = &ev.sign_id {
            if forbidden.contains(sid.as_str()) {
                errs.push(format!("Phát nhầm cảnh báo cho biển cấm báo nhầm: {sid} ({})", ev.message_vi));
            }
        }
    }

    if let Some(min_deg) = spec.min_degraded_steps {
        if summary.degraded_steps < min_deg {
            errs.push(format!(
                "Số bước gps_degraded = {} nhỏ hơn kỳ vọng >= {}",
                summary.degraded_steps, min_deg
            ));
        }
    }

    if spec.expect_avg_zone_seen == Some(true) && !summary.saw_avg_zone {
        errs.push("Kỳ vọng có trạng thái average_speed_zone trong quá trình replay nhưng không thấy".into());
    }

    // Kiểm tra từng sự kiện kỳ vọng xuất hiện theo đúng thứ tự
    let mut search_from = 0usize;
    for exp in &spec.events {
        let mut matched = false;
        for idx in search_from..summary.events.len() {
            let act = &summary.events[idx];
            if act.event_type != exp.event_type {
                continue;
            }
            if let Some(ref sid) = exp.sign_id {
                if act.sign_id.as_deref() != Some(sid.as_str()) {
                    continue;
                }
            }
            if let Some(lvl) = exp.level {
                if act.level != lvl {
                    continue;
                }
            }
            if let Some(lim) = exp.limit_kmh {
                if act.limit_kmh != Some(lim) {
                    continue;
                }
            }
            matched = true;
            search_from = idx + 1;
            break;
        }
        if !matched {
            errs.push(format!(
                "Thiếu sự kiện kỳ vọng theo thứ tự: {:?} trong danh sách thực tế: {:?}",
                exp, summary.events
            ));
        }
    }

    if let Some(fs) = &spec.final_state {
        if let Some(exp_spd) = fs.speed_limit_kmh {
            if final_state.speed_limit_kmh != Some(exp_spd) {
                errs.push(format!(
                    "Trạng thái cuối speed_limit_kmh = {:?}, kỳ vọng {}",
                    final_state.speed_limit_kmh, exp_spd
                ));
            }
        }
        if let Some(exp_urb) = fs.in_urban {
            if final_state.in_urban != exp_urb {
                errs.push(format!(
                    "Trạng thái cuối in_urban = {}, kỳ vọng {}",
                    final_state.in_urban, exp_urb
                ));
            }
        }
        if let Some(exp_ovt) = fs.no_overtaking {
            if final_state.no_overtaking != exp_ovt {
                errs.push(format!(
                    "Trạng thái cuối no_overtaking = {}, kỳ vọng {}",
                    final_state.no_overtaking, exp_ovt
                ));
            }
        }
    }

    if errs.is_empty() {
        Ok(())
    } else {
        Err(errs)
    }
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let cli = Cli::parse();
    let golden_spec: Option<GoldenSpec> = match &cli.golden {
        Some(p) => Some(serde_json::from_str(&std::fs::read_to_string(p)?)?),
        None => None,
    };

    let vehicle_str = golden_spec
        .as_ref()
        .and_then(|g| g.vehicle.as_deref())
        .unwrap_or(&cli.vehicle);
    let vehicle = VehicleClass::from_str_name(vehicle_str)
        .ok_or_else(|| format!("Loại xe không hợp lệ: {vehicle_str}"))?;
    let initial_urban = golden_spec
        .as_ref()
        .and_then(|g| g.in_urban)
        .unwrap_or(cli.in_urban);
    let lane = golden_spec.as_ref().and_then(|g| g.lane).or(cli.lane);
    let wet_road = golden_spec
        .as_ref()
        .and_then(|g| g.wet_road)
        .unwrap_or(cli.wet_road);

    let rules = SpeedRules::embedded()?;
    let network = RoadNetwork::from_geojson_files(&cli.roads, &cli.signs)?;
    let fixes = parse_gpx(&cli.gpx)?;

    let mut engine = RoadSenseEngine::new(
        &network,
        &rules,
        vehicle,
        MapConfig::default(),
        AlertConfig::default(),
        initial_urban,
    );
    engine.set_lane(lane);
    engine.set_wet_road(wet_road);

    let mut recorded_events = Vec::new();
    let mut latencies_us = Vec::with_capacity(fixes.len());
    let mut degraded_steps = 0usize;
    let mut saw_avg_zone = false;
    let mut max_payload_bytes = 0usize;
    let mut prev_ts: Option<i64> = None;
    let mut last_state = None;

    for fix in &fixes {
        if cli.speed_factor > 0.0 {
            if let Some(p_ts) = prev_ts {
                let dt_ms = (fix.timestamp_ms - p_ts).max(0) as f64;
                let sleep_ms = dt_ms / cli.speed_factor;
                if sleep_ms >= 1.0 {
                    thread::sleep(Duration::from_millis(sleep_ms as u64));
                }
            }
        }
        prev_ts = Some(fix.timestamp_ms);

        let t0 = Instant::now();
        let step = engine.process_fix(*fix);
        let dt_us = t0.elapsed().as_secs_f64() * 1_000_000.0;
        latencies_us.push(dt_us);

        if step.state.gps_degraded {
            degraded_steps += 1;
        }
        if step.state.average_speed_zone.is_some() {
            saw_avg_zone = true;
        }
        let payload_len = step.alert.watch_payload.to_minified_json()?.len();
        max_payload_bytes = max_payload_bytes.max(payload_len);

        for ev in step.alert.events {
            if !cli.quiet {
                println!(
                    "[t={} lvl={}] {} ({:?}): {}",
                    ev.timestamp_ms, ev.level as u8, ev.event_type, ev.sign_id, ev.message_vi
                );
            }
            recorded_events.push(RecordedEvent {
                timestamp_ms: ev.timestamp_ms,
                event_type: ev.event_type,
                sign_id: ev.sign_id,
                level: ev.level as u8,
                distance_m: ev.distance_m,
                limit_kmh: ev.limit_kmh,
                message_vi: ev.message_vi,
            });
        }
        last_state = Some(step.state);
    }

    latencies_us.sort_by(|a, b| a.partial_cmp(b).unwrap_or(std::cmp::Ordering::Equal));
    let avg_latency_us = latencies_us.iter().sum::<f64>() / (latencies_us.len().max(1) as f64);
    let p95_idx = ((latencies_us.len() as f64) * 0.95) as usize;
    let p95_latency_us = *latencies_us
        .get(p95_idx.min(latencies_us.len().saturating_sub(1)))
        .unwrap_or(&0.0);

    let summary = ReplaySummary {
        fix_count: fixes.len(),
        event_count: recorded_events.len(),
        degraded_steps,
        saw_avg_zone,
        max_watch_payload_bytes: max_payload_bytes,
        avg_latency_us,
        p95_latency_us,
        events: recorded_events,
    };

    if let Some(json_out) = &cli.json_out {
        std::fs::write(json_out, serde_json::to_string_pretty(&summary)?)?;
    }

    println!(
        "Replay xong {} điểm GPS: {} sự kiện, degraded={}, max_payload={} B, latency avg={:.1} us / p95={:.1} us",
        summary.fix_count,
        summary.event_count,
        summary.degraded_steps,
        summary.max_watch_payload_bytes,
        summary.avg_latency_us,
        summary.p95_latency_us
    );

    if let Some(spec) = &golden_spec {
        let final_state = last_state.ok_or("Không có trạng thái cuối")?;
        if let Err(errs) = verify_golden(spec, &summary, &final_state) {
            eprintln!("GOLDEN TEST FAILED ({}):", cli.gpx.display());
            for e in errs {
                eprintln!("  - {e}");
            }
            std::process::exit(1);
        }
        println!("GOLDEN TEST PASSED: {}", cli.gpx.display());
    }

    Ok(())
}
