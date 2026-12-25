// [test] 글자를 찾은 자리에 포인터를 두고, 못 찾거나 가렸으면 화면 내용 없이 거절하는지.
import GatewayRules
import XCTest
@testable import ScreenGuide

private final class Screen: ScreenReading, @unchecked Sendable {
    var open = [ScreenWindow(app: "시스템 설정", id: 2, frame: CGRect(x: 100, y: 100, width: 400, height: 300))]
    var later: [ScreenWindow]?
    var locked = false, recordable = true
    var reads = 0
    var shown: [String] = []

    func screenLocked() -> Bool { locked }
    func mayRecord() -> Bool { recordable }
    func windows() async -> [ScreenWindow] { reads > 0 ? later ?? open : open }
    func lines(in window: ScreenWindow) async throws -> [TextLine] {
        reads += 1
        return [("다크", 0.5, 0.4), ("비밀 메모", 0, 0.1), ("켬", 0, 0.2), ("켬", 0, 0.6)]
            .map { TextLine($0.0, CGRect(x: $0.1, y: $0.2, width: 0.2, height: 0.2)) }
    }
    func showPointer(at point: CGPoint, label: String) async { shown.append("\(label) \(Int(point.x.rounded())) \(Int(point.y.rounded()))") }
    func hidePointer() async -> Bool {
        defer { shown = [] }
        return !shown.isEmpty
    }
}

final class GuideServiceTests: XCTestCase {
    private let screen = Screen()
    private lazy var guide = GuideService(screen: screen)

    private func point(_ texts: [String], app: String = "", nth: Int = 1) async throws -> String {
        try await guide.point(texts: texts, app: app, nth: nth, exclude: [], skip: [])
    }

    private func refused(_ expected: String, _ texts: [String], app: String = "", nth: Int = 1, line: UInt = #line) async {
        do {
            let text = try await point(texts, app: app, nth: nth)
            XCTFail("거절해야 한다: \(text)", line: line)
        } catch let refusal as Refusal {
            XCTAssertTrue(refusal.message.contains(expected), refusal.message, line: line)
            XCTAssertFalse(refusal.message.contains("비밀") || refusal.message.contains("Safari"), refusal.message, line: line)
        } catch { XCTFail("\(error)", line: line) }
    }

    func testPointsAtTheTextEvenIfTheWindowMoved() async throws {
        screen.later = [ScreenWindow(app: "시스템 설정", id: 2, frame: CGRect(x: 500, y: 100, width: 400, height: 300))]
        let told = try await point(["다크 모드", "다크"])
        XCTAssertTrue(told.contains("시스템 설정") && told.contains("'다크'") && !told.contains("비밀"))
        XCTAssertEqual(screen.shown, ["다크 740 250"])
    }

    func testNthPicksOneAndClearTwiceIsFine() async throws {
        let told = try await point(["켬"], nth: 2)
        XCTAssertTrue(told.contains("2곳"))
        XCTAssertEqual(screen.shown, ["켬 140 310"])
        await refused("2곳", ["켬"], nth: 3)
        await refused("2곳", ["켬"], nth: 0)
        let first = await guide.clear(), second = await guide.clear()
        XCTAssertEqual([first, second], ["지웠다", "띄운 포인터가 없다"])
    }

    func testRefusesWithoutTellingWhatIsOnTheScreen() async {
        await refused("보이지 않는다", ["로그아웃"])
        await refused("1~8개", [])
        screen.later = []
        screen.reads = 0
        await refused("사라졌다", ["다크"])
        screen.later = [ScreenWindow(app: "Safari", id: 9, frame: CGRect(x: 0, y: 0, width: 900, height: 900))] + screen.open
        screen.reads = 0
        await refused("가린다", ["다크"])
        XCTAssertEqual(screen.shown, [])
    }

    func testDoesNotReadWhenItMayNot() async {
        screen.open[0].visible = false
        await refused("화면에 없다", ["다크"], app: "시스템")
        screen.locked = true
        await refused("잠겨", ["다크"])
        screen.locked = false
        screen.recordable = false
        await refused("화면 기록 권한", ["다크"])
        screen.recordable = true
        await guide.setEnabled(false)
        await refused("꺼 두었다", ["다크"])
        XCTAssertEqual(screen.reads, 0)
    }
}
