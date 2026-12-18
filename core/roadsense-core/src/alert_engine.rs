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

#[derive(Debug, Clone, Serialize)]
pub struct AlertOutput {
    pub level: AlertLevel,
    pub events: Vec<AlertEvent>,
    pub watch_payload: WatchPayload,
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

        let nxt = primary_upcoming.map(|u| WatchNextAlert {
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

        let watch_payload = WatchPayload {
            v: 1,
            spd: spd_rounded,
            lim: state.speed_limit_kmh.map(|l| l.clamp(5, 120)),
            urb: Some(state.in_urban),
            ovt: Some(state.no_overtaking),
            nxt,
            lvl: level as u8,
        };

        AlertOutput {
            level,
            events,
            watch_payload,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_dedup_and_overspeed_and_payload_size() {
        let mut engine = AlertEngine::new(AlertConfig::default());
        let state = RoadState {
            matched_way: Some(1),
            travel_forward: true,
            speed_limit_kmh: Some(60),
            min_speed_kmh: None,
            in_urban: true,
            no_overtaking: false,
            gps_degraded: false,
        };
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

        // Vào trong ngưỡng cảnh báo (240 m <= 265 m) -> phát 1 sự kiện Warning
        let cam_near = UpcomingSign { distance_m: 240, ..cam_far.clone() };
        let out1 = engine.evaluate(1000, 58.0, &state, std::slice::from_ref(&cam_near));
        assert_eq!(out1.level, AlertLevel::Warning);
        assert_eq!(out1.events.len(), 1);
        assert_eq!(out1.events[0].event_type, "sign_approaching");

        // Kiểm tra payload nhỏ hơn 256 byte (mục tiêu) và 1024 byte (Wear Engine)
        let json_str = out1.watch_payload.to_minified_json().unwrap();
        assert!(json_str.len() < 256, "Payload too large: {}", json_str);

        // Tiến lại gần 120 m -> chống báo trùng (không phát lại sign_approaching)
        let cam_closer = UpcomingSign { distance_m: 120, ..cam_far };
        let out2 = engine.evaluate(2000, 58.0, &state, &[cam_closer]);
        assert!(out2.events.is_empty());

        // Vượt tốc độ -> lvl = 3 + overspeed_started
        let out3 = engine.evaluate(3000, 68.0, &state, &[]);
        assert_eq!(out3.level, AlertLevel::Overspeed);
        assert_eq!(out3.events[0].event_type, "overspeed_started");
    }
}
