use std::f64::consts::PI;

const EARTH_RADIUS_M: f64 = 6_371_000.0;

/// Khoảng cách Haversine (mét) giữa 2 điểm WGS84.
pub fn haversine_m(lat1: f64, lon1: f64, lat2: f64, lon2: f64) -> f64 {
    let phi1 = lat1.to_radians();
    let phi2 = lat2.to_radians();
    let dphi = (lat2 - lat1).to_radians();
    let dlambda = (lon2 - lon1).to_radians();
    let a = (dphi / 2.0).sin().powi(2) + phi1.cos() * phi2.cos() * (dlambda / 2.0).sin().powi(2);
    2.0 * EARTH_RADIUS_M * a.sqrt().min(1.0).asin()
}

/// Góc phương vị [0, 360) độ theo chiều kim đồng hồ từ hướng Bắc.
pub fn bearing_deg(lat1: f64, lon1: f64, lat2: f64, lon2: f64) -> f64 {
    let phi1 = lat1.to_radians();
    let phi2 = lat2.to_radians();
    let dlambda = (lon2 - lon1).to_radians();
    let y = dlambda.sin() * phi2.cos();
    let x = phi1.cos() * phi2.sin() - phi1.sin() * phi2.cos() * dlambda.cos();
    (y.atan2(x).to_degrees() + 360.0) % 360.0
}

/// Góc lệch nhỏ nhất [0, 180] giữa hai góc phương vị.
pub fn angle_diff_deg(a: f64, b: f64) -> f64 {
    let mut d = (a - b).rem_euclid(360.0);
    if d > 180.0 {
        d = 360.0 - d;
    }
    d
}

#[derive(Debug, Clone, Copy)]
pub struct PolylineProjection {
    pub distance_m: f64,
    pub segment_idx: usize,
    pub along_m: f64,
    pub total_length_m: f64,
    pub segment_bearing_deg: f64,
    pub proj_lat: f64,
    pub proj_lon: f64,
}

/// Chiếu điểm (lat, lon) lên chuỗi tọa độ polyline `[(lon, lat), ...]`.
pub fn project_point_on_polyline(lat: f64, lon: f64, coords: &[(f64, f64)]) -> Option<PolylineProjection> {
    if coords.len() < 2 {
        return None;
    }
    let m_per_deg_lat = (PI / 180.0) * EARTH_RADIUS_M;
    let m_per_deg_lon = m_per_deg_lat * lat.to_radians().cos();

    let mut cumulative = vec![0.0_f64; coords.len()];
    for i in 0..(coords.len() - 1) {
        let (alon, alat) = coords[i];
        let (blon, blat) = coords[i + 1];
        cumulative[i + 1] = cumulative[i] + haversine_m(alat, alon, blat, blon);
    }
    let total_length_m = *cumulative.last().unwrap_or(&0.0);

    let mut best_dist = f64::INFINITY;
    let mut best: Option<PolylineProjection> = None;

    for i in 0..(coords.len() - 1) {
        let (alon, alat) = coords[i];
        let (blon, blat) = coords[i + 1];
        let bx = (blon - alon) * m_per_deg_lon;
        let by = (blat - alat) * m_per_deg_lat;
        let px = (lon - alon) * m_per_deg_lon;
        let py = (lat - alat) * m_per_deg_lat;
        let seg_len_sq = bx * bx + by * by;
        let t = if seg_len_sq <= 1e-12 {
            0.0
        } else {
            ((px * bx + py * by) / seg_len_sq).clamp(0.0, 1.0)
        };
        let proj_x = t * bx;
        let proj_y = t * by;
        let dist = (px - proj_x).hypot(py - proj_y);
        if dist < best_dist {
            best_dist = dist;
            let seg_len_m = cumulative[i + 1] - cumulative[i];
            let along_m = cumulative[i] + t * seg_len_m;
            let seg_bearing = bearing_deg(alat, alon, blat, blon);
            best = Some(PolylineProjection {
                distance_m: dist,
                segment_idx: i,
                along_m,
                total_length_m,
                segment_bearing_deg: seg_bearing,
                proj_lat: alat + t * (blat - alat),
                proj_lon: alon + t * (blon - alon),
            });
        }
    }
    best
}

pub fn polyline_length_m(coords: &[(f64, f64)]) -> f64 {
    if coords.len() < 2 {
        return 0.0;
    }
    coords
        .windows(2)
        .map(|w| haversine_m(w[0].1, w[0].0, w[1].1, w[1].0))
        .sum()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_geo_helpers() {
        let d = haversine_m(10.0, 106.0, 10.001, 106.0);
        assert!((110.0..=112.5).contains(&d));
        let b_north = bearing_deg(10.0, 106.0, 10.01, 106.0);
        assert!(angle_diff_deg(b_north, 0.0) < 0.1);
        let b_east = bearing_deg(10.0, 106.0, 10.0, 106.01);
        assert!(angle_diff_deg(b_east, 90.0) < 0.1);
        assert!((angle_diff_deg(350.0, 10.0) - 20.0).abs() < 1e-6);
    }
}
