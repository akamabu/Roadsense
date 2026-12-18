use std::collections::HashMap;

use serde::Serialize;

use crate::model::{
    AlertEvent, AlertLevel, RoadState, SignKind, UpcomingSign, WatchNextAlert, WatchPayload,
};

#[derive(Debug, Clone)]
pub struct AlertConfig {
    /// Thời gian phản ứng mục tiêu (giây) để nội suy cự ly cảnh báo theo tốc độ.
    pub reaction_time_s: f64,
    /// Khoảng đệm cộng thêm (mét) trước biển.
    pub buffer_distance_m: f64,
    /// Ngưỡng dung sai vượt tốc độ cho phép (km/h) trước khi chuyển `lvl = 3`.
    pub overspeed_margin_kmh: u16,
    /// Số lần báo tối đa cho mỗi biển trong một lần tiếp cận.
    pub max_alerts_per_sign: u8,
    /// Quãng đường làm mới lại cảnh báo (mét) nếu đi xa khỏi biển rồi quay lại.
    pub rearm_after_steps: u32,
}

impl Default for AlertConfig {
    fn default() -> Self {
        Self {
            reaction_time_s: 9.0,
            buffer_distance_m: 120.0,
            overspeed_margin_kmh: 3,
            max_alerts_per_sign: 1,
            rearm_after_steps: 20,
        }
    }
}

impl AlertConfig {
    pub fn threshold_range_for(&self, kind: SignKind) -> (f64, f64) {
        match kind {
            SignKind::SpeedCamera | SignKind::AverageSpeedCamera => (250.0, 950.0),
            SignKind::Toll => (300.0, 1000.0),
            SignKind::RestArea => (250.0, 1000.0),
            SignKind::SpeedLimit
            | SignKind::SpeedLimitEnd
            | SignKind::UrbanStart
            | SignKind::UrbanEnd
            | SignKind::NoOvertaking
            | SignKind::NoOvertakingEnd
            | SignKind::RestrictionEndAll => (180.0, 750.0),
            SignKind::NoTurn | SignKind::NoUTurn | SignKind::WeightLimit => (80.0, 400.0),
        }
    }

    pub fn dynamic_warn_distance_m(&self, speed_kmh: f64, kind: SignKind) -> f64 {
        let (min_d, max_d) = self.threshold_range_for(kind);
        let speed_mps = speed_kmh.max(0.0) / 3.6;
        (speed_mps * self.reaction_time_s + self.buffer_distance_m).clamp(min_d, max_d)
    }

    pub fn priority_score(&self, sign: &UpcomingSign, current_speed_kmh: f64) -> i32 {
        let base = match sign.kind {
            SignKind::SpeedCamera | SignKind::AverageSpeedCamera => 100,
            SignKind::SpeedLimit => {
                if let Some(v) = sign.value {
                    if current_speed_kmh > v {
                        95
                    } else {
                        80
                    }
                } else {
                    75
                }
            }
            SignKind::UrbanStart => 85,
            SignKind::NoOvertaking | SignKind::WeightLimit => 70,
            SignKind::NoTurn | SignKind::NoUTurn => 65,
            SignKind::Toll => 60,
            SignKind::SpeedLimitEnd | SignKind::UrbanEnd | SignKind::NoOvertakingEnd => 50,
            SignKind::RestArea | SignKind::RestrictionEndAll => 40,
        };
        // Ưu tiên cao hơn nếu ở gần hơn
        base * 1000 - (sign.distance_m as i32)
    }
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct CoastDownAdvisory {
    pub target_kmh: u16,
    pub distance_m: u16,
    pub required_distance_m: u16,
    pub progress_pct: u8,
    pub urgency: String,
    pub is_speed_cliff: bool,
    pub hint_vi: String,
}

#[derive(Debug, Clone, Serialize)]
pub struct AlertOutput {
    pub level: AlertLevel,
    pub events: Vec<AlertEvent>,
    pub watch_payload: WatchPayload,
    pub coast_down: Option<CoastDownAdvisory>,
    pub haptic_pattern: String,
    pub spoken_summary_vi: Option<String>,
}

#[derive(Debug, Clone)]
struct AlertTrackerEntry {
    count: u8,
    last_seen_step: u32,
}

pub struct AlertEngine {
    config: AlertConfig,
    step_counter: u32,
    alerted: HashMap<String, AlertTrackerEntry>,
    prev_overspeed: bool,
    prev_limit_kmh: Option<u16>,
    prev_in_urban: Option<bool>,
    prev_avg_section_id: Option<String>,
    prev_avg_over: bool,
}

impl AlertEngine {
    pub fn new(config: AlertConfig) -> Self {
        Self {
            config,
            step_counter: 0,
            alerted: HashMap::new(),
            prev_overspeed: false,
            prev_limit_kmh: None,
            prev_in_urban: None,
            prev_avg_section_id: None,
            prev_avg_over: false,
        }
    }

    pub fn evaluate(
        &mut self,
        timestamp_ms: i64,
        speed_kmh: f64,
        state: &RoadState,
        upcoming: &[UpcomingSign],
    ) -> AlertOutput {
        self.step_counter += 1;
        let current_step = self.step_counter;

        // Dọn các biển đã bỏ qua lâu để không khóa cảnh báo nếu người lái quay vòng lại sau
        let active_ids: std::collections::HashSet<&str> = upcoming.iter().map(|u| u.id.as_str()).collect();
        let rearm_steps = self.config.rearm_after_steps;
        self.alerted
            .retain(|id, entry| active_ids.contains(id.as_str()) || current_step - entry.last_seen_step < rearm_steps);
        for id in &active_ids {
            if let Some(entry) = self.alerted.get_mut(*id) {
                entry.last_seen_step = current_step;
            }
        }

        let mut events = Vec::new();
        let mut level = AlertLevel::Normal;

        // 1. Kiểm tra chuyển đổi trạng thái giới hạn tốc độ / khu đông dân cư
        if let Some(prev_urb) = self.prev_in_urban {
            if prev_urb != state.in_urban {
                let (ev_type, kind, msg) = if state.in_urban {
                    (
                        "entered_urban",
                        SignKind::UrbanStart,
                        format!(
                            "Đã vào khu đông dân cư, giới hạn {} km/h",
                            state.speed_limit_kmh.map(|v| v.to_string()).unwrap_or_else(|| "?".into())
                        ),
                    )
                } else {
                    (
                        "exited_urban",
                        SignKind::UrbanEnd,
                        format!(
                            "Đã ra khỏi khu đông dân cư, giới hạn {} km/h",
                            state.speed_limit_kmh.map(|v| v.to_string()).unwrap_or_else(|| "?".into())
                        ),
                    )
                };
                events.push(AlertEvent {
                    timestamp_ms,
                    event_type: ev_type.to_string(),
                    sign_id: None,
                    kind: Some(kind),
                    level: AlertLevel::Info,
                    distance_m: Some(0),
                    limit_kmh: state.speed_limit_kmh,
                    message_vi: msg,
                });
            }
        }
        if self.prev_limit_kmh.is_some() && self.prev_limit_kmh != state.speed_limit_kmh {
            events.push(AlertEvent {
                timestamp_ms,
                event_type: "speed_limit_changed".to_string(),
                sign_id: None,
                kind: None,
                level: AlertLevel::Info,
                distance_m: Some(0),
                limit_kmh: state.speed_limit_kmh,
                message_vi: format!(
                    "Giới hạn tốc độ hiện tại: {} km/h",
                    state.speed_limit_kmh.map(|v| v.to_string()).unwrap_or_else(|| "chưa rõ".into())
                ),
            });
        }
        self.prev_in_urban = Some(state.in_urban);
        self.prev_limit_kmh = state.speed_limit_kmh;

        // 2. Chọn biển ưu tiên nhất phía trước cho watch payload & kiểm tra ngưỡng cảnh báo
        let primary_upcoming = upcoming
            .iter()
            .max_by_key(|u| self.config.priority_score(u, speed_kmh));

        for sign in upcoming {
            let warn_dist = self.config.dynamic_warn_distance_m(speed_kmh, sign.kind);
            if (sign.distance_m as f64) <= warn_dist {
                let is_high_warn = matches!(
                    sign.kind,
                    SignKind::SpeedCamera
                        | SignKind::AverageSpeedCamera
                        | SignKind::UrbanStart
                        | SignKind::NoOvertaking
                        | SignKind::WeightLimit
                ) || (sign.kind == SignKind::SpeedLimit
                    && sign
                        .value
                        .zip(state.speed_limit_kmh)
                        .map(|(nv, cur)| nv < (cur as f64))
                        .unwrap_or(true));

                let sign_lvl = if is_high_warn {
                    AlertLevel::Warning
                } else {
                    AlertLevel::Info
                };
                if sign_lvl > level {
                    level = sign_lvl;
                }

                let entry = self.alerted.entry(sign.id.clone()).or_insert(AlertTrackerEntry {
                    count: 0,
                    last_seen_step: current_step,
                });
                entry.last_seen_step = current_step;

                if entry.count < self.config.max_alerts_per_sign {
                    entry.count += 1;
                    let lim_u16 = sign.value.map(|v| v.round() as u16);
                    let msg = match lim_u16 {
                        Some(v) => format!("Phía trước {} m: {} ({} km/h)", sign.distance_m, sign.kind.label_vi(), v),
                        None => format!("Phía trước {} m: {}", sign.distance_m, sign.kind.label_vi()),
                    };
                    events.push(AlertEvent {
                        timestamp_ms,
                        event_type: "sign_approaching".to_string(),
                        sign_id: Some(sign.id.clone()),
                        kind: Some(sign.kind),
                        level: sign_lvl,
                        distance_m: Some(sign.distance_m),
                        limit_kmh: lim_u16,
                        message_vi: msg,
                    });
                }
            } else if level == AlertLevel::Normal {
                level = AlertLevel::Info;
            }
        }

        // 2b. Theo dõi đoạn đo tốc độ trung bình (Average Speed Zone)
        if let Some(ref zone) = state.average_speed_zone {
            if self.prev_avg_section_id.as_deref() != Some(zone.section_id.as_str()) {
                events.push(AlertEvent {
                    timestamp_ms,
                    event_type: "avg_zone_entered".to_string(),
                    sign_id: None,
                    kind: Some(SignKind::AverageSpeedCamera),
                    level: AlertLevel::Warning,
                    distance_m: Some(0),
                    limit_kmh: Some(zone.limit_kmh),
                    message_vi: format!(
                        "Vào đoạn đo tốc độ trung bình ({} km/h, {} m)",
                        zone.limit_kmh, zone.total_length_m
                    ),
                });
                if AlertLevel::Warning > level {
                    level = AlertLevel::Warning;
                }
                self.prev_avg_over = false;
            }
            if zone.is_over_limit {
                level = AlertLevel::Overspeed;
                if !self.prev_avg_over {
                    events.push(AlertEvent {
                        timestamp_ms,
                        event_type: "avg_zone_overspeed".to_string(),
                        sign_id: None,
                        kind: Some(SignKind::AverageSpeedCamera),
                        level: AlertLevel::Overspeed,
                        distance_m: Some((zone.remaining_m.min(u16::MAX as u32)) as u16),
                        limit_kmh: Some(zone.limit_kmh),
                        message_vi: format!(
                            "Tốc độ trung bình {}/{} km/h — khuyến nghị giữ ≤ {} km/h",
                            zone.current_avg_kmh, zone.limit_kmh, zone.recommended_kmh
                        ),
                    });
                }
                self.prev_avg_over = true;
            } else {
                self.prev_avg_over = false;
            }
            self.prev_avg_section_id = Some(zone.section_id.clone());
        } else {
            if self.prev_avg_section_id.is_some() {
                events.push(AlertEvent {
                    timestamp_ms,
                    event_type: "avg_zone_exited".to_string(),
                    sign_id: None,
                    kind: Some(SignKind::AverageSpeedCamera),
                    level: AlertLevel::Info,
                    distance_m: Some(0),
                    limit_kmh: state.speed_limit_kmh,
                    message_vi: "Ra khỏi đoạn đo tốc độ trung bình".to_string(),
                });
            }
            self.prev_avg_section_id = None;
            self.prev_avg_over = false;
        }

        // 3. Kiểm tra đang vượt tốc độ (ưu tiên cao nhất lvl = 3)
        let spd_rounded = speed_kmh.round().clamp(0.0, 250.0) as u16;
        let is_overspeed = state
            .speed_limit_kmh
            .map(|lim| speed_kmh > (lim + self.config.overspeed_margin_kmh) as f64)
            .unwrap_or(false);

        if is_overspeed {
            level = AlertLevel::Overspeed;
            if !self.prev_overspeed {
                let lim = state.speed_limit_kmh.unwrap_or(0);
                events.push(AlertEvent {
                    timestamp_ms,
                    event_type: "overspeed_started".to_string(),
                    sign_id: None,
                    kind: None,
                    level: AlertLevel::Overspeed,
                    distance_m: Some(0),
                    limit_kmh: Some(lim),
                    message_vi: format!("Vượt tốc độ! Hiện tại {} / {} km/h", spd_rounded, lim),
                });
            }
        }
        self.prev_overspeed = is_overspeed;

        let mut nxt = primary_upcoming.map(|u| WatchNextAlert {
            k: u.kind.watch_code().to_string(),
            d: u.distance_m.min(5000),
            lim: u.value.and_then(|v| {
                let r = v.round() as u16;
                if (5..=120).contains(&r) {
                    Some(r)
                } else {
                    None
                }
            }),
        });

        if let Some(ref zone) = state.average_speed_zone {
            let zone_rem = zone.remaining_m.min(5000) as u16;
            let use_zone = match primary_upcoming {
                None => true,
                Some(u) => u.distance_m > zone_rem,
            };
            if use_zone {
                let target_lim = if zone.recommended_kmh >= 5 {
                    zone.recommended_kmh
                } else {
                    zone.limit_kmh
                }
                .clamp(5, 120);
                nxt = Some(WatchNextAlert {
                    k: "avg".to_string(),
                    d: zone_rem,
                    lim: Some(target_lim),
                });
            }
        }

        let watch_payload = WatchPayload {
            v: 1,
            spd: spd_rounded,
            lim: state.speed_limit_kmh.map(|l| l.clamp(5, 120)),
            urb: Some(state.in_urban),
            ovt: Some(state.no_overtaking),
            nxt,
            lvl: level as u8,
        };

        let coast_down = compute_coast_down(speed_kmh, state, upcoming);
        let has_camera_warn = events.iter().any(|ev| {
            ev.level >= AlertLevel::Warning
                && matches!(
                    ev.kind,
                    Some(SignKind::SpeedCamera | SignKind::AverageSpeedCamera)
                )
        }) || (level == AlertLevel::Warning
            && primary_upcoming
                .map(|u| matches!(u.kind, SignKind::SpeedCamera | SignKind::AverageSpeedCamera))
                .unwrap_or(false));

        let has_end_release = events.iter().any(|ev| {
            ev.event_type == "exited_urban"
                || ev.event_type == "avg_zone_exited"
                || matches!(
                    ev.kind,
                    Some(
                        SignKind::UrbanEnd
                            | SignKind::SpeedLimitEnd
                            | SignKind::NoOvertakingEnd
                            | SignKind::RestrictionEndAll
                    )
                )
        });

        let haptic_pattern = if level == AlertLevel::Overspeed {
            "overspeed_double"
        } else if has_camera_warn {
            "camera_triple"
        } else if level == AlertLevel::Warning {
            "speed_step_down"
        } else if has_end_release {
            "soft_single"
        } else {
            "none"
        }
        .to_string();

        let spoken_summary_vi = build_spoken_summary(&events);

        AlertOutput {
            level,
            events,
            watch_payload,
            coast_down,
            haptic_pattern,
            spoken_summary_vi,
        }
    }
}

fn compute_coast_down(
    speed_kmh: f64,
    state: &RoadState,
    upcoming: &[UpcomingSign],
) -> Option<CoastDownAdvisory> {
    let decel_mps2 = if state.wet_road { 1.1 } else { 1.5 };
    let v_cur_mps = speed_kmh.max(0.0) / 3.6;

    let mut best: Option<(u16, u16, u16, u8, String, bool)> = None;
    for sign in upcoming {
        let target_u16 = match sign.kind {
            SignKind::SpeedLimit => sign.value.map(|v| v.round() as u16),
            SignKind::UrbanStart => Some(50),
            SignKind::Toll => Some(40),
            _ => None,
        };
        let Some(target) = target_u16 else { continue };
        if speed_kmh <= (target as f64) + 5.0 {
            continue;
        }
        let v_tgt_mps = (target as f64) / 3.6;
        let d_req_f = ((v_cur_mps * v_cur_mps - v_tgt_mps * v_tgt_mps) / (2.0 * decel_mps2)).max(30.0);
        let d_req = d_req_f.round() as u16;
        let dist = sign.distance_m.max(1);
        let ratio = (d_req_f / (dist as f64)).clamp(0.0, 1.0);
        let progress_pct = (ratio * 100.0).round() as u8;
        let urgency = if (dist as f64) <= d_req_f * 0.85 {
            "brake_now"
        } else if (dist as f64) <= d_req_f * 1.40 {
            "advisory"
        } else {
            "watch"
        }
        .to_string();
        let is_speed_cliff = (speed_kmh - (target as f64)) >= 30.0
            || state
                .speed_limit_kmh
                .map(|cur| cur >= target + 30)
                .unwrap_or(false);
        let replace_best = match best {
            None => true,
            Some((_, prev_dist, _, _, _, _)) => sign.distance_m < prev_dist,
        };
        if replace_best {
            best = Some((target, sign.distance_m, d_req, progress_pct, urgency, is_speed_cliff));
        }
    }

    best.map(
        |(target_kmh, distance_m, required_distance_m, progress_pct, urgency, is_speed_cliff)| {
            let hint_vi = if urgency == "brake_now" {
                format!("Giảm tốc ngay → {} km/h", target_kmh)
            } else if urgency == "advisory" {
                format!("Nhả ga êm → {} km/h", target_kmh)
            } else {
                format!("Phía trước {} km/h ({} m)", target_kmh, distance_m)
            };
            CoastDownAdvisory {
                target_kmh,
                distance_m,
                required_distance_m,
                progress_pct,
                urgency,
                is_speed_cliff,
                hint_vi,
            }
        },
    )
}

fn build_spoken_summary(events: &[AlertEvent]) -> Option<String> {
    if events.is_empty() {
        return None;
    }
    if events.len() == 1 {
        return Some(events[0].message_vi.clone());
    }
    if let Some(urgent) = events.iter().find(|e| e.level == AlertLevel::Overspeed) {
        return Some(urgent.message_vi.clone());
    }

    let sign_events: Vec<&AlertEvent> = events
        .iter()
        .filter(|e| e.event_type == "sign_approaching")
        .collect();
    let non_sign: Vec<&AlertEvent> = events
        .iter()
        .filter(|e| e.event_type != "sign_approaching")
        .collect();

    let mut parts: Vec<String> = Vec::new();
    for ev in &non_sign {
        parts.push(ev.message_vi.clone());
    }
    if sign_events.len() == 1 {
        parts.push(sign_events[0].message_vi.clone());
    } else if sign_events.len() > 1 {
        let min_dist = sign_events.iter().filter_map(|e| e.distance_m).min().unwrap_or(0);
        let rounded_d = ((min_dist + 5) / 10) * 10;
        let phrases: Vec<String> = sign_events
            .iter()
            .take(3)
            .map(|ev| match (ev.kind, ev.limit_kmh) {
                (Some(SignKind::SpeedLimit), Some(lim)) => format!("giới hạn {lim}"),
                (Some(k), Some(lim)) => format!("{} {lim}", k.label_vi().to_lowercase()),
                (Some(k), None) => k.label_vi().to_lowercase(),
                (None, _) => ev.message_vi.clone(),
            })
            .collect();
        let joined = match phrases.len() {
            0 => String::new(),
            1 => phrases[0].clone(),
            2 => format!("{} và {}", phrases[0], phrases[1]),
            _ => format!("{}, {} và {}", phrases[0], phrases[1], phrases[2]),
        };
        if !joined.is_empty() {
            parts.push(format!("Phía trước {} mét: {}", rounded_d, joined));
        }
    }

    if parts.is_empty() {
        None
    } else {
        Some(parts.join(". "))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::model::AverageSpeedZoneState;

    fn sample_state() -> RoadState {
        RoadState {
            matched_way: Some(1),
            travel_forward: true,
            speed_limit_kmh: Some(60),
            min_speed_kmh: None,
            in_urban: true,
            no_overtaking: false,
            gps_degraded: false,
            safe_distance_m: Some(35),
            wet_road: false,
            current_lane: None,
            road_layer: 0,
            on_elevated_way: false,
            average_speed_zone: None,
        }
    }

    #[test]
    fn test_dedup_and_overspeed_and_payload_size() {
        let mut engine = AlertEngine::new(AlertConfig::default());
        let state = sample_state();
        let cam_far = UpcomingSign {
            id: "osm:node/99".into(),
            kind: SignKind::SpeedCamera,
            qcvn_code: None,
            distance_m: 450,
            value: Some(60.0),
        };

        // Ở 450 m (> ngưỡng 265 m ở 58 km/h) -> chỉ mức Info trên đồng hồ, chưa phát cảnh báo
        let out0 = engine.evaluate(500, 58.0, &state, std::slice::from_ref(&cam_far));
        assert_eq!(out0.level, AlertLevel::Info);
        assert!(out0.events.is_empty());

        // Vào trong ngưỡng cảnh báo (240 m <= 265 m) -> phát 1 sự kiện Warning + camera_triple
        let cam_near = UpcomingSign { distance_m: 240, ..cam_far.clone() };
        let out1 = engine.evaluate(1000, 58.0, &state, std::slice::from_ref(&cam_near));
        assert_eq!(out1.level, AlertLevel::Warning);
        assert_eq!(out1.haptic_pattern, "camera_triple");
        assert_eq!(out1.events.len(), 1);
        assert_eq!(out1.events[0].event_type, "sign_approaching");

        // Kiểm tra payload nhỏ hơn 256 byte (mục tiêu) và 1024 byte (Wear Engine)
        let json_str = out1.watch_payload.to_minified_json().unwrap();
        assert!(json_str.len() < 256, "Payload too large: {}", json_str);

        // Tiến lại gần 120 m -> chống báo trùng (không phát lại sign_approaching)
        let cam_closer = UpcomingSign { distance_m: 120, ..cam_far };
        let out2 = engine.evaluate(2000, 58.0, &state, &[cam_closer]);
        assert!(out2.events.is_empty());

        // Vượt tốc độ -> lvl = 3 + overspeed_started + overspeed_double
        let out3 = engine.evaluate(3000, 68.0, &state, &[]);
        assert_eq!(out3.level, AlertLevel::Overspeed);
        assert_eq!(out3.haptic_pattern, "overspeed_double");
        assert_eq!(out3.events[0].event_type, "overspeed_started");
    }

    #[test]
    fn test_coast_down_coalescing_and_avg_zone_alerts() {
        let mut engine = AlertEngine::new(AlertConfig::default());
        let mut state = sample_state();
        state.speed_limit_kmh = Some(120);
        state.in_urban = false;
        state.average_speed_zone = Some(AverageSpeedZoneState {
            section_id: "ct01-avg-1".into(),
            limit_kmh: 80,
            total_length_m: 1000,
            traveled_m: 300,
            remaining_m: 700,
            elapsed_s: 12,
            current_avg_kmh: 90,
            recommended_kmh: 76,
            is_over_limit: true,
        });

        let up1 = UpcomingSign {
            id: "osm:node/1".into(),
            kind: SignKind::SpeedLimit,
            qcvn_code: Some("P.127".into()),
            distance_m: 211,
            value: Some(50.0),
        };
        let up2 = UpcomingSign {
            id: "osm:node/2".into(),
            kind: SignKind::NoTurn,
            qcvn_code: Some("P.123a".into()),
            distance_m: 211,
            value: None,
        };
        let out = engine.evaluate(5000, 110.0, &state, &[up1.clone(), up2]);
        assert_eq!(out.level, AlertLevel::Overspeed);
        assert!(out.coast_down.as_ref().unwrap().is_speed_cliff);
        assert_eq!(out.coast_down.as_ref().unwrap().urgency, "advisory");
        let near_cliff = UpcomingSign { distance_m: 150, ..up1 };
        let out_brake = engine.evaluate(5500, 110.0, &state, &[near_cliff]);
        assert_eq!(out_brake.coast_down.as_ref().unwrap().urgency, "brake_now");
        assert!(out.events.iter().any(|e| e.event_type == "avg_zone_entered"));
        assert!(out.events.iter().any(|e| e.event_type == "avg_zone_overspeed"));
        assert_eq!(out.watch_payload.nxt.as_ref().unwrap().k, "spd");

        // Kiểm tra gộp nhiều biển khi không có overspeed
        let mut calm_engine = AlertEngine::new(AlertConfig::default());
        let mut calm_state = sample_state();
        calm_state.speed_limit_kmh = Some(60);
        let out_calm = calm_engine.evaluate(
            1000,
            50.0,
            &calm_state,
            &[
                UpcomingSign {
                    id: "osm:node/10".into(),
                    kind: SignKind::SpeedLimit,
                    qcvn_code: Some("P.127".into()),
                    distance_m: 211,
                    value: Some(50.0),
                },
                UpcomingSign {
                    id: "osm:node/11".into(),
                    kind: SignKind::NoTurn,
                    qcvn_code: Some("P.123a".into()),
                    distance_m: 215,
                    value: None,
                },
            ],
        );
        let spoken = out_calm.spoken_summary_vi.unwrap();
        assert!(spoken.contains("210 mét"));
        assert!(spoken.contains("giới hạn 50"));
        assert!(spoken.contains("cấm rẽ"));
    }
}
