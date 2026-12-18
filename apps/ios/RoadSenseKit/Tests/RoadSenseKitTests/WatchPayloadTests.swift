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
}
