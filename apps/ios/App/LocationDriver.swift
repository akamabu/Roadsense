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
    @Published var wetRoad: Bool = false
    @Published var currentLane: Int? = nil
    @Published var safeDistanceM: Int? = nil
    @Published var onElevatedWay: Bool = false
    @Published var roadLayer: Int = 0
    @Published var coastDown: NativeCoastDownAdvisory? = nil
    @Published var averageSpeedZone: NativeAverageSpeedZone? = nil
    @Published var nextAlert: WatchNextAlert? = nil
    @Published var mirrorHud: Bool = false
    @Published var quietWatchOnly: Bool = false
    @Published var lastScorecard: NativeTripScorecard? = nil
    @Published var anonymizedGpx: String? = nil
    @Published var quickPinCount: Int = 0

    private let locationManager = CLLocationManager()
    private let synthesizer = AVSpeechSynthesizer()
    private let watchBridge = WatchConnectivityBridge()
    private let quickPinRepo = QuickPinRepository(fileURL: QuickPinRepository.defaultFileURL())
    private var engine: RoadSenseEngineBridge?
    private var backgroundSession: CLBackgroundActivitySession?
    private var liveActivity: Activity<RoadSenseActivityAttributes>?
    private var lastLocation: CLLocation?

    override init() {
        super.init()
        locationManager.delegate = self
        locationManager.activityType = .automotiveNavigation
        locationManager.desiredAccuracy = kCLLocationAccuracyBestForNavigation
        locationManager.allowsBackgroundLocationUpdates = true
        watchBridge.activate()
        quickPinCount = (try? quickPinRepo.loadAll().count) ?? 0
    }

    func loadCorridor(roadsJson: String, signsJson: String) {
        do {
            let newEngine = try RoadSenseEngineBridge(
                roadsJson: roadsJson,
                signsJson: signsJson,
                vehicleClass: selectedVehicle,
                initialUrban: inUrban
            )
            try? newEngine.setWetRoad(wetRoad)
            try? newEngine.setLane(currentLane)
            engine = newEngine
            statusText = "Đã nạp dữ liệu đường bộ (\(RoadSenseEngineBridge.libraryVersion))"
        } catch {
            statusText = error.localizedDescription
        }
    }

    func setVehicle(_ vehicleClass: String) {
        selectedVehicle = vehicleClass
        try? engine?.setVehicle(vehicleClass)
    }

    func setWetRoad(_ wet: Bool) {
        wetRoad = wet
        try? engine?.setWetRoad(wet)
    }

    func setLane(_ lane: Int?) {
        currentLane = lane
        try? engine?.setLane(lane)
    }

    func startFreeDrive() {
        locationManager.requestAlwaysAuthorization()
        backgroundSession = CLBackgroundActivitySession()
        locationManager.startUpdatingLocation()
        isDriving = true
        lastScorecard = nil
        anonymizedGpx = nil
        statusText = "Đang lái tự do (CLBackgroundActivitySession)"
        startLiveActivityIfSupported()
    }

    func stopFreeDrive() {
        locationManager.stopUpdatingLocation()
        backgroundSession?.invalidate()
        backgroundSession = nil
        isDriving = false
        finishAndBuildScorecard()
        statusText = "Đã dừng"
        Task {
            await liveActivity?.end(nil, dismissalPolicy: .immediate)
            liveActivity = nil
        }
    }

    func finishAndBuildScorecard() {
        guard let engine else { return }
        lastScorecard = try? engine.tripScorecard()
        anonymizedGpx = try? engine.exportAnonymizedGpx(trimEndsM: 300.0)
    }

    func recordQuickPin(kind: String, note: String = "") {
        let loc = lastLocation
        let draft = QuickPinDraft(
            timestampMs: Int64(Date().timeIntervalSince1970 * 1000.0),
            lat: loc?.coordinate.latitude ?? 21.0285,
            lon: loc?.coordinate.longitude ?? 105.8542,
            bearingDeg: Int((loc?.course ?? 0.0).rounded()),
            speedKmh: speedKmh,
            kind: kind,
            suggestedValue: kind == "speed_limit" ? speedLimitKmh : nil,
            note: note
        )
        try? quickPinRepo.append(draft)
        quickPinCount = (try? quickPinRepo.loadAll().count) ?? quickPinCount + 1
        statusText = "Đã lưu Quick Pin (\(kind)) chờ làm mờ & kiểm duyệt"
    }

    nonisolated func locationManager(_ manager: CLLocationManager, didUpdateLocations locations: [CLLocation]) {
        guard let loc = locations.last else { return }
        Task { @MainActor in
            self.processLocation(loc)
        }
    }

    private func processLocation(_ loc: CLLocation) {
        lastLocation = loc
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
        safeDistanceM = result.envelope.state.safeDistanceM
        onElevatedWay = result.envelope.state.onElevatedWay ?? false
        roadLayer = result.envelope.state.roadLayer ?? 0
        averageSpeedZone = result.envelope.state.averageSpeedZone
        coastDown = result.envelope.alert?.coastDown
        nextAlert = result.watchPayload.nxt
        alertLevel = result.watchPayload.lvl

        watchBridge.push(payload: result.watchPayload)
        updateLiveActivity(payload: result.watchPayload)

        guard !quietWatchOnly else { return }
        if let spoken = result.envelope.alert?.spokenSummaryVi, !spoken.isEmpty, alertLevel >= 2 {
            speakVietnamese(spoken)
        } else if alertLevel >= 3, let limit = speedLimitKmh {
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
