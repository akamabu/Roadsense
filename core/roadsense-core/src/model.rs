use serde::{Deserialize, Serialize};
use crate::speed_rules::VehicleClass;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum SignKind {
    SpeedLimit,
    SpeedLimitEnd,
    UrbanStart,
    UrbanEnd,
    NoOvertaking,
    NoOvertakingEnd,
    SpeedCamera,
    AverageSpeedCamera,
    Toll,
    RestArea,
    NoTurn,
    NoUTurn,
    WeightLimit,
    RestrictionEndAll,
}

impl SignKind {
    pub fn watch_code(&self) -> &'static str {
        match self {
            Self::SpeedLimit | Self::SpeedLimitEnd | Self::RestrictionEndAll => "spd",
            Self::SpeedCamera => "cam",
            Self::AverageSpeedCamera => "avg",
            Self::UrbanStart => "urb_s",
            Self::UrbanEnd => "urb_e",
            Self::NoOvertaking => "ovt",
            Self::NoOvertakingEnd => "ovt_e",
            Self::Toll => "toll",
            Self::RestArea => "rest",
            Self::NoTurn | Self::NoUTurn => "turn",
            Self::WeightLimit => "wt",
        }
    }

    pub fn label_vi(&self) -> &'static str {
        match self {
            Self::SpeedLimit => "Tốc độ tối đa",
            Self::SpeedLimitEnd => "Hết giới hạn tốc độ",
            Self::UrbanStart => "Vào khu đông dân cư",
            Self::UrbanEnd => "Hết khu đông dân cư",
            Self::NoOvertaking => "Cấm vượt",
            Self::NoOvertakingEnd => "Hết cấm vượt",
            Self::SpeedCamera => "Camera giám sát tốc độ",
            Self::AverageSpeedCamera => "Đo tốc độ trung bình",
            Self::Toll => "Trạm thu phí",
            Self::RestArea => "Trạm dừng nghỉ",
            Self::NoTurn => "Cấm rẽ",
            Self::NoUTurn => "Cấm quay đầu",
            Self::WeightLimit => "Hạn chế tải trọng",
            Self::RestrictionEndAll => "Hết tất cả lệnh cấm",
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum WayDirection {
    Forward,
    Backward,
    Both,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum EndsAt {
    NextIntersection,
    EndSign,
    None,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AppliesTo {
    #[serde(default)]
    pub vehicles: Vec<String>,
    #[serde(default)]
    pub lanes: Option<Vec<u8>>,
    #[serde(default)]
    pub time: Option<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct WayRef {
    pub osm_way: i64,
    pub direction: WayDirection,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SectionMeta {
    pub section_id: String,
    pub role: String,
    #[serde(default)]
    pub pair_id: Option<String>,
    #[serde(default)]
    pub length_m: Option<f64>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SignProperties {
    pub id: String,
    pub kind: SignKind,
    #[serde(default)]
    pub qcvn_code: Option<String>,
    #[serde(default)]
    pub qcvn_version: Option<String>,
    #[serde(default)]
    pub value: Option<f64>,
    #[serde(default)]
    pub unit: Option<String>,
    #[serde(default)]
    pub applies_to: Option<AppliesTo>,
    #[serde(default)]
    pub bearing: Option<u16>,
    #[serde(default)]
    pub bearing_tol: Option<u16>,
    #[serde(default)]
    pub way: Option<WayRef>,
    #[serde(default)]
    pub ends_at: Option<EndsAt>,
    #[serde(default)]
    pub section: Option<SectionMeta>,
    pub source: String,
    #[serde(default)]
    pub confidence: Option<f64>,
    #[serde(default)]
    pub verified_by: Option<u32>,
    #[serde(default)]
    pub last_verified: Option<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SignFeature {
    pub id: String,
    pub lon: f64,
    pub lat: f64,
    pub properties: SignProperties,
}

impl SignFeature {
    pub fn applies_to_vehicle(&self, vc: VehicleClass) -> bool {
        match &self.properties.applies_to {
            Some(a) if !a.vehicles.is_empty() => vc.matches_applies_to(&a.vehicles),
            _ => true,
        }
    }

    pub fn applies_to_lane(&self, current_lane: Option<u8>) -> bool {
        match (
            current_lane,
            self.properties.applies_to.as_ref().and_then(|a| a.lanes.as_ref()),
        ) {
            (Some(lane), Some(lanes)) if !lanes.is_empty() => lanes.contains(&lane),
            _ => true,
        }
    }

    pub fn applies_to_time(&self, timestamp_ms: i64) -> bool {
        match self.properties.applies_to.as_ref().and_then(|a| a.time.as_deref()) {
            Some(spec) => crate::time_window::is_active_at_vn_time(spec, timestamp_ms),
            None => true,
        }
    }
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
pub struct RoadSegment {
    pub osm_way: i64,
    pub highway: String,
    #[serde(default)]
    pub oneway: bool,
    #[serde(default)]
    pub lanes: Option<u8>,
    #[serde(default)]
    pub is_dual_carriageway: bool,
    #[serde(default)]
    pub layer: i8,
    #[serde(default)]
    pub bridge: bool,
    #[serde(default)]
    pub tunnel: bool,
    #[serde(default)]
    pub maxspeed: Option<u16>,
    #[serde(default)]
    pub maxspeed_forward: Option<u16>,
    #[serde(default)]
    pub maxspeed_backward: Option<u16>,
    #[serde(default)]
    pub maxspeed_lanes: Option<Vec<Option<u16>>>,
    #[serde(default)]
    pub maxspeed_lanes_forward: Option<Vec<Option<u16>>>,
    #[serde(default)]
    pub maxspeed_lanes_backward: Option<Vec<Option<u16>>>,
    #[serde(default)]
    pub overtaking: Option<String>,
    #[serde(default)]
    pub name: Option<String>,
    #[serde(default)]
    pub ref_code: Option<String>,
    /// Chuỗi tọa độ (lon, lat).
    #[serde(default)]
    pub coordinates: Vec<(f64, f64)>,
}

impl RoadSegment {
    pub fn explicit_maxspeed(&self, travel_forward: bool) -> Option<u16> {
        if travel_forward {
            self.maxspeed_forward.or(self.maxspeed)
        } else {
            self.maxspeed_backward.or(self.maxspeed)
        }
    }

    pub fn effective_maxspeed(&self, travel_forward: bool, current_lane: Option<u8>) -> Option<u16> {
        if let Some(lane) = current_lane {
            if lane >= 1 {
                let idx = (lane - 1) as usize;
                let lane_list = if travel_forward {
                    self.maxspeed_lanes_forward
                        .as_ref()
                        .or(self.maxspeed_lanes.as_ref())
                } else {
                    self.maxspeed_lanes_backward
                        .as_ref()
                        .or(self.maxspeed_lanes.as_ref())
                };
                if let Some(spd) = lane_list.and_then(|v| v.get(idx).copied().flatten()) {
                    return Some(spd);
                }
            }
        }
        self.explicit_maxspeed(travel_forward)
    }
}

#[derive(Debug, Clone, Copy, Serialize, Deserialize)]
pub struct GpsFix {
    pub timestamp_ms: i64,
    pub lat: f64,
    pub lon: f64,
    pub speed_kmh: f64,
    pub heading_deg: f64,
    pub accuracy_m: f64,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct AverageSpeedZoneState {
    pub section_id: String,
    pub limit_kmh: u16,
    pub total_length_m: u32,
    pub traveled_m: u32,
    pub remaining_m: u32,
    pub elapsed_s: u32,
    pub current_avg_kmh: u16,
    pub recommended_kmh: u16,
    pub is_over_limit: bool,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct RoadState {
    pub matched_way: Option<i64>,
    pub travel_forward: bool,
    pub speed_limit_kmh: Option<u16>,
    pub min_speed_kmh: Option<u16>,
    pub in_urban: bool,
    pub no_overtaking: bool,
    pub gps_degraded: bool,
    pub safe_distance_m: Option<u16>,
    pub wet_road: bool,
    pub current_lane: Option<u8>,
    pub road_layer: i8,
    pub on_elevated_way: bool,
    pub average_speed_zone: Option<AverageSpeedZoneState>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct UpcomingSign {
    pub id: String,
    pub kind: SignKind,
    pub qcvn_code: Option<String>,
    pub distance_m: u16,
    pub value: Option<f64>,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord, Serialize, Deserialize)]
#[repr(u8)]
pub enum AlertLevel {
    Normal = 0,
    Info = 1,
    Warning = 2,
    Overspeed = 3,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct AlertEvent {
    pub timestamp_ms: i64,
    pub event_type: String,
    pub sign_id: Option<String>,
    pub kind: Option<SignKind>,
    pub level: AlertLevel,
    pub distance_m: Option<u16>,
    pub limit_kmh: Option<u16>,
    pub message_vi: String,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct WatchNextAlert {
    pub k: String,
    pub d: u16,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub lim: Option<u16>,
}

/// Gói tin gọn dưới 256 byte (giới hạn cứng < 1024 byte) tuân theo `spec/watch-payload.schema.json`.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct WatchPayload {
    pub v: u8,
    pub spd: u16,
    pub lim: Option<u16>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub urb: Option<bool>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub ovt: Option<bool>,
    pub nxt: Option<WatchNextAlert>,
    pub lvl: u8,
}

impl WatchPayload {
    pub fn to_minified_json(&self) -> Result<String, serde_json::Error> {
        serde_json::to_string(self)
    }
}
