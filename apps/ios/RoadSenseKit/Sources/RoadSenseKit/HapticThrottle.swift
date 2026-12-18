import Foundation

public enum WatchHapticKind: String, Equatable, Sendable {
    case none
    case directionDown
    case notification
    case retry
}

/// Kiểm soát khoảng cách rung tối thiểu >= 100 ms theo ràng buộc nền tảng Apple Watch
/// (chỉ chạy rung dẫn đường nền khi phiên định vị liên tục đang hoạt động).
public struct HapticThrottle: Sendable {
    public static let minimumGapSeconds: TimeInterval = 0.100
    public static let overspeedRepeatSeconds: TimeInterval = 3.0

    private(set) public var lastLevel: Int = 0
    private(set) public var lastTriggeredAt: TimeInterval = -100.0

    public init() {}

    public mutating func evaluate(level: Int, nowSeconds: TimeInterval, locationSessionActive: Bool) -> WatchHapticKind {
        let sinceLast = nowSeconds - lastTriggeredAt
        guard sinceLast >= Self.minimumGapSeconds else {
            if level < lastLevel {
                lastLevel = level
            }
            return .none
        }

        let decision: WatchHapticKind
        if level >= 3 && (lastLevel < 3 || sinceLast >= Self.overspeedRepeatSeconds) {
            decision = .retry
        } else if level == 2 && lastLevel < 2 {
            decision = locationSessionActive ? .directionDown : .notification
        } else {
            decision = .none
        }

        lastLevel = level
        if decision != .none {
            lastTriggeredAt = nowSeconds
        }
        return decision
    }
}
