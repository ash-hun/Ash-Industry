// [test] 키체인에 저장하고 다시 읽기, 깨진 값 거절, 앱 파일에서 서명 조건 읽기.
import GatewayRules
import Security
import XCTest
@testable import AllowlistStore

final class AllowlistStoreTests: XCTestCase {
    private let service = "com.ash.desktop-gateway.test"

    private func wipe() {
        SecItemDelete([kSecClass: kSecClassGenericPassword, kSecAttrService: service] as CFDictionary)
    }

    override func setUp() { wipe() }
    override func tearDown() { wipe() }

    func testSaveTwiceKeepsTheLastList() throws {
        let store = AllowlistStore(service: service)
        XCTAssertEqual(try store.load(), [])
        var app = try identify(URL(fileURLWithPath: "/System/Applications/Notes.app"))
        XCTAssertEqual(app.actions, [.find])
        XCTAssertFalse(app.sendsText)
        try store.save([app])
        app.actions = [.find, .press]
        try store.save([app])
        try store.save([app])
        XCTAssertEqual(try store.load(), [app])
    }

    func testListSavedBeforeLiveViewStillLoadsWithItOff() throws {
        let old = #"[{"bundleID":"com.apple.Notes","name":"메모","requirement":"r","actions":["find"],"sendsText":true,"sites":[],"finalWords":[]}]"#
        let item: [CFString: Any] = [
            kSecClass: kSecClassGenericPassword, kSecAttrService: service, kSecAttrAccount: "allowlist", kSecValueData: Data(old.utf8),
        ]
        XCTAssertEqual(SecItemAdd(item as CFDictionary, nil), errSecSuccess)
        let app = try XCTUnwrap(try AllowlistStore(service: service).load().first)
        XCTAssertTrue(app.sendsText)
        XCTAssertFalse(app.showsLive)
    }

    func testBrokenListIsAnErrorNotAnEmptyList() {
        let item: [CFString: Any] = [
            kSecClass: kSecClassGenericPassword, kSecAttrService: service, kSecAttrAccount: "allowlist",
            kSecValueData: Data("x".utf8),
        ]
        XCTAssertEqual(SecItemAdd(item as CFDictionary, nil), errSecSuccess)
        XCTAssertThrowsError(try AllowlistStore(service: service).load())
    }

    func testIdentifyRefusesBlockedAndNonApps() {
        XCTAssertThrowsError(try identify(URL(fileURLWithPath: "/System/Applications/Utilities/Terminal.app")))
        XCTAssertThrowsError(try identify(URL(fileURLWithPath: "/tmp")))
    }
}
