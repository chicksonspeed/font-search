// swift-tools-version: 5.10
import PackageDescription

let package = Package(
    name: "FontSearch",
    platforms: [.macOS(.v14)],
    targets: [
        .executableTarget(
            name: "FontSearch",
            path: "Sources/FontSearch"
        )
    ]
)
