use serde::{Deserialize, Serialize};
use thiserror::Error;

const EMBEDDED_TT38_YAML: &str = include_str!("../../../spec/speed-rules-tt38-2024.yaml");

#[derive(Debug, Error)]
pub enum SpeedRuleError {
    #[error("Không đọc được YAML quy tắc tốc độ: {0}")]
    YamlParse(#[from] serde_yaml::Error),
}

/// Phân loại phương tiện theo Thông tư 38/2024/TT-BGTVT (Điều 6, 7, 8).
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum VehicleClass {
    /// Ô tô <= 28 chỗ (trừ buýt) và xe tải <= 3,5 tấn.
    CarLight,
    /// Ô tô > 28 chỗ (trừ buýt) và xe tải > 3,5 tấn (trừ xi-téc).
    Heavy,
    /// Xe buýt, đầu kéo sơ-mi rơ-moóc (trừ xi-téc), mô tô, ô tô chuyên dùng.
    BusTractorSpecial,
    /// Ô tô kéo rơ-moóc, kéo xe khác, trộn bê tông/vữa, xi-téc.
    TrailerTankMixer,
    /// Xe máy chuyên dùng, xe gắn máy (Điều 7).
    Moped,
    /// Xe chở người 4 bánh có gắn động cơ (Điều 8 khoản 1).
    FourWheelPassenger,
    /// Xe chở hàng 4 bánh có gắn động cơ (Điều 8 khoản 2).
    FourWheelCargo,
}

impl VehicleClass {
    pub fn from_str_name(s: &str) -> Option<Self> {
        match s.trim().to_ascii_lowercase().as_str() {
            "car_light" | "car" | "auto" => Some(Self::CarLight),
            "heavy" | "truck_heavy" | "truck" | "hgv" => Some(Self::Heavy),
            "bus_tractor_special" | "bus" | "motorcycle" | "special" | "tractor_trailer" => {
                Some(Self::BusTractorSpecial)
            }
            "trailer_tank_mixer" => Some(Self::TrailerTankMixer),
            "moped" => Some(Self::Moped),
            "four_wheel_passenger" => Some(Self::FourWheelPassenger),
            "four_wheel_cargo" => Some(Self::FourWheelCargo),
            _ => None,
        }
    }

    /// Kiểm tra danh sách đối tượng áp dụng trên biển có bao gồm loại xe hiện tại hay không.
    pub fn matches_applies_to(&self, vehicles: &[String]) -> bool {
        if vehicles.is_empty() {
            return true;
        }
        for v in vehicles {
            match v.trim().to_ascii_lowercase().as_str() {
                "all" => return true,
                "car" | "car_light" if *self == Self::CarLight => return true,
                "heavy" | "truck" | "truck_heavy" if *self == Self::Heavy => return true,
                "bus" | "motorcycle" | "special" | "tractor_trailer" | "bus_tractor_special"
                    if *self == Self::BusTractorSpecial =>
                {
                    return true
                }
                "trailer_tank_mixer" | "tractor_trailer" if *self == Self::TrailerTankMixer => {
                    return true
                }
                "moped" if *self == Self::Moped => return true,
                "four_wheel_passenger" if *self == Self::FourWheelPassenger => return true,
                "four_wheel_cargo" if *self == Self::FourWheelCargo => return true,
                _ => {}
            }
        }
        false
    }
}

/// Phân loại kết cấu đường theo Thông tư 38/2024/TT-BGTVT.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum RoadType {
    /// Đường đôi (có dải phân cách giữa) hoặc đường 1 chiều >= 2 làn cơ giới.
    DualOrOnewayMultilane,
    /// Đường hai chiều hoặc đường 1 chiều chỉ có 1 làn xe cơ giới.
    TwoWayOrOnewaySingle,
    /// Đường bộ cao tốc (Điều 9).
    Motorway,
}

impl RoadType {
    /// Suy ra loại đường từ thuộc tính OSM (`highway`, `oneway`, `lanes`).
    pub fn from_osm(highway: &str, oneway: bool, lanes: Option<u8>, is_dual_carriageway: bool) -> Self {
        if highway == "motorway" || highway == "motorway_link" {
            return Self::Motorway;
        }
        if is_dual_carriageway {
            return Self::DualOrOnewayMultilane;
        }
        if oneway {
            match lanes {
                Some(n) if n >= 2 => Self::DualOrOnewayMultilane,
                Some(1) => Self::TwoWayOrOnewaySingle,
                // Đường một chiều không gắn lanes trên quốc lộ/trục chính thường có từ 2 làn trở lên,
                // tuy nhiên để thận trọng an toàn theo luật nếu không chắc chắn thì lấy mức bảo thủ hơn hay 2 làn?
                // Ở VN, đường một chiều thường là mỗi nhánh đường đôi (2+ làn) nếu highway=trunk/primary.
                _ => {
                    if highway == "trunk" || highway == "primary" {
                        Self::DualOrOnewayMultilane
                    } else {
                        Self::TwoWayOrOnewaySingle
                    }
                }
            }
        } else {
            Self::TwoWayOrOnewaySingle
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub struct SpeedLimit {
    pub max_kmh: u16,
    pub min_kmh: Option<u16>,
}

#[derive(Debug, Clone, Deserialize)]
struct RoadPairSpeed {
    dual_or_oneway_multilane: u16,
    two_way_or_oneway_single: u16,
}

#[derive(Debug, Clone, Deserialize)]
struct RuralTable {
    car_light: RoadPairSpeed,
    heavy: RoadPairSpeed,
    bus_tractor_special: RoadPairSpeed,
    trailer_tank_mixer: RoadPairSpeed,
}

#[derive(Debug, Clone, Deserialize)]
struct MotorwayConfig {
    max: u16,
    min: u16,
}

#[derive(Debug, Clone, Deserialize)]
struct MopedConfig {
    max: u16,
}

#[derive(Debug, Clone, Deserialize)]
struct FourWheelConfig {
    passenger: u16,
    cargo: u16,
}

#[derive(Debug, Clone, Deserialize)]
struct SafeDistanceRule {
    v_min_exclusive: u16,
    v_max_inclusive: u16,
    meters: u16,
    #[serde(default)]
    exact_at_only: Option<u16>,
}

#[derive(Debug, Clone, Deserialize)]
struct SafeDistanceSection {
    rules: Vec<SafeDistanceRule>,
}

#[derive(Debug, Clone, Deserialize)]
struct YamlRoot {
    urban: RoadPairSpeed,
    rural: RuralTable,
    motorway: MotorwayConfig,
    moped: MopedConfig,
    four_wheel_motorized: FourWheelConfig,
    safe_distance: SafeDistanceSection,
}

/// Bộ quy tắc tốc độ mặc định & khoảng cách an toàn đọc từ `spec/speed-rules-tt38-2024.yaml`.
#[derive(Debug, Clone)]
pub struct SpeedRules {
    root: YamlRoot,
}

impl SpeedRules {
    /// Nạp bảng quy tắc nhúng từ `spec/speed-rules-tt38-2024.yaml`.
    pub fn embedded() -> Result<Self, SpeedRuleError> {
        Self::from_yaml_str(EMBEDDED_TT38_YAML)
    }

    pub fn from_yaml_str(yaml_str: &str) -> Result<Self, SpeedRuleError> {
        let root: YamlRoot = serde_yaml::from_str(yaml_str)?;
        Ok(Self { root })
    }

    /// Trả về tốc độ mặc định (km/h) khi không có biển báo / thẻ `maxspeed` riêng.
    /// Trả `None` đối với loại xe không được phép lưu thông (ví dụ xe gắn máy, xe 4 bánh gắn động cơ trên cao tốc).
    pub fn default_speed(
        &self,
        vehicle_class: VehicleClass,
        in_urban: bool,
        road_type: RoadType,
    ) -> Option<SpeedLimit> {
        match (vehicle_class, road_type) {
            (VehicleClass::Moped, RoadType::Motorway)
            | (VehicleClass::FourWheelPassenger, RoadType::Motorway)
            | (VehicleClass::FourWheelCargo, RoadType::Motorway) => None,

            (_, RoadType::Motorway) => Some(SpeedLimit {
                max_kmh: self.root.motorway.max,
                min_kmh: Some(self.root.motorway.min),
            }),

            (VehicleClass::Moped, _) => Some(SpeedLimit {
                max_kmh: self.root.moped.max,
                min_kmh: None,
            }),
            (VehicleClass::FourWheelPassenger, _) => Some(SpeedLimit {
                max_kmh: self.root.four_wheel_motorized.passenger,
                min_kmh: None,
            }),
            (VehicleClass::FourWheelCargo, _) => Some(SpeedLimit {
                max_kmh: self.root.four_wheel_motorized.cargo,
                min_kmh: None,
            }),

            (_, _) if in_urban => {
                let max_kmh = match road_type {
                    RoadType::DualOrOnewayMultilane => self.root.urban.dual_or_oneway_multilane,
                    RoadType::TwoWayOrOnewaySingle => self.root.urban.two_way_or_oneway_single,
                    RoadType::Motorway => unreachable!(),
                };
                Some(SpeedLimit {
                    max_kmh,
                    min_kmh: None,
                })
            }

            (vc, rt) => {
                let pair = match vc {
                    VehicleClass::CarLight => &self.root.rural.car_light,
                    VehicleClass::Heavy => &self.root.rural.heavy,
                    VehicleClass::BusTractorSpecial => &self.root.rural.bus_tractor_special,
                    VehicleClass::TrailerTankMixer => &self.root.rural.trailer_tank_mixer,
                    VehicleClass::Moped
                    | VehicleClass::FourWheelPassenger
                    | VehicleClass::FourWheelCargo => unreachable!(),
                };
                let max_kmh = match rt {
                    RoadType::DualOrOnewayMultilane => pair.dual_or_oneway_multilane,
                    RoadType::TwoWayOrOnewaySingle => pair.two_way_or_oneway_single,
                    RoadType::Motorway => unreachable!(),
                };
                Some(SpeedLimit {
                    max_kmh,
                    min_kmh: None,
                })
            }
        }
    }

    /// Khoảng cách an toàn tối thiểu (mét) theo Điều 11 khoản 2 điểm a (mặt đường khô ráo).
    /// Với tốc độ < 60 km/h, Điều 11 không ấn định trị số cứng (trả về `None`).
    pub fn safe_distance_m(&self, speed_kmh: u16) -> Option<u16> {
        for r in &self.root.safe_distance.rules {
            if let Some(exact) = r.exact_at_only {
                if speed_kmh == exact {
                    return Some(r.meters);
                }
                continue;
            }
            if speed_kmh > r.v_min_exclusive && speed_kmh <= r.v_max_inclusive {
                return Some(r.meters);
            }
        }
        None
    }

    /// Khoảng cách an toàn tối thiểu (mét) có xét mặt đường trơn/mưa (+30%, làm tròn lên bội 5 m).
    pub fn safe_distance_with_weather_m(&self, speed_kmh: u16, wet_road: bool) -> Option<u16> {
        self.safe_distance_m(speed_kmh).map(|d| {
            if wet_road {
                (((d as u32 * 130 + 499) / 500) * 5) as u16
            } else {
                d
            }
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_urban_table1_all_cells() {
        let rules = SpeedRules::embedded().expect("embedded YAML must parse");
        for vc in [
            VehicleClass::CarLight,
            VehicleClass::Heavy,
            VehicleClass::BusTractorSpecial,
            VehicleClass::TrailerTankMixer,
        ] {
            assert_eq!(
                rules.default_speed(vc, true, RoadType::DualOrOnewayMultilane),
                Some(SpeedLimit { max_kmh: 60, min_kmh: None })
            );
            assert_eq!(
                rules.default_speed(vc, true, RoadType::TwoWayOrOnewaySingle),
                Some(SpeedLimit { max_kmh: 50, min_kmh: None })
            );
        }
    }

    #[test]
    fn test_rural_table2_all_cells() {
        let rules = SpeedRules::embedded().expect("embedded YAML must parse");
        let cases = [
            (VehicleClass::CarLight, 90, 80),
            (VehicleClass::Heavy, 80, 70),
            (VehicleClass::BusTractorSpecial, 70, 60),
            (VehicleClass::TrailerTankMixer, 60, 50),
        ];
        for (vc, dual, single) in cases {
            assert_eq!(
                rules.default_speed(vc, false, RoadType::DualOrOnewayMultilane),
                Some(SpeedLimit { max_kmh: dual, min_kmh: None })
            );
            assert_eq!(
                rules.default_speed(vc, false, RoadType::TwoWayOrOnewaySingle),
                Some(SpeedLimit { max_kmh: single, min_kmh: None })
            );
        }
    }

    #[test]
    fn test_motorway_moped_four_wheel_and_edge_cases() {
        let rules = SpeedRules::embedded().expect("embedded YAML must parse");

        // Điều 9: Cao tốc max 120, min 60 bất kể in_urban flag
        assert_eq!(
            rules.default_speed(VehicleClass::CarLight, false, RoadType::Motorway),
            Some(SpeedLimit { max_kmh: 120, min_kmh: Some(60) })
        );
        assert_eq!(
            rules.default_speed(VehicleClass::Heavy, true, RoadType::Motorway),
            Some(SpeedLimit { max_kmh: 120, min_kmh: Some(60) })
        );

        // Điều 7 & 8: Xe gắn máy / xe 4 bánh không có tốc độ mặc định trên cao tốc
        assert_eq!(rules.default_speed(VehicleClass::Moped, false, RoadType::Motorway), None);
        assert_eq!(rules.default_speed(VehicleClass::FourWheelPassenger, true, RoadType::Motorway), None);
        assert_eq!(rules.default_speed(VehicleClass::FourWheelCargo, false, RoadType::Motorway), None);

        // Ngoài cao tốc:
        assert_eq!(
            rules.default_speed(VehicleClass::Moped, true, RoadType::DualOrOnewayMultilane),
            Some(SpeedLimit { max_kmh: 40, min_kmh: None })
        );
        assert_eq!(
            rules.default_speed(VehicleClass::FourWheelPassenger, false, RoadType::DualOrOnewayMultilane),
            Some(SpeedLimit { max_kmh: 30, min_kmh: None })
        );
        assert_eq!(
            rules.default_speed(VehicleClass::FourWheelCargo, false, RoadType::TwoWayOrOnewaySingle),
            Some(SpeedLimit { max_kmh: 50, min_kmh: None })
        );

        // Trường hợp biên đường một chiều 1 làn cơ giới (50 trong đô thị, 80 ngoài đô thị với car_light)
        let one_lane_oneway = RoadType::from_osm("secondary", true, Some(1), false);
        assert_eq!(one_lane_oneway, RoadType::TwoWayOrOnewaySingle);
        assert_eq!(
            rules.default_speed(VehicleClass::CarLight, true, one_lane_oneway),
            Some(SpeedLimit { max_kmh: 50, min_kmh: None })
        );
        assert_eq!(
            rules.default_speed(VehicleClass::CarLight, false, one_lane_oneway),
            Some(SpeedLimit { max_kmh: 80, min_kmh: None })
        );
    }

    #[test]
    fn test_safe_distance_article_11() {
        let rules = SpeedRules::embedded().expect("embedded YAML must parse");
        assert_eq!(rules.safe_distance_m(50), None);
        assert_eq!(rules.safe_distance_m(60), Some(35));
        assert_eq!(rules.safe_distance_m(61), Some(55));
        assert_eq!(rules.safe_distance_m(80), Some(55));
        assert_eq!(rules.safe_distance_m(85), Some(70));
        assert_eq!(rules.safe_distance_m(100), Some(70));
        assert_eq!(rules.safe_distance_m(105), Some(100));
        assert_eq!(rules.safe_distance_m(120), Some(100));
        assert_eq!(rules.safe_distance_m(125), None);
    }
}
