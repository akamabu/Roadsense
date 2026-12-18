import CRoadSenseFFI
import Foundation

public enum RoadSenseFFIError: Error, LocalizedError {
    case initializationFailed(String)
    case setVehicleFailed(String)
    case processingFailed

    public var errorDescription: String? {
        switch self {
        case .initializationFailed(let msg): return "Khởi tạo lõi Rust thất bại: \(msg)"
        case .setVehicleFailed(let vehicle): return "Không thể đặt loại xe: \(vehicle)"
        case .processingFailed: return "Lỗi xử lý điểm GPS trong lõi Rust"
        }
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

    enum CodingKeys: String, CodingKey {
        case matchedWay = "matched_way"
        case travelForward = "travel_forward"
        case speedLimitKmh = "speed_limit_kmh"
        case minSpeedKmh = "min_speed_kmh"
        case inUrban = "in_urban"
        case noOvertaking = "no_overtaking"
        case gpsDegraded = "gps_degraded"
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
