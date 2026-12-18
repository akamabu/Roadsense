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
}
