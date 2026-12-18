import Foundation
import RoadSenseKit

#if canImport(WatchKit)
import WatchKit
#endif

/// Điều khiển rung Apple Watch tuân thủ khoảng cách tối thiểu >= 100 ms (`HapticThrottle`).
final class WatchHapticController {
    private var throttle = HapticThrottle()

    func triggerIfAllowed(level: Int, locationSessionActive: Bool, now: TimeInterval = Date().timeIntervalSince1970) {
        let decision = throttle.evaluate(
            level: level,
            nowSeconds: now,
            locationSessionActive: locationSessionActive
        )
        #if canImport(WatchKit)
        switch decision {
        case .none:
            break
        case .directionDown:
            WKInterfaceDevice.current().play(.directionDown)
        case .notification:
            WKInterfaceDevice.current().play(.notification)
        case .retry:
            WKInterfaceDevice.current().play(.retry)
        }
        #else
        _ = decision
        #endif
    }
}
