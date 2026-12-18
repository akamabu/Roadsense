// swift-tools-version: 5.9
import PackageDescription

let package = Package(
    name: "RoadSenseKit",
    platforms: [
        .iOS(.v17),
        .watchOS(.v10),
        .macOS(.v13)
    ],
    products: [
        .library(
            name: "RoadSenseKit",
            targets: ["RoadSenseKit"]
        )
    ],
    targets: [
        .systemLibrary(
            name: "CRoadSenseFFI",
            path: "Sources/CRoadSenseFFI"
        ),
        .target(
            name: "RoadSenseKit",
            dependencies: ["CRoadSenseFFI"]
        ),
        .testTarget(
            name: "RoadSenseKitTests",
            dependencies: ["RoadSenseKit"]
        )
    ]
)
