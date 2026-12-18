import SwiftUI

@main
struct RoadSenseApp: App {
    @StateObject private var driver = LocationDriver()

    var body: some Scene {
        WindowGroup {
            FreeDriveView(driver: driver)
        }
    }
}
