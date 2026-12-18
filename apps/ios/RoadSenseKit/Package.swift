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
        .target(
            name: "CRoadSenseFFI",
            publicHeadersPath: "include"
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
