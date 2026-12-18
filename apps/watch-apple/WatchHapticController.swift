import Foundation
import RoadSenseKit

#if canImport(WatchKit)
import WatchKit
#endif

/// Điều khiển từ vựng rung Apple Watch (`TactilePattern`) tuân thủ khoảng cách tối thiểu >= 100 ms (`HapticThrottle`).
final class WatchHapticController {
    private var throttle = HapticThrottle()

    @discardableResult
    func triggerIfAllowed(
        level: Int,
        nextKind: WatchNextKind? = nil,
        locationSessionActive: Bool,
        now: TimeInterval = Date().timeIntervalSince1970
    ) -> TactilePattern {
        let pattern = throttle.evaluateTactile(
            level: level,
            nextKind: nextKind,
            nowSeconds: now,
            locationSessionActive: locationSessionActive
        )
        #if canImport(WatchKit)
        let device = WKInterfaceDevice.current()
        switch pattern {
        case .none:
            break
        case .softSingle:
            device.play(locationSessionActive ? .click : .notification)
        case .speedStepDown:
            device.play(.directionDown)
        case .cameraTriple:
            device.play(.directionUp)
            device.play(.click)
        case .overspeedDouble:
            device.play(.retry)
        }
        #endif
        return pattern
    }
}
