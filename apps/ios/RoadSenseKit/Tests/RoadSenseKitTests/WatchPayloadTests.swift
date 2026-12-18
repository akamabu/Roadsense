import XCTest
@testable import RoadSenseKit

final class WatchPayloadTests: XCTestCase {
    func testEncodeDecodeAndTargetBudget() throws {
        let payload = WatchPayload(
            spd: 82,
            lim: 80,
            urb: false,
            ovt: false,
            nxt: WatchNextAlert(k: .cam, d: 350, lim: 80),
            lvl: 2
        )
        let data = try payload.encodeMinified()
        XCTAssertLessThan(data.count, WatchPayload.targetByteBudget)
        let decoded = try WatchPayload.decode(from: data)
        XCTAssertEqual(decoded, payload)
    }

    func testRejectsOutOfBoundsFields() {
        let badSpeed = WatchPayload(spd: 299, lim: 80, lvl: 0)
        XCTAssertThrowsError(try badSpeed.validate())

        let badLevel = WatchPayload(spd: 50, lim: 60, lvl: 4)
        XCTAssertThrowsError(try badLevel.validate())
    }

    func testHapticThrottleMinimum100msSpacing() {
        var throttle = HapticThrottle()
        XCTAssertEqual(throttle.evaluate(level: 2, nowSeconds: 10.000, locationSessionActive: true), .directionDown)
        // Dưới 100 ms -> chặn rung
        XCTAssertEqual(throttle.evaluate(level: 3, nowSeconds: 10.050, locationSessionActive: true), .none)
        // Sau > 100 ms lên cấp 3 -> phát retry
        XCTAssertEqual(throttle.evaluate(level: 3, nowSeconds: 10.200, locationSessionActive: true), .retry)
    }

    func testLiveRustFFIBridgeSpeedRulesAndProcessFix() throws {
        XCTAssertEqual(RoadSenseEngineBridge.libraryVersion, "0.1.0")
        XCTAssertEqual(
            RoadSenseEngineBridge.defaultSpeedLimitKmh(
                vehicleClass: "car_light",
                roadType: "dual_or_oneway_multilane",
                inUrban: true
            ),
            60
        )
        XCTAssertEqual(
            RoadSenseEngineBridge.defaultSpeedLimitKmh(
                vehicleClass: "car_light",
                roadType: "motorway",
                inUrban: false
            ),
            120
        )

        let roadsJson = """
        {
          "type": "FeatureCollection",
          "features": [{
            "type": "Feature",
            "geometry": {"type": "LineString", "coordinates": [[106.7000, 10.8000], [106.7000, 10.8200]]},
            "properties": {"osm_way": 1001, "highway": "primary", "oneway": false, "is_dual_carriageway": true}
          }]
        }
        """
        let signsJson = """
        {"type": "FeatureCollection", "features": []}
        """
        let bridge = try RoadSenseEngineBridge(
            roadsJson: roadsJson,
            signsJson: signsJson,
            vehicleClass: "car_light",
            initialUrban: false
        )

        let r1 = try bridge.processFix(
            timestampMs: 1_000,
            lat: 10.8050,
            lon: 106.7000,
            speedKmh: 85.0,
            headingDeg: 0.0,
            accuracyM: 5.0
        )
        XCTAssertEqual(r1.envelope.state.speedLimitKmh, 90)
        XCTAssertLessThan(r1.envelope.watchPayloadBytes, WatchPayload.targetByteBudget)
        XCTAssertEqual(r1.watchPayload.spd, 85)

        try bridge.setVehicle("heavy")
        let r2 = try bridge.processFix(
            timestampMs: 2_000,
            lat: 10.8055,
            lon: 106.7000,
            speedKmh: 85.0,
            headingDeg: 0.0,
            accuracyM: 5.0
        )
        XCTAssertEqual(r2.envelope.state.speedLimitKmh, 80)
        XCTAssertEqual(r2.watchPayload.lvl, 3)
        XCTAssertEqual(r2.envelope.state.safeDistanceM, 70)

        XCTAssertNil(RoadSenseEngineBridge.safeDistanceM(speedKmh: 50, wetRoad: false))
        XCTAssertEqual(RoadSenseEngineBridge.safeDistanceM(speedKmh: 100, wetRoad: false), 70)
        XCTAssertEqual(RoadSenseEngineBridge.safeDistanceM(speedKmh: 100, wetRoad: true), 95)

        try bridge.setLane(1)
        try bridge.setWetRoad(true)
        let r3 = try bridge.processFix(
            timestampMs: 3_000,
            lat: 10.8060,
            lon: 106.7000,
            speedKmh: 85.0,
            headingDeg: 0.0,
            accuracyM: 5.0
        )
        XCTAssertEqual(r3.envelope.state.wetRoad, true)
        XCTAssertEqual(r3.envelope.state.currentLane, 1)
        XCTAssertEqual(r3.envelope.state.safeDistanceM, 95)
    }

    func testTactileHapticAlphabetPatterns() {
        var throttle = HapticThrottle()
        XCTAssertEqual(
            throttle.evaluateTactile(level: 2, nextKind: .cam, nowSeconds: 10.0, locationSessionActive: true),
            .cameraTriple
        )
        // Throttle < 100 ms -> không nuốt chuyển cấp lên vượt tốc
        XCTAssertEqual(
            throttle.evaluateTactile(level: 3, nextKind: nil, nowSeconds: 10.05, locationSessionActive: true),
            .none
        )
        XCTAssertEqual(
            throttle.evaluateTactile(level: 3, nextKind: nil, nowSeconds: 10.20, locationSessionActive: true),
            .overspeedDouble
        )
        // Hạ cấp -> softSingle 1 lần
        XCTAssertEqual(
            throttle.evaluateTactile(level: 1, nextKind: .urbE, nowSeconds: 11.0, locationSessionActive: true),
            .softSingle
        )
    }

    func testElevatedAntiJumpPerLaneSpeedAndTripScorecard() throws {
        let roadsJson = """
        {
          "type": "FeatureCollection",
          "features": [
            {
              "type": "Feature",
              "geometry": {"type": "LineString", "coordinates": [[105.7850, 21.0000], [105.7850, 21.0160]]},
              "properties": {
                "osm_way": 801,
                "highway": "trunk",
                "oneway": true,
                "lanes": 3,
                "is_dual_carriageway": true,
                "layer": 1,
                "bridge": true,
                "maxspeed": 80,
                "maxspeed_lanes": [80, 80, 60],
                "name": "Vành đai 3 trên cao"
              }
            },
            {
              "type": "Feature",
              "geometry": {"type": "LineString", "coordinates": [[105.78495, 21.0000], [105.78495, 21.0160]]},
              "properties": {
                "osm_way": 802,
                "highway": "primary",
                "oneway": true,
                "lanes": 3,
                "is_dual_carriageway": true,
                "layer": 0,
                "bridge": false,
                "maxspeed": 50,
                "name": "Khuất Duy Tiến"
              }
            }
          ]
        }
        """
        let signsJson = """
        {"type": "FeatureCollection", "features": []}
        """
        let bridge = try RoadSenseEngineBridge(
            roadsJson: roadsJson,
            signsJson: signsJson,
            vehicleClass: "car_light",
            initialUrban: false
        )

        try bridge.setLane(1)
        let first = try bridge.processFix(
            timestampMs: 1_797_580_800_000,
            lat: 21.00050,
            lon: 105.78500,
            speedKmh: 76.0,
            headingDeg: 0.0,
            accuracyM: 4.0
        )
        XCTAssertEqual(first.envelope.state.matchedWay, 801)
        XCTAssertEqual(first.envelope.state.roadLayer, 1)
        XCTAssertEqual(first.envelope.state.onElevatedWay, true)
        XCTAssertEqual(first.envelope.state.speedLimitKmh, 80)

        // Đổi sang làn 3 trên cầu vượt (maxspeed_lanes[2] = 60 km/h) với độ lệch GPS nhẹ sang Tây
        try bridge.setLane(3)
        var lastResult = first
        for step in 1...12 {
            let lat = 21.00050 + Double(step) * (0.01000 / 12.0)
            lastResult = try bridge.processFix(
                timestampMs: 1_797_580_800_000 + Int64(step * 4_000),
                lat: lat,
                lon: 105.78496,
                speedKmh: 76.0,
                headingDeg: 0.0,
                accuracyM: 4.0
            )
            XCTAssertEqual(lastResult.envelope.state.matchedWay, 801)
            XCTAssertEqual(lastResult.envelope.state.speedLimitKmh, 60)
        }
        XCTAssertEqual(lastResult.watchPayload.lvl, 3)
        XCTAssertEqual(lastResult.envelope.alert?.level, "Overspeed")

        let scorecard = try bridge.tripScorecard()
        XCTAssertGreaterThan(scorecard.totalDistanceM, 800)
        XCTAssertGreaterThanOrEqual(scorecard.overspeedEvents, 1)
        XCTAssertFalse(scorecard.summaryVi.isEmpty)

        let gpx = try bridge.exportAnonymizedGpx(trimEndsM: 300.0)
        XCTAssertTrue(gpx.contains("<gpx version=\"1.1\""))
        XCTAssertFalse(gpx.contains("21.00050"))
        XCTAssertFalse(gpx.contains("21.01050"))
    }

    func testQuickPinDraftPersistenceAndPrivacyGuard() throws {
        let tmpDir = FileManager.default.temporaryDirectory
            .appendingPathComponent("rs-quickpin-\(UUID().uuidString)", isDirectory: true)
        defer { try? FileManager.default.removeItem(at: tmpDir) }

        let repo = QuickPinRepository(fileURL: tmpDir.appendingPathComponent("quick_pins.json"))
        let draft = QuickPinDraft(
            id: "ios-pin-1",
            timestampMs: 1_797_580_800_000,
            lat: 21.005,
            lon: 105.785,
            bearingDeg: 365,
            speedKmh: 62,
            kind: "speed_camera",
            suggestedValue: 60,
            note: "Nút giao Khuất Duy Tiến"
        )
        XCTAssertEqual(draft.bearingDeg, 5)

        try repo.append(draft)
        let loaded = try repo.loadAll()
        XCTAssertEqual(loaded, [draft])

        XCTAssertThrowsError(
            try QuickPinRepository.buildModerationPayload(pin: draft, facesAndPlatesBlurred: false)
        ) { err in
            XCTAssertEqual(err as? QuickPinError, .privacyBlurRequired)
        }

        let payload = try QuickPinRepository.buildModerationPayload(pin: draft, facesAndPlatesBlurred: true)
        XCTAssertEqual(payload["kind"] as? String, "speed_camera")
        XCTAssertEqual(payload["source"] as? String, "user_report")
        XCTAssertEqual(payload["value"] as? Int, 60)
    }
}
