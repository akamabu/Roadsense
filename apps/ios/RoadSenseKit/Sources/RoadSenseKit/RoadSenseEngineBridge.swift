import CRoadSenseFFI
import Foundation

public enum RoadSenseFFIError: Error, LocalizedError {
    case initializationFailed(String)
    case setVehicleFailed(String)
    case setLaneFailed(Int?)
    case setWetRoadFailed
    case processingFailed

    public var errorDescription: String? {
        switch self {
        case .initializationFailed(let msg): return "Khởi tạo lõi Rust thất bại: \(msg)"
        case .setVehicleFailed(let vehicle): return "Không thể đặt loại xe: \(vehicle)"
        case .setLaneFailed(let lane): return "Không thể đặt làn xe: \(String(describing: lane))"
        case .setWetRoadFailed: return "Không thể cập nhật chế độ mặt đường trơn"
        case .processingFailed: return "Lỗi xử lý điểm GPS trong lõi Rust"
        }
    }
}

public struct NativeAverageSpeedZone: Decodable, Equatable, Sendable {
    public let sectionId: String
    public let limitKmh: Int
    public let totalLengthM: Int
    public let traveledM: Int
    public let remainingM: Int
    public let elapsedS: Int
    public let currentAvgKmh: Int
    public let recommendedKmh: Int
    public let isOverLimit: Bool

    enum CodingKeys: String, CodingKey {
        case sectionId = "section_id"
        case limitKmh = "limit_kmh"
        case totalLengthM = "total_length_m"
        case traveledM = "traveled_m"
        case remainingM = "remaining_m"
        case elapsedS = "elapsed_s"
        case currentAvgKmh = "current_avg_kmh"
        case recommendedKmh = "recommended_kmh"
        case isOverLimit = "is_over_limit"
    }
}

public struct NativeRoadState: Decodable, Sendable {
    public let matchedWay: Int64?
    public let travelForward: Bool
    public let speedLimitKmh: Int?
    public let minSpeedKmh: Int?
    public let inUrban: Bool
    public let noOvertaking: Bool
    public let gpsDegraded: Bool
    public let safeDistanceM: Int?
    public let wetRoad: Bool?
    public let currentLane: Int?
    public let averageSpeedZone: NativeAverageSpeedZone?

    enum CodingKeys: String, CodingKey {
        case matchedWay = "matched_way"
        case travelForward = "travel_forward"
        case speedLimitKmh = "speed_limit_kmh"
        case minSpeedKmh = "min_speed_kmh"
        case inUrban = "in_urban"
        case noOvertaking = "no_overtaking"
        case gpsDegraded = "gps_degraded"
        case safeDistanceM = "safe_distance_m"
        case wetRoad = "wet_road"
        case currentLane = "current_lane"
        case averageSpeedZone = "average_speed_zone"
    }
}

public struct NativeStepEnvelope: Decodable, Sendable {
    public let state: NativeRoadState
    public let watchPayloadMinified: String
    public let watchPayloadBytes: Int

    enum CodingKeys: String, CodingKey {
        case state
        case watchPayloadMinified = "watch_payload_minified"
        case watchPayloadBytes = "watch_payload_bytes"
    }
}

/// Wrapper an toàn vòng đời bộ nhớ xung quanh `CRoadSenseFFI` (`RoadSenseHandle *`).
public final class RoadSenseEngineBridge {
    private var handle: OpaquePointer?

    public static var libraryVersion: String {
        guard let cStr = roadsense_version() else { return "unknown" }
        return String(cString: cStr)
    }

    public static func defaultSpeedLimitKmh(
        vehicleClass: String,
        roadType: String,
        inUrban: Bool
    ) -> Int? {
        let val = roadsense_default_speed_limit_kmh(vehicleClass, roadType, inUrban)
        return val >= 0 ? Int(val) : nil
    }

    public static func safeDistanceM(speedKmh: UInt16, wetRoad: Bool) -> Int? {
        let val = roadsense_safe_distance_m(speedKmh, wetRoad)
        return val >= 0 ? Int(val) : nil
    }

    public init(
        roadsPath: String,
        signsPath: String,
        vehicleClass: String = "car_light",
        initialUrban: Bool = false
    ) throws {
        var errBuf = [CChar](repeating: 0, count: 512)
        let ptr = roadsense_engine_new_from_files(
            roadsPath,
            signsPath,
            vehicleClass,
            initialUrban,
            &errBuf,
            errBuf.count
        )
        guard let ptr else {
            throw RoadSenseFFIError.initializationFailed(String(cString: errBuf))
        }
        self.handle = ptr
    }

    public init(
        roadsJson: String,
        signsJson: String,
        vehicleClass: String = "car_light",
        initialUrban: Bool = false
    ) throws {
        var errBuf = [CChar](repeating: 0, count: 512)
        let ptr = roadsense_engine_new_from_json(
            roadsJson,
            signsJson,
            vehicleClass,
            initialUrban,
            &errBuf,
            errBuf.count
        )
        guard let ptr else {
            throw RoadSenseFFIError.initializationFailed(String(cString: errBuf))
        }
        self.handle = ptr
    }

    deinit {
        if let handle {
            roadsense_engine_free(handle)
            self.handle = nil
        }
    }

    public func setVehicle(_ vehicleClass: String) throws {
        guard let handle else { throw RoadSenseFFIError.setVehicleFailed(vehicleClass) }
        let status = roadsense_engine_set_vehicle(handle, vehicleClass)
        guard status == 0 else {
            throw RoadSenseFFIError.setVehicleFailed(vehicleClass)
        }
    }

    public func setLane(_ lane: Int?) throws {
        guard let handle else { throw RoadSenseFFIError.setLaneFailed(lane) }
        let status = roadsense_engine_set_lane(handle, Int32(lane ?? 0))
        guard status == 0 else {
            throw RoadSenseFFIError.setLaneFailed(lane)
        }
    }

    public func setWetRoad(_ wet: Bool) throws {
        guard let handle else { throw RoadSenseFFIError.setWetRoadFailed }
        let status = roadsense_engine_set_wet_road(handle, wet)
        guard status == 0 else {
            throw RoadSenseFFIError.setWetRoadFailed
        }
    }

    public func processFix(
        timestampMs: Int64,
        lat: Double,
        lon: Double,
        speedKmh: Double,
        headingDeg: Double,
        accuracyM: Double
    ) throws -> (envelope: NativeStepEnvelope, watchPayload: WatchPayload) {
        guard let handle else { throw RoadSenseFFIError.processingFailed }
        guard let jsonPtr = roadsense_engine_process_fix_json(
            handle,
            timestampMs,
            lat,
            lon,
            speedKmh,
            headingDeg,
            accuracyM
        ) else {
            throw RoadSenseFFIError.processingFailed
        }
        defer { roadsense_string_free(jsonPtr) }

        let rawData = Data(String(cString: jsonPtr).utf8)
        let envelope = try JSONDecoder().decode(NativeStepEnvelope.self, from: rawData)
        let watchPayload = try WatchPayload.decode(from: Data(envelope.watchPayloadMinified.utf8))
        return (envelope, watchPayload)
    }
}
