import Foundation

public enum QuickPinError: Error, Equatable, LocalizedError {
    case privacyBlurRequired

    public var errorDescription: String? {
        switch self {
        case .privacyBlurRequired:
            return "Bắt buộc xác nhận ảnh/clip đã làm mờ biển số và khuôn mặt (Luật 91/2025/QH15)."
        }
    }
}

/// Bản ghi gắn nhanh tọa độ biển báo/camera ngoài hiện trường (chưa gửi máy chủ kiểm duyệt).
public struct QuickPinDraft: Codable, Equatable, Identifiable, Sendable {
    public let id: String
    public let timestampMs: Int64
    public let lat: Double
    public let lon: Double
    public let bearingDeg: Int
    public let speedKmh: Int
    public let kind: String
    public let suggestedValue: Int?
    public let note: String

    public init(
        id: String = UUID().uuidString,
        timestampMs: Int64,
        lat: Double,
        lon: Double,
        bearingDeg: Int,
        speedKmh: Int,
        kind: String,
        suggestedValue: Int? = nil,
        note: String = ""
    ) {
        self.id = id
        self.timestampMs = timestampMs
        self.lat = lat
        self.lon = lon
        self.bearingDeg = ((bearingDeg % 360) + 360) % 360
        self.speedKmh = speedKmh
        self.kind = kind
        self.suggestedValue = suggestedValue
        self.note = note
    }
}

/// Lưu trữ cục bộ hàng đợi Quick Pin và dựng gói JSON gửi máy chủ kiểm duyệt cộng đồng.
public final class QuickPinRepository {
    private let fileURL: URL
    private let queue = DispatchQueue(label: "dev.roadsense.quickpin.repo")

    public init(fileURL: URL) {
        self.fileURL = fileURL
    }

    public static func defaultFileURL() -> URL {
        let base = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask).first
            ?? FileManager.default.temporaryDirectory
        return base.appendingPathComponent("RoadSense", isDirectory: true)
            .appendingPathComponent("quick_pins.json")
    }

    public func loadAll() throws -> [QuickPinDraft] {
        try queue.sync {
            guard FileManager.default.fileExists(atPath: fileURL.path) else {
                return []
            }
            let data = try Data(contentsOf: fileURL)
            if data.isEmpty { return [] }
            return try JSONDecoder().decode([QuickPinDraft].self, from: data)
        }
    }

    public func append(_ pin: QuickPinDraft) throws {
        try queue.sync {
            var current: [QuickPinDraft]
            if FileManager.default.fileExists(atPath: fileURL.path) {
                let data = try Data(contentsOf: fileURL)
                current = data.isEmpty ? [] : try JSONDecoder().decode([QuickPinDraft].self, from: data)
            } else {
                current = []
            }
            current.append(pin)
            try saveLocked(current)
        }
    }

    public func clear() throws {
        try queue.sync {
            try saveLocked([])
        }
    }

    private func saveLocked(_ pins: [QuickPinDraft]) throws {
        let dir = fileURL.deletingLastPathComponent()
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        let data = try JSONEncoder().encode(pins)
        try data.write(to: fileURL, options: .atomic)
    }

    public static func buildModerationPayload(
        pin: QuickPinDraft,
        facesAndPlatesBlurred: Bool,
        reporterId: String = "ios_quick_pin_anon"
    ) throws -> [String: Any] {
        guard facesAndPlatesBlurred else {
            throw QuickPinError.privacyBlurRequired
        }
        let defaultCode: String? = switch pin.kind {
        case "speed_limit": "P.127"
        case "urban_start": "R.420"
        case "no_overtaking": "P.125"
        default: nil
        }
        var payload: [String: Any] = [
            "kind": pin.kind,
            "lon": pin.lon,
            "lat": pin.lat,
            "bearing": ((pin.bearingDeg % 360) + 360) % 360,
            "ends_at": (pin.kind == "speed_limit" || pin.kind == "no_overtaking") ? "next_intersection" : "none",
            "source": "user_report",
            "reporter_id": reporterId,
            "way_direction": "forward",
            "note": pin.note
        ]
        if let code = defaultCode {
            payload["qcvn_code"] = code
        }
        if let val = pin.suggestedValue {
            payload["value"] = val
            payload["unit"] = pin.kind == "weight_limit" ? "t" : "km/h"
        }
        return payload
    }
}
