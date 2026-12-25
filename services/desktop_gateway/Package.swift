// swift-tools-version:5.9
// 화면 조작 게이트웨이. 손쉬운 사용 권한은 이 앱만 갖고, 허용 여부는 전부 이 안에서 정한다.
import PackageDescription

let package = Package(
    name: "desktop-gateway",
    platforms: [.macOS(.v14)],
    targets: [
        .target(name: "GatewayRules"),
        .target(name: "AllowlistStore", dependencies: ["GatewayRules"]),
        .target(name: "TaskApproval", dependencies: ["GatewayRules"]),
        .target(name: "ScreenGuide", dependencies: ["GatewayRules"]),
        .target(name: "AppControl", dependencies: ["GatewayRules"]),
        .executableTarget(
            name: "GatewayApp", dependencies: ["GatewayRules", "AllowlistStore", "TaskApproval", "ScreenGuide", "AppControl"]
        ),
        .testTarget(name: "GatewayRulesTests", dependencies: ["GatewayRules"]),
        .testTarget(name: "AllowlistStoreTests", dependencies: ["GatewayRules", "AllowlistStore"]),
        .testTarget(name: "TaskApprovalTests", dependencies: ["GatewayRules", "TaskApproval"]),
        .testTarget(name: "ScreenGuideTests", dependencies: ["GatewayRules", "ScreenGuide"]),
    ]
)
