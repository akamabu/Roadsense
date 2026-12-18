import Foundation

#if canImport(ActivityKit)
import ActivityKit

/// Live Activity dùng chung cho Lock Screen / Dynamic Island iPhone và Smart Stack trên watchOS 10+.
public struct RoadSenseActivityAttributes: ActivityAttributes {
    public struct ContentState: Codable, Hashable {
        public var speedKmh: Int
        public var speedLimitKmh: Int?
        public var inUrban: Bool
        public var noOvertaking: Bool
        public var nextLabel: String?
        public var nextDistanceM: Int?
        public var alertLevel: Int

        public init(
            speedKmh: Int,
            speedLimitKmh: Int?,
            inUrban: Bool,
            noOvertaking: Bool,
            nextLabel: String?,
            nextDistanceM: Int?,
            alertLevel: Int
        ) {
            self.speedKmh = speedKmh
            self.speedLimitKmh = speedLimitKmh
            self.inUrban = inUrban
            self.noOvertaking = noOvertaking
            self.nextLabel = nextLabel
            self.nextDistanceM = nextDistanceM
            self.alertLevel = alertLevel
        }
    }

    public var vehicleClass: String

    public init(vehicleClass: String) {
        self.vehicleClass = vehicleClass
    }
}
#endif
