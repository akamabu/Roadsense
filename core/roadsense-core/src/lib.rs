use std::path::Path;
use std::sync::Arc;

use serde::Serialize;

pub mod alert_engine;
pub mod geo;
pub mod map_matcher;
pub mod model;
pub mod spatial_index;
pub mod speed_rules;
pub mod time_window;
pub mod trip_scorecard;

pub use alert_engine::{AlertConfig, AlertEngine, AlertOutput, CoastDownAdvisory};
pub use map_matcher::{
    load_roads_geojson, load_roads_geojson_str, load_signs_geojson, load_signs_geojson_str,
    MapConfig, MapMatcher, MatchStepOutput, RoadNetwork,
};
pub use model::{
    AlertEvent, AlertLevel, AverageSpeedZoneState, EndsAt, GpsFix, RoadSegment, RoadState,
    SignFeature, SignKind, UpcomingSign, WatchNextAlert, WatchPayload, WayDirection,
};
pub use spatial_index::SpatialRoadGrid;
pub use speed_rules::{RoadType, SpeedLimit, SpeedRules, VehicleClass};
pub use trip_scorecard::{TripScorecard, TripTracker};

/// Facade kết hợp MapMatcher + AlertEngine + TripTracker cho từng điểm GPS (mượn tham chiếu).
pub struct RoadSenseEngine<'a> {
    pub matcher: MapMatcher<&'a RoadNetwork, &'a SpeedRules>,
    pub alert_engine: AlertEngine,
    pub trip_tracker: TripTracker,
}

#[derive(Debug, Clone, Serialize)]
pub struct StepResult {
    pub state: RoadState,
    pub upcoming: Vec<UpcomingSign>,
    pub alert: AlertOutput,
}

impl<'a> RoadSenseEngine<'a> {
    pub fn new(
        network: &'a RoadNetwork,
        rules: &'a SpeedRules,
        vehicle: VehicleClass,
        map_config: MapConfig,
        alert_config: AlertConfig,
        initial_urban: bool,
    ) -> Self {
        Self {
            matcher: MapMatcher::new(network, rules, vehicle, map_config, initial_urban),
            alert_engine: AlertEngine::new(alert_config),
            trip_tracker: TripTracker::new(),
        }
    }

    pub fn set_vehicle(&mut self, vehicle: VehicleClass) {
        self.matcher.set_vehicle(vehicle);
    }

    pub fn set_lane(&mut self, lane: Option<u8>) {
        self.matcher.set_lane(lane);
    }

    pub fn set_wet_road(&mut self, wet_road: bool) {
        self.matcher.set_wet_road(wet_road);
    }

    pub fn process_fix(&mut self, fix: GpsFix) -> StepResult {
        let matched = self.matcher.step(fix);
        let alert = self.alert_engine.evaluate(
            fix.timestamp_ms,
            fix.speed_kmh,
            &matched.state,
            &matched.upcoming,
        );
        self.trip_tracker.record_step(fix, &matched.state, &alert);
        StepResult {
            state: matched.state,
            upcoming: matched.upcoming,
            alert,
        }
    }

    pub fn trip_scorecard(&self) -> TripScorecard {
        self.trip_tracker.scorecard()
    }

    pub fn export_anonymized_gpx(&self, trim_ends_m: f64) -> String {
        self.trip_tracker.export_anonymized_gpx(trim_ends_m)
    }
}

/// Facade sở hữu hoàn toàn `Arc<RoadNetwork>` và `Arc<SpeedRules>`, an toàn cho FFI/JNI/Swift.
pub struct OwnedRoadSenseEngine {
    pub network: Arc<RoadNetwork>,
    pub rules: Arc<SpeedRules>,
    pub matcher: MapMatcher<Arc<RoadNetwork>, Arc<SpeedRules>>,
    pub alert_engine: AlertEngine,
    pub trip_tracker: TripTracker,
}

impl OwnedRoadSenseEngine {
    pub fn new(
        network: Arc<RoadNetwork>,
        rules: Arc<SpeedRules>,
        vehicle: VehicleClass,
        map_config: MapConfig,
        alert_config: AlertConfig,
        initial_urban: bool,
    ) -> Self {
        let matcher = MapMatcher::new(
            Arc::clone(&network),
            Arc::clone(&rules),
            vehicle,
            map_config,
            initial_urban,
        );
        Self {
            network,
            rules,
            matcher,
            alert_engine: AlertEngine::new(alert_config),
            trip_tracker: TripTracker::new(),
        }
    }

    pub fn from_geojson_files(
        roads_path: &Path,
        signs_path: &Path,
        vehicle: VehicleClass,
        initial_urban: bool,
    ) -> Result<Self, String> {
        let rules = Arc::new(SpeedRules::embedded().map_err(|e| e.to_string())?);
        let network = Arc::new(RoadNetwork::from_geojson_files(roads_path, signs_path)?);
        Ok(Self::new(
            network,
            rules,
            vehicle,
            MapConfig::default(),
            AlertConfig::default(),
            initial_urban,
        ))
    }

    pub fn from_geojson_strs(
        roads_json: &str,
        signs_json: &str,
        vehicle: VehicleClass,
        initial_urban: bool,
    ) -> Result<Self, String> {
        let rules = Arc::new(SpeedRules::embedded().map_err(|e| e.to_string())?);
        let network = Arc::new(RoadNetwork::from_geojson_strs(roads_json, signs_json)?);
        Ok(Self::new(
            network,
            rules,
            vehicle,
            MapConfig::default(),
            AlertConfig::default(),
            initial_urban,
        ))
    }

    pub fn set_vehicle(&mut self, vehicle: VehicleClass) {
        self.matcher.set_vehicle(vehicle);
    }

    pub fn set_lane(&mut self, lane: Option<u8>) {
        self.matcher.set_lane(lane);
    }

    pub fn set_wet_road(&mut self, wet_road: bool) {
        self.matcher.set_wet_road(wet_road);
    }

    pub fn process_fix(&mut self, fix: GpsFix) -> StepResult {
        let matched = self.matcher.step(fix);
        let alert = self.alert_engine.evaluate(
            fix.timestamp_ms,
            fix.speed_kmh,
            &matched.state,
            &matched.upcoming,
        );
        self.trip_tracker.record_step(fix, &matched.state, &alert);
        StepResult {
            state: matched.state,
            upcoming: matched.upcoming,
            alert,
        }
    }

    pub fn trip_scorecard(&self) -> TripScorecard {
        self.trip_tracker.scorecard()
    }

    pub fn export_anonymized_gpx(&self, trim_ends_m: f64) -> String {
        self.trip_tracker.export_anonymized_gpx(trim_ends_m)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::time::Instant;

    #[test]
    fn test_gps_processing_latency_benchmark() {
        let rules = SpeedRules::embedded().unwrap();
        let roads = vec![RoadSegment {
            osm_way: 1,
            highway: "motorway".into(),
            oneway: true,
            lanes: Some(2),
            is_dual_carriageway: true,
            maxspeed: Some(120),
            name: Some("CT.01".into()),
            ref_code: Some("CT.01".into()),
            coordinates: vec![(106.7000, 10.8000), (106.7000, 10.8200)],
            ..RoadSegment::default()
        }];
        let network = RoadNetwork::new(roads, Vec::new());
        let mut engine = RoadSenseEngine::new(
            &network,
            &rules,
            VehicleClass::CarLight,
            MapConfig::default(),
            AlertConfig::default(),
            false,
        );

        let n = 1000;
        let t0 = Instant::now();
        for i in 0..n {
            let lat = 10.8000 + (i as f64) * 0.000018;
            let _ = engine.process_fix(GpsFix {
                timestamp_ms: (i as i64) * 1000,
                lat,
                lon: 106.7000,
                speed_kmh: 100.0,
                heading_deg: 0.0,
                accuracy_m: 5.0,
            });
        }
        let elapsed = t0.elapsed();
        let per_fix_us = elapsed.as_secs_f64() * 1_000_000.0 / (n as f64);
        println!("Avg GPS step latency over {n} fixes: {per_fix_us:.2} us/fix");
        assert!(per_fix_us < 5_000.0, "Latency too slow: {per_fix_us} us");
    }

    #[test]
    fn test_owned_engine_from_geojson_strs_and_set_vehicle() {
        let roads_json = r#"{
            "type": "FeatureCollection",
            "features": [{
                "type": "Feature",
                "geometry": {"type": "LineString", "coordinates": [[106.7000, 10.8000], [106.7000, 10.8200]]},
                "properties": {"osm_way": 1001, "highway": "primary", "oneway": false, "is_dual_carriageway": true}
            }]
        }"#;
        let signs_json = r#"{"type": "FeatureCollection", "features": []}"#;
        let mut engine =
            OwnedRoadSenseEngine::from_geojson_strs(roads_json, signs_json, VehicleClass::CarLight, false).unwrap();

        let r1 = engine.process_fix(GpsFix {
            timestamp_ms: 1000,
            lat: 10.8050,
            lon: 106.7000,
            speed_kmh: 85.0,
            heading_deg: 0.0,
            accuracy_m: 5.0,
        });
        assert_eq!(r1.state.speed_limit_kmh, Some(90));

        engine.set_vehicle(VehicleClass::Heavy);
        let r2 = engine.process_fix(GpsFix {
            timestamp_ms: 2000,
            lat: 10.8055,
            lon: 106.7000,
            speed_kmh: 85.0,
            heading_deg: 0.0,
            accuracy_m: 5.0,
        });
        assert_eq!(r2.state.speed_limit_kmh, Some(80));
        assert_eq!(r2.alert.watch_payload.lvl, 3);
    }
}
