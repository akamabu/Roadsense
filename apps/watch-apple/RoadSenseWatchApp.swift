import SwiftUI

@main
struct RoadSenseWatchApp: App {
    @StateObject private var receiver = WatchSessionReceiver()

    var body: some Scene {
        WindowGroup {
            WatchDashboardView(receiver: receiver)
        }
    }
}
