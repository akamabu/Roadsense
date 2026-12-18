use std::collections::HashSet;
use std::fmt::Write;

use serde::Serialize;

use crate::alert_engine::AlertOutput;
use crate::geo::haversine_m;
use crate::model::{AlertLevel, GpsFix, RoadState};

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct TripScorecard {
    pub total_distance_m: u32,
    pub duration_s: u32,
    pub fix_count: u32,
    pub max_speed_kmh: u16,
    pub avg_speed_kmh: u16,
    pub overspeed_events: u32,
    pub overspeed_duration_s: u32,
    pub smooth_coast_downs: u32,
    pub hard_brake_advisories: u32,
    pub avg_speed_zones_passed: u32,
    pub avg_speed_zones_compliant: u32,
    pub safety_score: u8,
    pub grade: String,
    pub summary_vi: String,
}

#[derive(Debug, Default)]
pub struct TripTracker {
    fixes: Vec<GpsFix>,
    total_distance_m: f64,
    first_ts_ms: Option<i64>,
    last_ts_ms: Option<i64>,
    max_speed_kmh: f64,
    overspeed_events: u32,
    overspeed_duration_ms: i64,
    in_overspeed: bool,
    smooth_coast_downs: u32,
    hard_brake_advisories: u32,
    avg_zone_ids_seen: HashSet<String>,
    avg_zone_ids_over: HashSet<String>,
    active_coast_target: Option<u16>,
    active_coast_brake_triggered: bool,
}

impl TripTracker {
    pub fn new() -> Self {
        Self::default()
    }

    pub fn record_step(&mut self, fix: GpsFix, state: &RoadState, alert: &AlertOutput) {
        if self.first_ts_ms.is_none() {
            self.first_ts_ms = Some(fix.timestamp_ms);
        }
        let dt_ms = self
            .last_ts_ms
            .map(|prev| fix.timestamp_ms.saturating_sub(prev).max(0))
            .unwrap_or(0);
        if let Some(prev_fix) = self.fixes.last() {
            let step_dist = haversine_m(prev_fix.lat, prev_fix.lon, fix.lat, fix.lon);
            if step_dist.is_finite() && step_dist < 1_500.0 {
                self.total_distance_m += step_dist;
            }
        }
        self.last_ts_ms = Some(fix.timestamp_ms);
        self.fixes.push(fix);

        if fix.speed_kmh > self.max_speed_kmh {
            self.max_speed_kmh = fix.speed_kmh;
        }

        let explicit_overspeed_event = alert
            .events
            .iter()
            .any(|e| e.event_type == "overspeed_started" || e.event_type == "avg_zone_overspeed");
        let is_overspeed = alert.level >= AlertLevel::Overspeed;
        if explicit_overspeed_event || (!self.in_overspeed && is_overspeed) {
            self.overspeed_events += 1;
        }
        if is_overspeed {
            self.overspeed_duration_ms += dt_ms;
        }
        self.in_overspeed = is_overspeed;

        if let Some(zone) = &state.average_speed_zone {
            self.avg_zone_ids_seen.insert(zone.section_id.clone());
            if zone.is_over_limit {
                self.avg_zone_ids_over.insert(zone.section_id.clone());
            }
        }

        // Theo dõi pha nhả ga êm (Coast-Down)
        match &alert.coast_down {
            Some(cd) => {
                if self.active_coast_target != Some(cd.target_kmh) {
                    self.active_coast_target = Some(cd.target_kmh);
                    self.active_coast_brake_triggered = false;
                }
                if cd.urgency == "brake_now" && !self.active_coast_brake_triggered {
                    self.active_coast_brake_triggered = true;
                    self.hard_brake_advisories += 1;
                }
            }
            None => {
                if let Some(prev_target) = self.active_coast_target.take() {
                    if !self.active_coast_brake_triggered
                        && fix.speed_kmh <= (prev_target as f64) + 5.0
                    {
                        self.smooth_coast_downs += 1;
                    }
                    self.active_coast_brake_triggered = false;
                }
            }
        }
    }

    pub fn scorecard(&self) -> TripScorecard {
        let duration_s = match (self.first_ts_ms, self.last_ts_ms) {
            (Some(s), Some(e)) if e > s => ((e - s) / 1000) as u32,
            _ => 0,
        };
        let total_distance_m = self.total_distance_m.round() as u32;
        let avg_speed_kmh = if duration_s > 0 {
            (((self.total_distance_m / (duration_s as f64)) * 3.6)
                .round()
                .clamp(0.0, 250.0)) as u16
        } else if !self.fixes.is_empty() {
            let sum: f64 = self.fixes.iter().map(|f| f.speed_kmh.max(0.0)).sum();
            (sum / (self.fixes.len() as f64)).round().clamp(0.0, 250.0) as u16
        } else {
            0
        };

        let overspeed_duration_s = (self.overspeed_duration_ms / 1000) as u32;
        let avg_zones_passed = self.avg_zone_ids_seen.len() as u32;
        let avg_zones_over = self.avg_zone_ids_over.len() as u32;
        let avg_zones_compliant = avg_zones_passed.saturating_sub(avg_zones_over);

        let penalty_events = (self.overspeed_events as i32) * 6;
        let penalty_dur = ((overspeed_duration_s / 5) as i32).min(35);
        let penalty_brake = (self.hard_brake_advisories as i32) * 4;
        let penalty_avg = (avg_zones_over as i32) * 10;
        let bonus_smooth = (self.smooth_coast_downs.min(5) as i32) * 2;

        let safety_score = (100 - penalty_events - penalty_dur - penalty_brake - penalty_avg + bonus_smooth)
            .clamp(0, 100) as u8;

        let grade = match safety_score {
            95..=100 => "A+",
            85..=94 => "A",
            75..=84 => "B",
            60..=74 => "C",
            _ => "D",
        }
        .to_string();

        let summary_vi = format!(
            "Điểm an toàn {safety_score}/100 ({grade}) • Quãng đường {:.1} km • {} lần vượt tốc • {} pha nhả ga êm",
            (total_distance_m as f64) / 1000.0,
            self.overspeed_events,
            self.smooth_coast_downs
        );

        TripScorecard {
            total_distance_m,
            duration_s,
            fix_count: self.fixes.len() as u32,
            max_speed_kmh: self.max_speed_kmh.round().clamp(0.0, 250.0) as u16,
            avg_speed_kmh,
            overspeed_events: self.overspeed_events,
            overspeed_duration_s,
            smooth_coast_downs: self.smooth_coast_downs,
            hard_brake_advisories: self.hard_brake_advisories,
            avg_speed_zones_passed: avg_zones_passed,
            avg_speed_zones_compliant: avg_zones_compliant,
            safety_score,
            grade,
            summary_vi,
        }
    }

    /// Xuất vết GPX ẩn danh cho cộng đồng OSM: tự cắt bỏ `trim_ends_m` (mặc định 300 m) ở hai đầu
    /// để bảo vệ địa chỉ nhà riêng / nơi làm việc và không gắn thông tin nhận dạng thiết bị.
    pub fn export_anonymized_gpx(&self, trim_ends_m: f64) -> String {
        let trim_m = trim_ends_m.max(0.0);
        let mut cum = Vec::with_capacity(self.fixes.len());
        let mut acc = 0.0_f64;
        for (i, fix) in self.fixes.iter().enumerate() {
            if i > 0 {
                let prev = &self.fixes[i - 1];
                let d = haversine_m(prev.lat, prev.lon, fix.lat, fix.lon);
                if d.is_finite() && d < 1_500.0 {
                    acc += d;
                }
            }
            cum.push(acc);
        }

        let mut kept: Vec<&GpsFix> = Vec::new();
        for (i, fix) in self.fixes.iter().enumerate() {
            let from_start = cum[i];
            let to_end = acc - cum[i];
            if from_start >= trim_m && to_end >= trim_m {
                kept.push(fix);
            }
        }

        let mut xml = String::from(
            "<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n\
             <gpx version=\"1.1\" creator=\"RoadSense Anonymized GPX\" xmlns=\"http://www.topografix.com/GPX/1/1\">\n\
             <metadata><name>RoadSense Anonymized Trip</name></metadata>\n\
             <trk><name>Anonymized Track</name><trkseg>\n",
        );
        for fix in kept {
            let _ = writeln!(
                xml,
                "<trkpt lat=\"{:.5}\" lon=\"{:.5}\"></trkpt>",
                fix.lat, fix.lon
            );
        }
        xml.push_str("</trkseg></trk>\n</gpx>\n");
        xml
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::AlertEngine;

    fn sample_road_state(limit: u16) -> RoadState {
        RoadState {
            matched_way: Some(101),
            travel_forward: true,
            speed_limit_kmh: Some(limit),
            min_speed_kmh: None,
            in_urban: false,
            no_overtaking: false,
            gps_degraded: false,
            safe_distance_m: Some(55),
            wet_road: false,
            current_lane: Some(1),
            road_layer: 0,
            on_elevated_way: false,
            average_speed_zone: None,
        }
    }

    #[test]
    fn test_trip_scorecard_counts_overspeed_and_smooth_coast_down() {
        let mut tracker = TripTracker::new();
        let state80 = sample_road_state(80);
        let state60 = sample_road_state(60);

        let advisory_alert = AlertOutput {
            level: AlertLevel::Warning,
            events: Vec::new(),
            watch_payload: crate::WatchPayload {
                v: 1,
                spd: 76,
                lim: Some(80),
                urb: Some(false),
                ovt: Some(false),
                nxt: None,
                lvl: 2,
            },
            coast_down: Some(crate::CoastDownAdvisory {
                target_kmh: 60,
                distance_m: 260,
                required_distance_m: 150,
                progress_pct: 58,
                urgency: "advisory".into(),
                is_speed_cliff: false,
                hint_vi: "Nhả ga êm".into(),
            }),
            haptic_pattern: "speed_step_down".into(),
            spoken_summary_vi: None,
        };

        let ok_alert = AlertOutput {
            level: AlertLevel::Normal,
            events: Vec::new(),
            watch_payload: crate::WatchPayload {
                v: 1,
                spd: 58,
                lim: Some(60),
                urb: Some(false),
                ovt: Some(false),
                nxt: None,
                lvl: 0,
            },
            coast_down: None,
            haptic_pattern: "none".into(),
            spoken_summary_vi: None,
        };

        tracker.record_step(
            GpsFix {
                timestamp_ms: 0,
                lat: 10.8000,
                lon: 106.7000,
                speed_kmh: 76.0,
                heading_deg: 0.0,
                accuracy_m: 5.0,
            },
            &state80,
            &advisory_alert,
        );
        tracker.record_step(
            GpsFix {
                timestamp_ms: 10_000,
                lat: 10.8020,
                lon: 106.7000,
                speed_kmh: 58.0,
                heading_deg: 0.0,
                accuracy_m: 5.0,
            },
            &state60,
            &ok_alert,
        );

        let sc = tracker.scorecard();
        assert_eq!(sc.smooth_coast_downs, 1);
        assert_eq!(sc.overspeed_events, 0);
        assert_eq!(sc.safety_score, 100);
        assert_eq!(sc.grade, "A+");
    }

    #[test]
    fn test_export_anonymized_gpx_trims_300m_both_ends() {
        let mut tracker = TripTracker::new();
        let state = sample_road_state(80);
        let mut engine = AlertEngine::new(crate::AlertConfig::default());
        // 15 điểm dọc kinh tuyến, mỗi điểm ~111 m -> tổng ~1554 m
        for i in 0..15 {
            let fix = GpsFix {
                timestamp_ms: (i as i64) * 5_000,
                lat: 10.8000 + (i as f64) * 0.0010,
                lon: 106.7000,
                speed_kmh: 75.0,
                heading_deg: 0.0,
                accuracy_m: 5.0,
            };
            let out = engine.evaluate(fix.timestamp_ms, fix.speed_kmh, &state, &[]);
            tracker.record_step(fix, &state, &out);
        }

        let gpx = tracker.export_anonymized_gpx(300.0);
        assert!(gpx.contains("<gpx version=\"1.1\""));
        assert!(!gpx.contains("lat=\"10.80000\""), "Start point must be trimmed");
        assert!(!gpx.contains("lat=\"10.81400\""), "End point must be trimmed");
        assert!(gpx.contains("lat=\"10.80700\""), "Middle corridor point must be preserved");
    }
}
