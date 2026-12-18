use std::borrow::Borrow;
use std::collections::{HashMap, HashSet, VecDeque};
use std::io::Read;
use std::path::Path;

use flate2::read::GzDecoder;
use serde::Deserialize;

use crate::geo::{angle_diff_deg, haversine_m, polyline_length_m, project_point_on_polyline};
use crate::model::{
    AverageSpeedZoneState, EndsAt, GpsFix, RoadSegment, RoadState, SignFeature, SignKind,
    SignProperties, UpcomingSign, WayDirection,
};
use crate::spatial_index::SpatialRoadGrid;
use crate::speed_rules::{RoadType, SpeedRules, VehicleClass};

#[derive(Debug, Clone)]
struct RoadNodeMeta {
    total_length_m: f64,
    start_key: (i64, i64),
    end_key: (i64, i64),
    /// Các vị trí along_m trên road có nút giao bậc >= 3 (tính cả đầu/cuối nếu bậc >= 3).
    intersection_alongs_m: Vec<f64>,
}

#[derive(Debug, Clone)]
struct SignProjection {
    sign_idx: usize,
    road_idx: usize,
    along_m: f64,
    forward_match: bool,
    backward_match: bool,
}

#[derive(Debug, Clone)]
struct ActiveSignOverride {
    limit_kmh: u16,
    ends_at: EndsAt,
    source_id: String,
}

#[derive(Debug, Clone)]
struct ActiveNoOvertaking {
    ends_at: EndsAt,
}

#[derive(Debug, Clone)]
struct ActiveAvgSectionTracker {
    section_id: String,
    limit_kmh: u16,
    total_length_m: f64,
    entry_timestamp_ms: i64,
    traveled_m: f64,
    last_fix_pos: Option<(f64, f64)>,
}

#[derive(Debug, Clone)]
pub struct MatchStepOutput {
    pub state: RoadState,
    pub upcoming: Vec<UpcomingSign>,
    pub crossed_signs: Vec<(SignFeature, f64)>,
}

#[derive(Debug, Clone)]
pub struct MapConfig {
    pub lookahead_m: f64,
    pub max_snap_distance_m: f64,
    pub max_accuracy_m: f64,
    pub max_gps_gap_ms: i64,
}

impl Default for MapConfig {
    fn default() -> Self {
        Self {
            lookahead_m: 1200.0,
            max_snap_distance_m: 45.0,
            max_accuracy_m: 35.0,
            max_gps_gap_ms: 3_500,
        }
    }
}

fn coord_key(lon: f64, lat: f64) -> (i64, i64) {
    // ~1.1 m grid để nối đầu/cuối way ở giao lộ
    ((lon * 100_000.0).round() as i64, (lat * 100_000.0).round() as i64)
}

#[inline]
fn ways_layer_compatible(a: &RoadSegment, b: &RoadSegment) -> bool {
    a.layer == b.layer || a.highway.ends_with("_link") || b.highway.ends_with("_link")
}

/// Bộ đồ thị đường + chỉ mục không gian SpatialRoadGrid + vị trí biển báo gắn trước vào các đoạn đường.
pub struct RoadNetwork {
    pub roads: Vec<RoadSegment>,
    pub signs: Vec<SignFeature>,
    spatial_grid: SpatialRoadGrid,
    road_meta: Vec<RoadNodeMeta>,
    node_to_roads: HashMap<(i64, i64), Vec<usize>>,
    sign_projections: Vec<SignProjection>,
    road_signs: Vec<Vec<usize>>, // road_idx -> indices into sign_projections
}

impl RoadNetwork {
    pub fn new(roads: Vec<RoadSegment>, signs: Vec<SignFeature>) -> Self {
        let spatial_grid = SpatialRoadGrid::build(&roads);
        let mut way_to_indices: HashMap<i64, Vec<usize>> = HashMap::new();
        let mut vertex_roads: HashMap<(i64, i64), Vec<usize>> = HashMap::new();
        let mut node_to_roads: HashMap<(i64, i64), Vec<usize>> = HashMap::new();
        let mut endpoint_roads: HashMap<(i64, i64), Vec<usize>> = HashMap::new();

        for (idx, road) in roads.iter().enumerate() {
            way_to_indices.entry(road.osm_way).or_default().push(idx);
            if let (Some(first), Some(last)) = (road.coordinates.first(), road.coordinates.last()) {
                let sk = coord_key(first.0, first.1);
                let ek = coord_key(last.0, last.1);
                node_to_roads.entry(sk).or_default().push(idx);
                if ek != sk {
                    node_to_roads.entry(ek).or_default().push(idx);
                }
                endpoint_roads.entry(sk).or_default().push(idx);
                endpoint_roads.entry(ek).or_default().push(idx);
            }
            for &(lon, lat) in &road.coordinates {
                vertex_roads.entry(coord_key(lon, lat)).or_default().push(idx);
            }
        }

        let mut road_meta = Vec::with_capacity(roads.len());
        for (r_idx, road) in roads.iter().enumerate() {
            let total_length_m = polyline_length_m(&road.coordinates);
            let (start_key, end_key) = match (road.coordinates.first(), road.coordinates.last()) {
                (Some(f), Some(l)) => (coord_key(f.0, f.1), coord_key(l.0, l.1)),
                _ => ((0, 0), (0, 0)),
            };
            let mut intersection_alongs_m = Vec::new();
            let mut cum = 0.0_f64;
            for v_idx in 0..road.coordinates.len() {
                if v_idx > 0 {
                    let prev = road.coordinates[v_idx - 1];
                    let curr = road.coordinates[v_idx];
                    cum += haversine_m(prev.1, prev.0, curr.1, curr.0);
                }
                let k = coord_key(road.coordinates[v_idx].0, road.coordinates[v_idx].1);
                let distinct_ways = vertex_roads
                    .get(&k)
                    .map(|idxs| {
                        let mut s = HashSet::new();
                        for &other_idx in idxs {
                            if ways_layer_compatible(&roads[r_idx], &roads[other_idx]) {
                                s.insert(roads[other_idx].osm_way);
                            }
                        }
                        s.len()
                    })
                    .unwrap_or(0);
                let deg = endpoint_roads
                    .get(&k)
                    .map(|idxs| {
                        idxs.iter()
                            .filter(|&&other_idx| ways_layer_compatible(&roads[r_idx], &roads[other_idx]))
                            .count()
                    })
                    .unwrap_or(0);
                // Giao lộ thực sự: >= 3 nhánh cùng tầng gặp nhau tại điểm nút, hoặc đỉnh chung của >= 2 osm_way cùng tầng ở phần giữa đường
                let is_mid_junction = v_idx > 0 && v_idx + 1 < road.coordinates.len() && distinct_ways >= 2;
                let is_end_junction = (v_idx == 0 || v_idx + 1 == road.coordinates.len()) && (deg >= 3 || distinct_ways >= 3);
                if is_mid_junction || is_end_junction {
                    intersection_alongs_m.push(cum);
                }
            }
            road_meta.push(RoadNodeMeta {
                total_length_m,
                start_key,
                end_key,
                intersection_alongs_m,
            });
        }

        // Gắn trước mỗi biển vào đoạn đường sở hữu (hoặc dùng SpatialRoadGrid tìm đường gần nhất trong phạm vi 30 m)
        let mut sign_projections = Vec::new();
        let mut road_signs: Vec<Vec<usize>> = vec![Vec::new(); roads.len()];

        for (s_idx, sign) in signs.iter().enumerate() {
            let candidates: Vec<usize> = match &sign.properties.way {
                Some(wref) => way_to_indices.get(&wref.osm_way).cloned().unwrap_or_default(),
                None => spatial_grid.query_candidates(sign.lon, sign.lat, 40.0),
            };

            let mut best_match: Option<(usize, f64, f64, f64)> = None;
            for r_idx in candidates {
                if let Some(proj) = project_point_on_polyline(sign.lat, sign.lon, &roads[r_idx].coordinates) {
                    if proj.distance_m <= 30.0 {
                        let better = match best_match {
                            None => true,
                            Some((_, d, _, _)) => proj.distance_m < d,
                        };
                        if better {
                            best_match = Some((r_idx, proj.distance_m, proj.along_m, proj.segment_bearing_deg));
                        }
                    }
                }
            }

            if let Some((r_idx, _, along_m, seg_bearing)) = best_match {
                let (fwd, bwd) = match &sign.properties.way {
                    Some(wref) => match wref.direction {
                        WayDirection::Forward => (true, false),
                        WayDirection::Backward => (false, true),
                        WayDirection::Both => (true, true),
                    },
                    None => match sign.properties.bearing {
                        Some(b) => {
                            let tol = sign.properties.bearing_tol.unwrap_or(45) as f64;
                            let rev_seg = (seg_bearing + 180.0) % 360.0;
                            (
                                angle_diff_deg(b as f64, seg_bearing) <= tol,
                                angle_diff_deg(b as f64, rev_seg) <= tol,
                            )
                        }
                        None => (true, true),
                    },
                };
                let sp_idx = sign_projections.len();
                sign_projections.push(SignProjection {
                    sign_idx: s_idx,
                    road_idx: r_idx,
                    along_m,
                    forward_match: fwd,
                    backward_match: bwd,
                });
                road_signs[r_idx].push(sp_idx);
            }
        }

        Self {
            roads,
            signs,
            spatial_grid,
            road_meta,
            node_to_roads,
            sign_projections,
            road_signs,
        }
    }

    pub fn from_geojson_files(roads_path: &Path, signs_path: &Path) -> Result<Self, String> {
        let roads = load_roads_geojson(roads_path)?;
        let signs = load_signs_geojson(signs_path)?;
        Ok(Self::new(roads, signs))
    }

    pub fn from_geojson_strs(roads_json: &str, signs_json: &str) -> Result<Self, String> {
        let roads = load_roads_geojson_str(roads_json)?;
        let signs = load_signs_geojson_str(signs_json)?;
        Ok(Self::new(roads, signs))
    }

    fn connected_downstream(
        &self,
        start_road: usize,
        start_along_m: f64,
        start_forward: bool,
        max_dist_m: f64,
    ) -> Vec<(usize, bool, f64, f64)> {
        // Trả về danh sách (road_idx, travel_forward, entry_along_m, dist_offset_m_before_road)
        let mut results = Vec::new();
        let mut visited: HashSet<(usize, bool)> = HashSet::new();
        let mut queue: VecDeque<(usize, bool, f64, f64)> = VecDeque::new();

        queue.push_back((start_road, start_forward, start_along_m, 0.0));
        visited.insert((start_road, start_forward));

        while let Some((r_idx, fwd, entry_along, base_dist)) = queue.pop_front() {
            results.push((r_idx, fwd, entry_along, base_dist));
            let meta = &self.road_meta[r_idx];
            let rem_on_road = if fwd {
                (meta.total_length_m - entry_along).max(0.0)
            } else {
                entry_along.max(0.0)
            };
            let next_base = base_dist + rem_on_road;
            if next_base >= max_dist_m {
                continue;
            }

            let exit_node = if fwd { meta.end_key } else { meta.start_key };
            let exit_bearing = segment_end_bearing(&self.roads[r_idx].coordinates, fwd);

            if let Some(neighbors) = self.node_to_roads.get(&exit_node) {
                for &nr_idx in neighbors {
                    if nr_idx == r_idx {
                        continue;
                    }
                    let n_meta = &self.road_meta[nr_idx];
                    let n_road = &self.roads[nr_idx];
                    if !ways_layer_compatible(&self.roads[r_idx], n_road) {
                        continue;
                    }
                    // Xác định hướng đi vào nr_idx từ exit_node
                    let candidates: [(bool, f64); 2] = [
                        (true, 0.0),
                        (false, n_meta.total_length_m),
                    ];
                    for (n_fwd, n_entry_along) in candidates {
                        let n_entry_key = if n_fwd { n_meta.start_key } else { n_meta.end_key };
                        if n_entry_key != exit_node {
                            continue;
                        }
                        if n_road.oneway && !n_fwd {
                            continue;
                        }
                        let n_bearing = segment_start_bearing(&n_road.coordinates, n_fwd);
                        // Chỉ đi tiếp theo hành lang cùng hướng (tránh rẽ 90 độ sang đường nhánh không phải tuyến đang chạy)
                        if angle_diff_deg(exit_bearing, n_bearing) <= 65.0 && visited.insert((nr_idx, n_fwd)) {
                            queue.push_back((nr_idx, n_fwd, n_entry_along, next_base));
                        }
                    }
                }
            }
        }
        results
    }
}

fn segment_start_bearing(coords: &[(f64, f64)], forward: bool) -> f64 {
    if coords.len() < 2 {
        return 0.0;
    }
    if forward {
        crate::geo::bearing_deg(coords[0].1, coords[0].0, coords[1].1, coords[1].0)
    } else {
        let n = coords.len();
        crate::geo::bearing_deg(coords[n - 1].1, coords[n - 1].0, coords[n - 2].1, coords[n - 2].0)
    }
}

fn segment_end_bearing(coords: &[(f64, f64)], forward: bool) -> f64 {
    if coords.len() < 2 {
        return 0.0;
    }
    if forward {
        let n = coords.len();
        crate::geo::bearing_deg(coords[n - 2].1, coords[n - 2].0, coords[n - 1].1, coords[n - 1].0)
    } else {
        crate::geo::bearing_deg(coords[1].1, coords[1].0, coords[0].1, coords[0].0)
    }
}

pub struct MapMatcher<N, R>
where
    N: Borrow<RoadNetwork>,
    R: Borrow<SpeedRules>,
{
    network: N,
    rules: R,
    vehicle: VehicleClass,
    config: MapConfig,

    matched_road_idx: Option<usize>,
    travel_forward: bool,
    last_along_m: f64,
    last_heading_deg: f64,
    last_speed_kmh: f64,
    last_timestamp_ms: Option<i64>,

    in_urban: bool,
    no_overtaking: Option<ActiveNoOvertaking>,
    posted_speed: Option<ActiveSignOverride>,
    passed_signs: HashSet<String>,
    current_lane: Option<u8>,
    wet_road: bool,
    active_avg_zone: Option<ActiveAvgSectionTracker>,
}

impl<N, R> MapMatcher<N, R>
where
    N: Borrow<RoadNetwork>,
    R: Borrow<SpeedRules>,
{
    pub fn new(
        network: N,
        rules: R,
        vehicle: VehicleClass,
        config: MapConfig,
        initial_urban: bool,
    ) -> Self {
        Self {
            network,
            rules,
            vehicle,
            config,
            matched_road_idx: None,
            travel_forward: true,
            last_along_m: 0.0,
            last_heading_deg: 0.0,
            last_speed_kmh: 0.0,
            last_timestamp_ms: None,
            in_urban: initial_urban,
            no_overtaking: None,
            posted_speed: None,
            passed_signs: HashSet::new(),
            current_lane: None,
            wet_road: false,
            active_avg_zone: None,
        }
    }

    pub fn set_vehicle(&mut self, vehicle: VehicleClass) {
        self.vehicle = vehicle;
    }

    pub fn set_lane(&mut self, lane: Option<u8>) {
        self.current_lane = lane;
    }

    pub fn set_wet_road(&mut self, wet_road: bool) {
        self.wet_road = wet_road;
    }

    pub fn step(&mut self, fix: GpsFix) -> MatchStepOutput {
        let time_gap_ms = self
            .last_timestamp_ms
            .map(|prev| fix.timestamp_ms.saturating_sub(prev))
            .unwrap_or(0);

        let gps_degraded = fix.accuracy_m > self.config.max_accuracy_m
            || (self.last_timestamp_ms.is_some() && time_gap_ms > self.config.max_gps_gap_ms);

        let prev_road_idx = self.matched_road_idx;
        let prev_along_m = self.last_along_m;
        let prev_forward = self.travel_forward;

        if gps_degraded && prev_road_idx.is_some() {
            // Chế độ suy diễn ngắn (dead-reckoning) trong hầm / GPS nhiễu nặng:
            // giữ nguyên đoạn đường và giới hạn hiện tại, không nhảy sang đường trên mặt đất.
            let r_idx = prev_road_idx.unwrap();
            let dt_s = (time_gap_ms.max(0) as f64) / 1000.0;
            let spd_kmh_est = if fix.speed_kmh > 0.5 {
                fix.speed_kmh
            } else {
                self.last_speed_kmh
            };
            let spd_mps = spd_kmh_est / 3.6;
            let total_length_m = self.network.borrow().road_meta[r_idx].total_length_m;
            if self.travel_forward {
                self.last_along_m = (self.last_along_m + spd_mps * dt_s).min(total_length_m);
            } else {
                self.last_along_m = (self.last_along_m - spd_mps * dt_s).max(0.0);
            }
            if let Some(ref mut zone) = self.active_avg_zone {
                zone.traveled_m += spd_mps * dt_s;
                zone.last_fix_pos = None;
            }
            if self
                .active_avg_zone
                .as_ref()
                .map(|z| z.traveled_m > z.total_length_m + 200.0)
                .unwrap_or(false)
            {
                self.active_avg_zone = None;
            }
            self.last_timestamp_ms = Some(fix.timestamp_ms);
            if fix.speed_kmh > 0.5 {
                self.last_speed_kmh = fix.speed_kmh;
            }
            let upcoming = self.collect_upcoming(
                r_idx,
                self.last_along_m,
                self.travel_forward,
                fix.timestamp_ms,
            );
            let state = self.build_state(Some(r_idx), true, spd_kmh_est, fix.timestamp_ms);
            return MatchStepOutput {
                state,
                upcoming,
                crossed_signs: Vec::new(),
            };
        }

        // Tìm đoạn đường khớp nhất có tính hướng & liên tục
        let best = self.snap_to_road(&fix);
        let mut crossed_signs = Vec::new();

        if let Some((r_idx, fwd, along_m, seg_bearing)) = best {
            self.matched_road_idx = Some(r_idx);
            self.travel_forward = fwd;
            self.last_along_m = along_m;
            self.last_heading_deg = if fix.speed_kmh >= 3.0 {
                fix.heading_deg
            } else {
                seg_bearing
            };
            self.last_speed_kmh = fix.speed_kmh;
            self.last_timestamp_ms = Some(fix.timestamp_ms);

            if let Some(ref mut zone) = self.active_avg_zone {
                let delta_m = if let Some((plat, plon)) = zone.last_fix_pos {
                    haversine_m(plat, plon, fix.lat, fix.lon)
                } else {
                    let dt_s = (time_gap_ms.max(0) as f64) / 1000.0;
                    (fix.speed_kmh.max(0.0) / 3.6) * dt_s
                };
                zone.traveled_m += delta_m;
                zone.last_fix_pos = Some((fix.lat, fix.lon));
            }

            // Kiểm tra có đi qua nút giao bậc >= 3 kể từ bước trước không -> hết hiệu lực NextIntersection
            if let Some(pr_idx) = prev_road_idx {
                if self.crossed_intersection(pr_idx, prev_along_m, prev_forward, r_idx, along_m, fwd) {
                    if let Some(ps) = &self.posted_speed {
                        if ps.ends_at == EndsAt::NextIntersection {
                            self.posted_speed = None;
                        }
                    }
                    if let Some(no_ovt) = &self.no_overtaking {
                        if no_ovt.ends_at == EndsAt::NextIntersection {
                            self.no_overtaking = None;
                        }
                    }
                }
            }

            // Kiểm tra các biển vừa đi qua trên đoạn đường
            crossed_signs = self.detect_crossed_signs(
                r_idx,
                prev_road_idx,
                prev_along_m,
                along_m,
                fwd,
                fix.timestamp_ms,
            );
            for (sf, _) in &crossed_signs {
                self.apply_crossed_sign(sf, r_idx, &fix);
            }

            if self
                .active_avg_zone
                .as_ref()
                .map(|z| z.traveled_m > z.total_length_m + 200.0)
                .unwrap_or(false)
            {
                self.active_avg_zone = None;
            }

            let upcoming = self.collect_upcoming(r_idx, along_m, fwd, fix.timestamp_ms);
            let state = self.build_state(Some(r_idx), gps_degraded, fix.speed_kmh, fix.timestamp_ms);
            MatchStepOutput {
                state,
                upcoming,
                crossed_signs,
            }
        } else {
            if let Some(ref mut zone) = self.active_avg_zone {
                let delta_m = if let Some((plat, plon)) = zone.last_fix_pos {
                    haversine_m(plat, plon, fix.lat, fix.lon)
                } else {
                    let dt_s = (time_gap_ms.max(0) as f64) / 1000.0;
                    (fix.speed_kmh.max(0.0) / 3.6) * dt_s
                };
                zone.traveled_m += delta_m;
                zone.last_fix_pos = Some((fix.lat, fix.lon));
            }
            if self
                .active_avg_zone
                .as_ref()
                .map(|z| z.traveled_m > z.total_length_m + 200.0)
                .unwrap_or(false)
            {
                self.active_avg_zone = None;
            }
            self.last_timestamp_ms = Some(fix.timestamp_ms);
            let state = self.build_state(
                self.matched_road_idx,
                gps_degraded,
                fix.speed_kmh,
                fix.timestamp_ms,
            );
            MatchStepOutput {
                state,
                upcoming: Vec::new(),
                crossed_signs,
            }
        }
    }

    fn snap_to_road(&self, fix: &GpsFix) -> Option<(usize, bool, f64, f64)> {
        let network = self.network.borrow();
        let mut best_score = f64::INFINITY;
        let mut best: Option<(usize, bool, f64, f64)> = None;

        let prev_neighbors: HashSet<usize> = match self.matched_road_idx {
            Some(pr) => {
                let prev_road = &network.roads[pr];
                let meta = &network.road_meta[pr];
                let mut s = HashSet::new();
                s.insert(pr);
                if let Some(list) = network.node_to_roads.get(&meta.start_key) {
                    for &nr_idx in list {
                        if ways_layer_compatible(prev_road, &network.roads[nr_idx]) {
                            s.insert(nr_idx);
                        }
                    }
                }
                if let Some(list) = network.node_to_roads.get(&meta.end_key) {
                    for &nr_idx in list {
                        if ways_layer_compatible(prev_road, &network.roads[nr_idx]) {
                            s.insert(nr_idx);
                        }
                    }
                }
                s
            }
            None => HashSet::new(),
        };

        let candidates = network
            .spatial_grid
            .query_candidates(fix.lon, fix.lat, self.config.max_snap_distance_m + 15.0);

        for r_idx in candidates {
            let road = &network.roads[r_idx];
            let Some(proj) = project_point_on_polyline(fix.lat, fix.lon, &road.coordinates) else {
                continue;
            };
            if proj.distance_m > self.config.max_snap_distance_m {
                continue;
            }

            let fwd_diff = angle_diff_deg(fix.heading_deg, proj.segment_bearing_deg);
            let bwd_bearing = (proj.segment_bearing_deg + 180.0) % 360.0;
            let bwd_diff = angle_diff_deg(fix.heading_deg, bwd_bearing);

            let (travel_forward, heading_diff, travel_bearing) = if road.oneway {
                // Cấm bám vào chiều ngược lại của đường một chiều / cao tốc
                if fwd_diff > 75.0 {
                    continue;
                }
                (true, fwd_diff, proj.segment_bearing_deg)
            } else if fwd_diff <= bwd_diff {
                (true, fwd_diff, proj.segment_bearing_deg)
            } else {
                (false, bwd_diff, bwd_bearing)
            };

            if heading_diff > 85.0 {
                continue;
            }

            let mut score = proj.distance_m + heading_diff * 0.35;
            if let Some(pr_idx) = self.matched_road_idx {
                let prev_road = &network.roads[pr_idx];
                if r_idx == pr_idx {
                    score -= 16.0;
                } else if prev_neighbors.contains(&r_idx) {
                    score -= 12.0;
                } else {
                    if road.layer != prev_road.layer
                        || road.bridge != prev_road.bridge
                        || road.tunnel != prev_road.tunnel
                    {
                        score += 45.0;
                    }
                    let prev_elevated_fast = (prev_road.layer > 0 || prev_road.bridge)
                        && (prev_road.highway == "motorway" || prev_road.highway == "trunk");
                    let curr_ground_slow = road.layer == 0
                        && !road.bridge
                        && matches!(
                            road.highway.as_str(),
                            "primary" | "secondary" | "tertiary" | "residential"
                        );
                    if prev_elevated_fast && curr_ground_slow && fix.speed_kmh >= 55.0 {
                        score += 25.0;
                    }

                    let prev_ground_slow = prev_road.layer == 0 && !prev_road.bridge;
                    let curr_elevated_fast = (road.layer > 0 || road.bridge)
                        && (road.highway == "motorway" || road.highway == "trunk");
                    if prev_ground_slow && curr_elevated_fast && fix.speed_kmh <= 35.0 {
                        score += 25.0;
                    }
                }
            } else if (road.layer > 0 || road.bridge)
                && (road.highway == "motorway" || road.highway == "trunk")
                && fix.speed_kmh >= 65.0
            {
                score -= 6.0;
            }

            if score < best_score {
                best_score = score;
                best = Some((r_idx, travel_forward, proj.along_m, travel_bearing));
            }
        }
        best
    }

    fn crossed_intersection(
        &self,
        prev_idx: usize,
        prev_along: f64,
        _prev_fwd: bool,
        curr_idx: usize,
        curr_along: f64,
        curr_fwd: bool,
    ) -> bool {
        let network = self.network.borrow();
        if prev_idx != curr_idx {
            let prev_road = &network.roads[prev_idx];
            let meta_prev = &network.road_meta[prev_idx];
            let junction_key = if _prev_fwd {
                meta_prev.end_key
            } else {
                meta_prev.start_key
            };
            if let Some(list) = network.node_to_roads.get(&junction_key) {
                let compat_count = list
                    .iter()
                    .filter(|&&i| ways_layer_compatible(prev_road, &network.roads[i]))
                    .count();
                let distinct_ways: HashSet<i64> = list
                    .iter()
                    .filter(|&&i| ways_layer_compatible(prev_road, &network.roads[i]))
                    .map(|&i| network.roads[i].osm_way)
                    .collect();
                if compat_count >= 3 || distinct_ways.len() >= 3 {
                    return true;
                }
            }
        } else {
            let meta = &network.road_meta[curr_idx];
            let lo = prev_along.min(curr_along);
            let hi = prev_along.max(curr_along);
            for &j_along in &meta.intersection_alongs_m {
                if j_along > lo + 0.5 && j_along <= hi + 0.5 {
                    let _ = curr_fwd;
                    return true;
                }
            }
        }
        false
    }

    fn sign_matches_direction_with(
        network: &RoadNetwork,
        vehicle: VehicleClass,
        current_lane: Option<u8>,
        timestamp_ms: i64,
        last_heading_deg: f64,
        sp: &SignProjection,
        road_idx: usize,
        travel_forward: bool,
    ) -> bool {
        if sp.road_idx != road_idx {
            return false;
        }
        if travel_forward && !sp.forward_match {
            return false;
        }
        if !travel_forward && !sp.backward_match {
            return false;
        }
        let sf = &network.signs[sp.sign_idx];
        if !sf.applies_to_vehicle(vehicle)
            || !sf.applies_to_lane(current_lane)
            || !sf.applies_to_time(timestamp_ms)
        {
            return false;
        }
        if let Some(b) = sf.properties.bearing {
            let tol = sf.properties.bearing_tol.unwrap_or(45) as f64;
            let road_bearing = segment_start_bearing(&network.roads[road_idx].coordinates, travel_forward);
            let ref_heading = if (b as f64 - road_bearing).abs() <= 360.0 {
                // Kiểm tra theo hướng di chuyển của đoạn đường thay vì nhiễu GPS tạm thời
                if angle_diff_deg(last_heading_deg, road_bearing) <= 45.0 {
                    road_bearing
                } else {
                    last_heading_deg
                }
            } else {
                last_heading_deg
            };
            if angle_diff_deg(b as f64, ref_heading) > tol {
                return false;
            }
        }
        true
    }

    fn detect_crossed_signs(
        &mut self,
        curr_idx: usize,
        prev_idx: Option<usize>,
        prev_along: f64,
        curr_along: f64,
        curr_fwd: bool,
        timestamp_ms: i64,
    ) -> Vec<(SignFeature, f64)> {
        let mut out = Vec::new();
        let network = self.network.borrow();
        for &sp_idx in &network.road_signs[curr_idx] {
            let sp = &network.sign_projections[sp_idx];
            if !Self::sign_matches_direction_with(
                network,
                self.vehicle,
                self.current_lane,
                timestamp_ms,
                self.last_heading_deg,
                sp,
                curr_idx,
                curr_fwd,
            ) {
                continue;
            }
            let sf = &network.signs[sp.sign_idx];
            if self.passed_signs.contains(&sf.id) {
                continue;
            }
            let passed = if Some(curr_idx) == prev_idx {
                if curr_fwd {
                    sp.along_m >= prev_along - 2.0 && sp.along_m <= curr_along + 2.0
                } else {
                    sp.along_m <= prev_along + 2.0 && sp.along_m >= curr_along - 2.0
                }
            } else if curr_fwd {
                sp.along_m <= curr_along + 2.0
            } else {
                sp.along_m >= curr_along - 2.0
            };

            if passed {
                self.passed_signs.insert(sf.id.clone());
                out.push((sf.clone(), 0.0));
            }
        }
        out
    }

    fn current_road_limit(&self, road_idx: usize) -> Option<u16> {
        let network = self.network.borrow();
        let rules = self.rules.borrow();
        let road = &network.roads[road_idx];
        let road_type =
            RoadType::from_osm(&road.highway, road.oneway, road.lanes, road.is_dual_carriageway);
        let default_limit = rules.default_speed(self.vehicle, self.in_urban, road_type);
        self.posted_speed
            .as_ref()
            .map(|p| p.limit_kmh)
            .or_else(|| road.effective_maxspeed(self.travel_forward, self.current_lane))
            .or_else(|| default_limit.map(|d| d.max_kmh))
    }

    fn apply_crossed_sign(&mut self, sf: &SignFeature, curr_road_idx: usize, fix: &GpsFix) {
        match sf.properties.kind {
            SignKind::UrbanStart => {
                self.in_urban = true;
            }
            SignKind::UrbanEnd => {
                self.in_urban = false;
                if let Some(ps) = &self.posted_speed {
                    if ps.source_id.contains("P.127a") {
                        self.posted_speed = None;
                    }
                }
            }
            SignKind::SpeedLimit => {
                if let Some(v) = sf.properties.value {
                    self.posted_speed = Some(ActiveSignOverride {
                        limit_kmh: v.round() as u16,
                        ends_at: sf.properties.ends_at.unwrap_or(EndsAt::NextIntersection),
                        source_id: sf
                            .properties
                            .qcvn_code
                            .clone()
                            .unwrap_or_else(|| sf.id.clone()),
                    });
                }
            }
            SignKind::SpeedLimitEnd => {
                self.posted_speed = None;
            }
            SignKind::NoOvertaking => {
                self.no_overtaking = Some(ActiveNoOvertaking {
                    ends_at: sf.properties.ends_at.unwrap_or(EndsAt::NextIntersection),
                });
            }
            SignKind::NoOvertakingEnd => {
                self.no_overtaking = None;
            }
            SignKind::RestrictionEndAll => {
                self.posted_speed = None;
                self.no_overtaking = None;
            }
            SignKind::AverageSpeedCamera => {
                if let Some(sec) = &sf.properties.section {
                    match sec.role.as_str() {
                        "start" => {
                            let limit_kmh = sf
                                .properties
                                .value
                                .map(|v| v.round() as u16)
                                .or_else(|| self.current_road_limit(curr_road_idx))
                                .unwrap_or(80);
                            self.active_avg_zone = Some(ActiveAvgSectionTracker {
                                section_id: sec.section_id.clone(),
                                limit_kmh,
                                total_length_m: sec.length_m.unwrap_or(2000.0).max(1.0),
                                entry_timestamp_ms: fix.timestamp_ms,
                                traveled_m: 0.0,
                                last_fix_pos: Some((fix.lat, fix.lon)),
                            });
                        }
                        "end" => {
                            let matches_id = self
                                .active_avg_zone
                                .as_ref()
                                .map(|z| {
                                    z.section_id == sec.section_id
                                        || sec.pair_id.as_deref() == Some(z.section_id.as_str())
                                })
                                .unwrap_or(false);
                            if matches_id || self.active_avg_zone.is_some() {
                                self.active_avg_zone = None;
                            }
                        }
                        _ => {}
                    }
                }
            }
            _ => {}
        }
    }

    fn collect_upcoming(
        &self,
        start_road: usize,
        along_m: f64,
        travel_forward: bool,
        timestamp_ms: i64,
    ) -> Vec<UpcomingSign> {
        let network = self.network.borrow();
        let corridor = network.connected_downstream(
            start_road,
            along_m,
            travel_forward,
            self.config.lookahead_m,
        );
        let mut upcoming = Vec::new();
        let mut seen = HashSet::new();

        for (r_idx, fwd, entry_along_m, base_offset_m) in corridor {
            for &sp_idx in &network.road_signs[r_idx] {
                let sp = &network.sign_projections[sp_idx];
                if !Self::sign_matches_direction_with(
                    network,
                    self.vehicle,
                    self.current_lane,
                    timestamp_ms,
                    self.last_heading_deg,
                    sp,
                    r_idx,
                    fwd,
                ) {
                    continue;
                }
                let sf = &network.signs[sp.sign_idx];
                if self.passed_signs.contains(&sf.id) || !seen.insert(sf.id.clone()) {
                    continue;
                }
                let delta_m = if fwd {
                    sp.along_m - entry_along_m
                } else {
                    entry_along_m - sp.along_m
                };
                if delta_m <= 1.0 {
                    continue;
                }
                let dist_m = base_offset_m + delta_m;
                if dist_m <= self.config.lookahead_m {
                    upcoming.push(UpcomingSign {
                        id: sf.id.clone(),
                        kind: sf.properties.kind,
                        qcvn_code: sf.properties.qcvn_code.clone(),
                        distance_m: dist_m.round() as u16,
                        value: sf.properties.value,
                    });
                }
            }
        }
        upcoming.sort_by_key(|u| (u.distance_m, u.id.clone()));
        upcoming
    }

    fn build_avg_zone_state(&self, speed_kmh: f64, timestamp_ms: i64) -> Option<AverageSpeedZoneState> {
        let z = self.active_avg_zone.as_ref()?;
        let elapsed_s_f = ((timestamp_ms - z.entry_timestamp_ms).max(0) as f64) / 1000.0;
        let clamped_traveled = z.traveled_m.min(z.total_length_m);
        let remaining_m_f = (z.total_length_m - clamped_traveled).max(0.0);
        let current_avg_f = if elapsed_s_f >= 1.0 && clamped_traveled > 1.0 {
            (clamped_traveled / elapsed_s_f) * 3.6
        } else {
            speed_kmh.max(0.0)
        };
        let min_total_time_s = z.total_length_m / ((z.limit_kmh.max(1) as f64) / 3.6);
        let time_left_s = min_total_time_s - elapsed_s_f;
        let recommended_kmh = if remaining_m_f <= 1.0 {
            z.limit_kmh
        } else if time_left_s <= 1.0 {
            0
        } else {
            ((remaining_m_f / time_left_s) * 3.6)
                .floor()
                .clamp(0.0, z.limit_kmh as f64) as u16
        };
        let is_over_limit = elapsed_s_f >= 3.0 && current_avg_f > (z.limit_kmh as f64 + 1.0);

        Some(AverageSpeedZoneState {
            section_id: z.section_id.clone(),
            limit_kmh: z.limit_kmh,
            total_length_m: z.total_length_m.round() as u32,
            traveled_m: clamped_traveled.round() as u32,
            remaining_m: remaining_m_f.round() as u32,
            elapsed_s: elapsed_s_f.round() as u32,
            current_avg_kmh: current_avg_f.round().clamp(0.0, 250.0) as u16,
            recommended_kmh,
            is_over_limit,
        })
    }

    fn build_state(
        &self,
        road_idx: Option<usize>,
        gps_degraded: bool,
        speed_kmh: f64,
        timestamp_ms: i64,
    ) -> RoadState {
        let rules = self.rules.borrow();
        let spd_rounded = speed_kmh.round().max(0.0) as u16;
        let safe_distance_m = rules.safe_distance_with_weather_m(spd_rounded, self.wet_road);
        let average_speed_zone = self.build_avg_zone_state(speed_kmh, timestamp_ms);

        let Some(r_idx) = road_idx else {
            return RoadState {
                matched_way: None,
                travel_forward: self.travel_forward,
                speed_limit_kmh: None,
                min_speed_kmh: None,
                in_urban: self.in_urban,
                no_overtaking: self.no_overtaking.is_some(),
                gps_degraded,
                safe_distance_m,
                wet_road: self.wet_road,
                current_lane: self.current_lane,
                road_layer: 0,
                on_elevated_way: false,
                average_speed_zone,
            };
        };

        let network = self.network.borrow();
        let road = &network.roads[r_idx];
        let road_type = RoadType::from_osm(&road.highway, road.oneway, road.lanes, road.is_dual_carriageway);
        let default_limit = rules.default_speed(self.vehicle, self.in_urban, road_type);

        let speed_limit_kmh = self
            .posted_speed
            .as_ref()
            .map(|p| p.limit_kmh)
            .or_else(|| road.effective_maxspeed(self.travel_forward, self.current_lane))
            .or_else(|| default_limit.map(|d| d.max_kmh));

        let no_overtaking = self.no_overtaking.is_some()
            || matches!(road.overtaking.as_deref(), Some("no"));

        RoadState {
            matched_way: Some(road.osm_way),
            travel_forward: self.travel_forward,
            speed_limit_kmh,
            min_speed_kmh: default_limit.and_then(|d| d.min_kmh),
            in_urban: self.in_urban,
            no_overtaking,
            gps_degraded,
            safe_distance_m,
            wet_road: self.wet_road,
            current_lane: self.current_lane,
            road_layer: road.layer,
            on_elevated_way: road.bridge || road.layer > 0,
            average_speed_zone,
        }
    }
}

#[derive(Debug, Deserialize)]
struct GeoJsonCollection<T> {
    features: Vec<T>,
}

#[derive(Debug, Deserialize)]
struct RawPointGeom {
    coordinates: [f64; 2],
}

#[derive(Debug, Deserialize)]
struct RawSignFeature {
    geometry: RawPointGeom,
    properties: SignProperties,
}

#[derive(Debug, Deserialize)]
struct RawLineGeom {
    coordinates: Vec<[f64; 2]>,
}

fn deserialize_layer<'de, D>(deserializer: D) -> Result<i8, D::Error>
where
    D: serde::Deserializer<'de>,
{
    let val = Option::<serde_json::Value>::deserialize(deserializer)?;
    Ok(match val {
        Some(serde_json::Value::Number(n)) => n.as_i64().unwrap_or(0).clamp(-5, 5) as i8,
        Some(serde_json::Value::String(s)) => s.trim().parse::<i8>().unwrap_or(0).clamp(-5, 5),
        _ => 0,
    })
}

fn deserialize_osm_bool<'de, D>(deserializer: D) -> Result<bool, D::Error>
where
    D: serde::Deserializer<'de>,
{
    let val = Option::<serde_json::Value>::deserialize(deserializer)?;
    Ok(match val {
        Some(serde_json::Value::Bool(b)) => b,
        Some(serde_json::Value::String(s)) => {
            !matches!(s.trim().to_ascii_lowercase().as_str(), "" | "no" | "false" | "0")
        }
        Some(serde_json::Value::Number(n)) => n.as_i64().unwrap_or(0) != 0,
        _ => false,
    })
}

#[derive(Debug, Deserialize)]
struct RawRoadProps {
    osm_way: i64,
    highway: String,
    #[serde(default)]
    oneway: bool,
    #[serde(default)]
    lanes: Option<u8>,
    #[serde(default)]
    is_dual_carriageway: bool,
    #[serde(default, deserialize_with = "deserialize_layer")]
    layer: i8,
    #[serde(default, deserialize_with = "deserialize_osm_bool")]
    bridge: bool,
    #[serde(default, deserialize_with = "deserialize_osm_bool")]
    tunnel: bool,
    #[serde(default)]
    maxspeed: Option<u16>,
    #[serde(default)]
    maxspeed_forward: Option<u16>,
    #[serde(default)]
    maxspeed_backward: Option<u16>,
    #[serde(default)]
    maxspeed_lanes: Option<Vec<Option<u16>>>,
    #[serde(default)]
    maxspeed_lanes_forward: Option<Vec<Option<u16>>>,
    #[serde(default)]
    maxspeed_lanes_backward: Option<Vec<Option<u16>>>,
    #[serde(default)]
    overtaking: Option<String>,
    #[serde(default)]
    name: Option<String>,
    #[serde(default, rename = "ref")]
    ref_code: Option<String>,
}

#[derive(Debug, Deserialize)]
struct RawRoadFeature {
    geometry: RawLineGeom,
    properties: RawRoadProps,
}

fn read_json_or_gz(path: &Path) -> Result<String, String> {
    let bytes = std::fs::read(path).map_err(|e| format!("Lỗi đọc {}: {e}", path.display()))?;
    if path.extension().and_then(|s| s.to_str()) == Some("gz") {
        let mut decoder = GzDecoder::new(bytes.as_slice());
        let mut s = String::new();
        decoder
            .read_to_string(&mut s)
            .map_err(|e| format!("Lỗi giải nén {}: {e}", path.display()))?;
        Ok(s)
    } else {
        String::from_utf8(bytes).map_err(|e| format!("Lỗi UTF-8 {}: {e}", path.display()))
    }
}

pub fn load_signs_geojson_str(content: &str) -> Result<Vec<SignFeature>, String> {
    let fc: GeoJsonCollection<RawSignFeature> =
        serde_json::from_str(content).map_err(|e| format!("Lỗi parse signs JSON: {e}"))?;
    Ok(fc
        .features
        .into_iter()
        .map(|raw| SignFeature {
            id: raw.properties.id.clone(),
            lon: raw.geometry.coordinates[0],
            lat: raw.geometry.coordinates[1],
            properties: raw.properties,
        })
        .collect())
}

pub fn load_signs_geojson(path: &Path) -> Result<Vec<SignFeature>, String> {
    let content = read_json_or_gz(path)?;
    load_signs_geojson_str(&content).map_err(|e| format!("{} ({e})", path.display()))
}

pub fn load_roads_geojson_str(content: &str) -> Result<Vec<RoadSegment>, String> {
    let fc: GeoJsonCollection<RawRoadFeature> =
        serde_json::from_str(content).map_err(|e| format!("Lỗi parse roads JSON: {e}"))?;
    Ok(fc
        .features
        .into_iter()
        .map(|raw| RoadSegment {
            osm_way: raw.properties.osm_way,
            highway: raw.properties.highway,
            oneway: raw.properties.oneway,
            lanes: raw.properties.lanes,
            is_dual_carriageway: raw.properties.is_dual_carriageway,
            layer: raw.properties.layer,
            bridge: raw.properties.bridge,
            tunnel: raw.properties.tunnel,
            maxspeed: raw.properties.maxspeed,
            maxspeed_forward: raw.properties.maxspeed_forward,
            maxspeed_backward: raw.properties.maxspeed_backward,
            maxspeed_lanes: raw.properties.maxspeed_lanes,
            maxspeed_lanes_forward: raw.properties.maxspeed_lanes_forward,
            maxspeed_lanes_backward: raw.properties.maxspeed_lanes_backward,
            overtaking: raw.properties.overtaking,
            name: raw.properties.name,
            ref_code: raw.properties.ref_code,
            coordinates: raw
                .geometry
                .coordinates
                .into_iter()
                .map(|c| (c[0], c[1]))
                .collect(),
        })
        .collect())
}

pub fn load_roads_geojson(path: &Path) -> Result<Vec<RoadSegment>, String> {
    let content = read_json_or_gz(path)?;
    load_roads_geojson_str(&content).map_err(|e| format!("{} ({e})", path.display()))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_elevated_anti_jump_and_per_lane_speed_limits() {
        let roads_json = r#"{
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "geometry": {"type": "LineString", "coordinates": [[105.7850, 21.0000], [105.7850, 21.0150]]},
                    "properties": {
                        "osm_way": 801,
                        "highway": "trunk",
                        "oneway": true,
                        "lanes": 3,
                        "is_dual_carriageway": true,
                        "layer": 1,
                        "bridge": true,
                        "maxspeed": 80,
                        "maxspeed_lanes": [80, 80, 60]
                    }
                },
                {
                    "type": "Feature",
                    "geometry": {"type": "LineString", "coordinates": [[105.78495, 21.0000], [105.78495, 21.0150]]},
                    "properties": {
                        "osm_way": 802,
                        "highway": "primary",
                        "oneway": true,
                        "lanes": 3,
                        "is_dual_carriageway": true,
                        "layer": 0,
                        "bridge": false,
                        "maxspeed": 50
                    }
                }
            ]
        }"#;
        let signs_json = r#"{"type": "FeatureCollection", "features": []}"#;
        let network = RoadNetwork::from_geojson_strs(roads_json, signs_json).unwrap();
        let rules = SpeedRules::embedded().unwrap();
        let mut matcher = MapMatcher::new(&network, &rules, VehicleClass::CarLight, MapConfig::default(), false);
        matcher.set_lane(Some(1));

        // Điểm đầu tiên trên đường trên cao ở 76 km/h
        let step1 = matcher.step(GpsFix {
            timestamp_ms: 1000,
            lat: 21.0010,
            lon: 105.7850,
            speed_kmh: 76.0,
            heading_deg: 0.0,
            accuracy_m: 5.0,
        });
        assert_eq!(step1.state.matched_way, Some(801));
        assert_eq!(step1.state.road_layer, 1);
        assert!(step1.state.on_elevated_way);
        assert_eq!(step1.state.speed_limit_kmh, Some(80));

        // Nhiễu trôi ngang sang tọa độ đường tầng trệt (lon 105.78495) -> HMM giữ trên cầu vượt
        let step2 = matcher.step(GpsFix {
            timestamp_ms: 3000,
            lat: 21.0020,
            lon: 105.78495,
            speed_kmh: 76.0,
            heading_deg: 0.0,
            accuracy_m: 6.0,
        });
        assert_eq!(step2.state.matched_way, Some(801));
        assert_eq!(step2.state.speed_limit_kmh, Some(80));

        // Chuyển sang làn 3 -> giới hạn tốc độ giảm xuống 60 km/h theo maxspeed_lanes[2]
        matcher.set_lane(Some(3));
        let step3 = matcher.step(GpsFix {
            timestamp_ms: 5000,
            lat: 21.0030,
            lon: 105.7850,
            speed_kmh: 62.0,
            heading_deg: 0.0,
            accuracy_m: 5.0,
        });
        assert_eq!(step3.state.matched_way, Some(801));
        assert_eq!(step3.state.speed_limit_kmh, Some(60));
    }
}
