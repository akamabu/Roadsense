import CoreLocation
import Foundation
import RoadSenseKit

/// Bộ nhận dữ liệu `WatchPayload` từ iPhone qua `WatchConnectivity` trên watchOS.
/// Tuân thủ quy định App Store: KHÔNG dùng `HKWorkoutSession` hay `WKExtendedRuntimeSession`;
/// chỉ bật `CLBackgroundActivitySession` khi người dùng chủ động mở chế độ chạy độc lập.
@MainActor
final class WatchSessionReceiver: NSObject, ObservableObject {
    static let staleThresholdSeconds: TimeInterval = 10.0

    @Published var latestPayload: WatchPayload?
    @Published var lastReceivedAt: Date?
    @Published var standaloneLocationActive: Bool = false

    private let bridge = WatchConnectivityBridge()
    private let hapticController = WatchHapticController()
    private var locationManager: CLLocationManager?
    private var watchBgSession: CLBackgroundActivitySession?

    override init() {
        super.init()
        bridge.onReceivePayload = { [weak self] payload in
            Task { @MainActor in
                self?.handleIncoming(payload)
            }
        }
        bridge.activate()
    }

    func isStale(now: Date = Date()) -> Bool {
        guard let lastReceivedAt else { return false }
        return now.timeIntervalSince(lastReceivedAt) > Self.staleThresholdSeconds
    }

    func handleIncoming(_ payload: WatchPayload) {
        latestPayload = payload
        lastReceivedAt = Date()
        _ = hapticController.triggerIfAllowed(
            level: payload.lvl,
            nextKind: payload.nxt?.k,
            locationSessionActive: standaloneLocationActive
        )
    }

    func setStandaloneLocationMode(_ enabled: Bool) {
        if enabled {
            let mgr = locationManager ?? CLLocationManager()
            mgr.activityType = .automotiveNavigation
            mgr.desiredAccuracy = kCLLocationAccuracyBestForNavigation
            mgr.requestWhenInUseAuthorization()
            watchBgSession = CLBackgroundActivitySession()
            mgr.startUpdatingLocation()
            locationManager = mgr
            standaloneLocationActive = true
        } else {
            locationManager?.stopUpdatingLocation()
            watchBgSession?.invalidate()
            watchBgSession = nil
            standaloneLocationActive = false
        }
    }
}
