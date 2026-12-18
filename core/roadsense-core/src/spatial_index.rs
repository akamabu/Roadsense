use std::collections::HashMap;

use crate::model::RoadSegment;

const DEFAULT_CELL_DEG: f64 = 0.002; // ~220 m mỗi ô lưới

#[derive(Debug, Clone, Copy)]
struct RoadBBox {
    min_lon: f64,
    min_lat: f64,
    max_lon: f64,
    max_lat: f64,
}

impl RoadBBox {
    fn from_coords(coords: &[(f64, f64)]) -> Option<Self> {
        let &(first_lon, first_lat) = coords.first()?;
        let mut bbox = Self {
            min_lon: first_lon,
            min_lat: first_lat,
            max_lon: first_lon,
            max_lat: first_lat,
        };
        for &(lon, lat) in &coords[1..] {
            bbox.min_lon = bbox.min_lon.min(lon);
            bbox.min_lat = bbox.min_lat.min(lat);
            bbox.max_lon = bbox.max_lon.max(lon);
            bbox.max_lat = bbox.max_lat.max(lat);
        }
        Some(bbox)
    }

    #[inline]
    fn intersects(&self, min_lon: f64, min_lat: f64, max_lon: f64, max_lat: f64) -> bool {
        self.max_lon >= min_lon
            && self.min_lon <= max_lon
            && self.max_lat >= min_lat
            && self.min_lat <= max_lat
    }
}

/// Chỉ mục không gian dạng lưới ô vuông (Uniform Grid + AABB) giúp truy vấn ứng viên map matching < 1 ms
/// ngay cả trên mạng lưới đường thành phố hàng chục nghìn đoạn `osm_way`.
#[derive(Debug, Clone)]
pub struct SpatialRoadGrid {
    cell_deg: f64,
    bboxes: Vec<RoadBBox>,
    cells: HashMap<(i32, i32), Vec<usize>>,
}

impl SpatialRoadGrid {
    pub fn build(roads: &[RoadSegment]) -> Self {
        let cell_deg = DEFAULT_CELL_DEG;
        let mut bboxes = Vec::with_capacity(roads.len());
        let mut cells: HashMap<(i32, i32), Vec<usize>> = HashMap::with_capacity(roads.len().saturating_mul(2));

        for (r_idx, road) in roads.iter().enumerate() {
            let bbox = RoadBBox::from_coords(&road.coordinates).unwrap_or(RoadBBox {
                min_lon: 0.0,
                min_lat: 0.0,
                max_lon: -1.0,
                max_lat: -1.0,
            });
            bboxes.push(bbox);
            if road.coordinates.is_empty() {
                continue;
            }

            if road.coordinates.len() == 1 {
                let (lon, lat) = road.coordinates[0];
                let key = Self::cell_coords(lon, lat, cell_deg);
                Self::push_unique(&mut cells, key, r_idx);
                continue;
            }

            for seg in road.coordinates.windows(2) {
                let (x0, y0) = seg[0];
                let (x1, y1) = seg[1];
                let span = (x1 - x0).abs().max((y1 - y0).abs());
                let steps = ((span / (cell_deg * 0.45)).ceil() as usize).clamp(1, 4096);
                for s in 0..=steps {
                    let t = (s as f64) / (steps as f64);
                    let lon = x0 + (x1 - x0) * t;
                    let lat = y0 + (y1 - y0) * t;
                    let key = Self::cell_coords(lon, lat, cell_deg);
                    Self::push_unique(&mut cells, key, r_idx);
                }
            }
        }

        Self {
            cell_deg,
            bboxes,
            cells,
        }
    }

    #[inline]
    fn cell_coords(lon: f64, lat: f64, cell_deg: f64) -> (i32, i32) {
        (
            (lon / cell_deg).floor() as i32,
            (lat / cell_deg).floor() as i32,
        )
    }

    #[inline]
    fn push_unique(cells: &mut HashMap<(i32, i32), Vec<usize>>, key: (i32, i32), r_idx: usize) {
        let bucket = cells.entry(key).or_default();
        if bucket.last().copied() != Some(r_idx) {
            bucket.push(r_idx);
        }
    }

    /// Trả về danh sách chỉ số đoạn đường có AABB giao với vùng tìm kiếm `(lon, lat) ± radius_m`.
    pub fn query_candidates(&self, lon: f64, lat: f64, radius_m: f64) -> Vec<usize> {
        let r_m = radius_m.max(1.0);
        let d_lat = (r_m / 111_000.0) + 0.0002;
        let cos_lat = lat.to_radians().cos().abs().max(0.2);
        let d_lon = (r_m / (111_000.0 * cos_lat)) + 0.0002;

        let min_lon = lon - d_lon;
        let max_lon = lon + d_lon;
        let min_lat = lat - d_lat;
        let max_lat = lat + d_lat;

        let (cx0, cy0) = Self::cell_coords(min_lon, min_lat, self.cell_deg);
        let (cx1, cy1) = Self::cell_coords(max_lon, max_lat, self.cell_deg);

        let mut candidates = Vec::with_capacity(24);
        for cx in cx0..=cx1 {
            for cy in cy0..=cy1 {
                if let Some(bucket) = self.cells.get(&(cx, cy)) {
                    for &r_idx in bucket {
                        if self.bboxes[r_idx].intersects(min_lon, min_lat, max_lon, max_lat) {
                            candidates.push(r_idx);
                        }
                    }
                }
            }
        }
        candidates.sort_unstable();
        candidates.dedup();
        candidates
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{AlertConfig, GpsFix, MapConfig, RoadNetwork, RoadSenseEngine, SpeedRules, VehicleClass};
    use std::time::Instant;

    #[test]
    fn test_spatial_grid_finds_mid_segment_and_excludes_far_roads() {
        let long_diag = RoadSegment {
            osm_way: 10,
            highway: "primary".into(),
            oneway: true,
            coordinates: vec![(106.6000, 10.7000), (106.6200, 10.7200)],
            ..RoadSegment::default()
        };
        let far_road = RoadSegment {
            osm_way: 20,
            highway: "secondary".into(),
            coordinates: vec![(105.8000, 21.0000), (105.8050, 21.0050)],
            ..RoadSegment::default()
        };
        let grid = SpatialRoadGrid::build(&[long_diag, far_road]);
        let hits = grid.query_candidates(106.6100, 10.7100, 60.0);
        assert_eq!(hits, vec![0]);
    }

    #[test]
    fn test_spatial_index_large_city_performance() {
        let mut roads = Vec::with_capacity(10_000);
        for gx in 0..100 {
            for gy in 0..100 {
                let lon = 106.6000 + (gx as f64) * 0.0010;
                let lat0 = 10.7000 + (gy as f64) * 0.0010;
                let lat1 = lat0 + 0.0009;
                roads.push(RoadSegment {
                    osm_way: (gx * 100 + gy + 1) as i64,
                    highway: if gx == 50 { "trunk".into() } else { "secondary".into() },
                    oneway: gx == 50,
                    lanes: Some(2),
                    is_dual_carriageway: gx == 50,
                    maxspeed: Some(if gx == 50 { 80 } else { 50 }),
                    coordinates: vec![(lon, lat0), (lon, lat1)],
                    ..RoadSegment::default()
                });
            }
        }
        assert_eq!(roads.len(), 10_000);

        let rules = SpeedRules::embedded().unwrap();
        let network = RoadNetwork::new(roads, Vec::new());
        let mut engine = RoadSenseEngine::new(
            &network,
            &rules,
            VehicleClass::CarLight,
            MapConfig::default(),
            AlertConfig::default(),
            false,
        );

        let n = 500;
        let t0 = Instant::now();
        for i in 0..n {
            let step_lat = 10.7500 + (i as f64) * 0.00001;
            let res = engine.process_fix(GpsFix {
                timestamp_ms: (i as i64) * 1000,
                lat: step_lat,
                lon: 106.6500, // gx = 50 -> trunk 80 km/h
                speed_kmh: 72.0,
                heading_deg: 0.0,
                accuracy_m: 5.0,
            });
            assert_eq!(res.state.speed_limit_kmh, Some(80));
        }
        let per_fix_us = t0.elapsed().as_secs_f64() * 1_000_000.0 / (n as f64);
        println!("SpatialRoadGrid 10k-way city latency: {per_fix_us:.2} us/fix");
        assert!(
            per_fix_us < 1_000.0,
            "Map matching latency across 10k ways too slow: {per_fix_us:.2} us/fix"
        );
    }
}
