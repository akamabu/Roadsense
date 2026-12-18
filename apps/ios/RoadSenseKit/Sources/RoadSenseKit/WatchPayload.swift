import Foundation

public enum WatchNextKind: String, Codable, CaseIterable, Sendable {
    case spd
    case cam
    case avg
    case urbS = "urb_s"
    case urbE = "urb_e"
    case ovt
    case ovtE = "ovt_e"
    case toll
    case rest
    case turn
    case wt

    public var labelVi: String {
        switch self {
        case .spd: return "Biển tốc độ"
        case .cam: return "Camera tốc độ"
        case .avg: return "Đo tốc độ TB"
        case .urbS: return "Vào khu ĐT"
        case .urbE: return "Hết khu ĐT"
        case .ovt: return "Cấm vượt"
        case .ovtE: return "Hết cấm vượt"
        case .toll: return "Trạm thu phí"
        case .rest: return "Trạm dừng nghỉ"
        case .turn: return "Cấm rẽ/quay"
        case .wt: return "Hạn chế tải"
        }
    }
}

public struct WatchNextAlert: Codable, Equatable, Sendable {
    public let k: WatchNextKind
    public let d: Int
    public let lim: Int?

    public init(k: WatchNextKind, d: Int, lim: Int? = nil) {
        self.k = k
        self.d = d
        self.lim = lim
    }
}

public enum WatchPayloadError: Error, Equatable {
    case invalidVersion(Int)
    case invalidSpeed(Int)
    case invalidLimit(Int)
    case invalidLevel(Int)
    case invalidDistance(Int)
    case payloadTooLarge(Int)
}

public struct WatchPayload: Codable, Equatable, Sendable {
    public static let protocolVersion = 1
    public static let targetByteBudget = 256
    public static let hardByteCap = 1024

    public let v: Int
    public let spd: Int
    public let lim: Int?
    public let urb: Bool?
    public let ovt: Bool?
    public let nxt: WatchNextAlert?
    public let lvl: Int

    public init(
        v: Int = WatchPayload.protocolVersion,
        spd: Int,
        lim: Int? = nil,
        urb: Bool? = nil,
        ovt: Bool? = nil,
        nxt: WatchNextAlert? = nil,
        lvl: Int
    ) {
        self.v = v
        self.spd = spd
        self.lim = lim
        self.urb = urb
        self.ovt = ovt
        self.nxt = nxt
        self.lvl = lvl
    }

    public func validate() throws {
        guard v == Self.protocolVersion else {
            throw WatchPayloadError.invalidVersion(v)
        }
        guard (0...250).contains(spd) else {
            throw WatchPayloadError.invalidSpeed(spd)
        }
        if let lim, !(5...120).contains(lim) {
            throw WatchPayloadError.invalidLimit(lim)
        }
        guard (0...3).contains(lvl) else {
            throw WatchPayloadError.invalidLevel(lvl)
        }
        if let nxt {
            guard (0...5000).contains(nxt.d) else {
                throw WatchPayloadError.invalidDistance(nxt.d)
            }
            if let nxtLim = nxt.lim, !(5...120).contains(nxtLim) {
                throw WatchPayloadError.invalidLimit(nxtLim)
            }
        }
    }

    public func encodeMinified() throws -> Data {
        try validate()
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.sortedKeys]
        let data = try encoder.encode(self)
        guard data.count < Self.hardByteCap else {
            throw WatchPayloadError.payloadTooLarge(data.count)
        }
        return data
    }

    public static func decode(from data: Data) throws -> WatchPayload {
        guard data.count < Self.hardByteCap else {
            throw WatchPayloadError.payloadTooLarge(data.count)
        }
        let payload = try JSONDecoder().decode(WatchPayload.self, from: data)
        try payload.validate()
        return payload
    }
}
