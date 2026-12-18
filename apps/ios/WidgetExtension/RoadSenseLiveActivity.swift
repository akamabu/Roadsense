import ActivityKit
import RoadSenseKit
import SwiftUI
import WidgetKit

struct RoadSenseLiveActivityWidget: Widget {
    var body: some WidgetConfiguration {
        ActivityConfiguration(for: RoadSenseActivityAttributes.self) { context in
            HStack(spacing: 12) {
                VStack(alignment: .leading) {
                    Text("\(context.state.speedKmh) km/h")
                        .font(.title2.bold())
                        .foregroundColor(.white)
                    if let next = context.state.nextLabel, let dist = context.state.nextDistanceM {
                        Text("\(next) • \(dist) m")
                            .font(.caption)
                            .foregroundColor(.yellow)
                    }
                }
                Spacer()
                ZStack {
                    Circle()
                        .fill(Color.white)
                        .overlay(Circle().stroke(Color.red, lineWidth: 4))
                        .frame(width: 44, height: 44)
                    Text(context.state.speedLimitKmh.map(String.init) ?? "--")
                        .font(.headline.bold())
                        .foregroundColor(.black)
                }
            }
            .padding()
            .activityBackgroundTint(context.state.alertLevel >= 3 ? Color.red.opacity(0.85) : Color.black)
        } dynamicIsland: { context in
            DynamicIsland {
                DynamicIslandExpandedRegion(.leading) {
                    Text("\(context.state.speedKmh) km/h")
                        .font(.headline)
                }
                DynamicIslandExpandedRegion(.trailing) {
                    Text(context.state.speedLimitKmh.map { "Giới hạn \($0)" } ?? "--")
                        .font(.headline)
                }
                DynamicIslandExpandedRegion(.bottom) {
                    if let next = context.state.nextLabel, let dist = context.state.nextDistanceM {
                        Text("\(next) phía trước \(dist) m")
                            .font(.caption)
                    }
                }
            } compactLeading: {
                Text("\(context.state.speedKmh)")
                    .foregroundColor(context.state.alertLevel >= 3 ? .red : .white)
            } compactTrailing: {
                Text(context.state.speedLimitKmh.map(String.init) ?? "--")
                    .foregroundColor(.red)
            } minimal: {
                Text(context.state.speedLimitKmh.map(String.init) ?? "--")
            }
        }
        .supplementalActivityFamilies([.small])
    }
}
