import AVFoundation
import ActivityKit
import CoreLocation
import Foundation
import RoadSenseKit

@MainActor
final class LocationDriver: NSObject, ObservableObject, CLLocationManagerDelegate {
    @Published var speedKmh: Int = 0
    @Published var speedLimitKmh: Int? = nil
    @Published var inUrban: Bool = false
    @Published var noOvertaking: Bool = false
    @Published var alertLevel: Int = 0
    @Published var statusText: String = "Sẵn sàng • Lõi Rust offline"
    @Published var isDriving: Bool = false
    @Published var selectedVehicle: String = "car_light"

    private let locationManager = CLLocationManager()
    private let synthesizer = AVSpeechSynthesizer()
    private let watchBridge = WatchConnectivityBridge()
    private var engine: RoadSenseEngineBridge?
    private var backgroundSession: CLBackgroundActivitySession?
    private var liveActivity: Activity<RoadSenseActivityAttributes>?

    override init() {
        super.init()
        locationManager.delegate = self
        locationManager.activityType = .automotiveNavigation
        locationManager.desiredAccuracy = kCLLocationAccuracyBestForNavigation
        locationManager.allowsBackgroundLocationUpdates = true
        watchBridge.activate()
    }

    func loadCorridor(roadsJson: String, signsJson: String) {
        do {
            engine = try RoadSenseEngineBridge(
                roadsJson: roadsJson,
                signsJson: signsJson,
                vehicleClass: selectedVehicle,
                initialUrban: inUrban
            )
            statusText = "Đã nạp dữ liệu đường bộ (\(RoadSenseEngineBridge.libraryVersion))"
        } catch {
            statusText = error.localizedDescription
        }
    }

    func setVehicle(_ vehicleClass: String) {
        selectedVehicle = vehicleClass
        try? engine?.setVehicle(vehicleClass)
    }

    func startFreeDrive() {
        locationManager.requestAlwaysAuthorization()
        backgroundSession = CLBackgroundActivitySession()
        locationManager.startUpdatingLocation()
        isDriving = true
        statusText = "Đang lái tự do (CLBackgroundActivitySession)"
        startLiveActivityIfSupported()
    }

    func stopFreeDrive() {
        locationManager.stopUpdatingLocation()
        backgroundSession?.invalidate()
        backgroundSession = nil
        isDriving = false
        statusText = "Đã dừng"
        Task {
            await liveActivity?.end(nil, dismissalPolicy: .immediate)
            liveActivity = nil
        }
    }

    nonisolated func locationManager(_ manager: CLLocationManager, didUpdateLocations locations: [CLLocation]) {
        guard let loc = locations.last else { return }
        Task { @MainActor in
            self.processLocation(loc)
        }
    }

    private func processLocation(_ loc: CLLocation) {
        guard let engine else { return }
        let tsMs = Int64(loc.timestamp.timeIntervalSince1970 * 1000.0)
        let spdKmh = max(0.0, loc.speed) * 3.6
        let heading = loc.course >= 0 ? loc.course : 0.0
        let acc = max(1.0, loc.horizontalAccuracy)

        guard let result = try? engine.processFix(
            timestampMs: tsMs,
            lat: loc.coordinate.latitude,
            lon: loc.coordinate.longitude,
            speedKmh: spdKmh,
            headingDeg: heading,
            accuracyM: acc
        ) else {
            return
        }

        speedKmh = result.watchPayload.spd
        speedLimitKmh = result.envelope.state.speedLimitKmh
        inUrban = result.envelope.state.inUrban
        noOvertaking = result.envelope.state.noOvertaking
        alertLevel = result.watchPayload.lvl

        watchBridge.push(payload: result.watchPayload)
        updateLiveActivity(payload: result.watchPayload)

        if alertLevel >= 3, let limit = speedLimitKmh {
            speakVietnamese("Vượt tốc độ giới hạn \(limit) ki lô mét trên giờ")
        }
    }

    private func speakVietnamese(_ text: String) {
        guard !synthesizer.isSpeaking else { return }
        let utterance = AVSpeechUtterance(string: text)
        utterance.voice = AVSpeechSynthesisVoice(language: "vi-VN")
        utterance.rate = AVSpeechUtteranceDefaultSpeechRate
        synthesizer.speak(utterance)
    }

    private func startLiveActivityIfSupported() {
        guard ActivityAuthorizationInfo().areActivitiesEnabled else { return }
        let attrs = RoadSenseActivityAttributes(vehicleClass: selectedVehicle)
        let state = RoadSenseActivityAttributes.ContentState(
            speedKmh: speedKmh,
            speedLimitKmh: speedLimitKmh,
            inUrban: inUrban,
            noOvertaking: noOvertaking,
            nextLabel: nil,
            nextDistanceM: nil,
            alertLevel: alertLevel
        )
        liveActivity = try? Activity.request(
            attributes: attrs,
            content: ActivityContent(state: state, staleDate: nil)
        )
    }

    private func updateLiveActivity(payload: WatchPayload) {
        guard let liveActivity else { return }
        let state = RoadSenseActivityAttributes.ContentState(
            speedKmh: payload.spd,
            speedLimitKmh: payload.lim,
            inUrban: payload.urb ?? false,
            noOvertaking: payload.ovt ?? false,
            nextLabel: payload.nxt?.k.labelVi,
            nextDistanceM: payload.nxt?.d,
            alertLevel: payload.lvl
        )
        Task {
            await liveActivity.update(ActivityContent(state: state, staleDate: nil))
        }
    }
}
