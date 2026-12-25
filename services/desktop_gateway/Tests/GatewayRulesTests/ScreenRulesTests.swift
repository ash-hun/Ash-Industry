// [test] 창 고르기, 비밀 앱, 글자 찾기, 가림, 브라우저에서 보일 자리.
import XCTest
@testable import GatewayRules

private func win(_ app: String, _ id: UInt32, bundle: String = "", frame: CGRect = CGRect(x: 0, y: 0, width: 800, height: 600), visible: Bool = true) -> ScreenWindow {
    ScreenWindow(app: app, bundleID: bundle, id: id, frame: frame, visible: visible)
}

private func line(_ text: String, _ y: Double, x: Double = 0, width: Double = 0.2) -> TextLine {
    TextLine(text, CGRect(x: x, y: y, width: width, height: 0.02))
}

final class ScreenRulesTests: XCTestCase {
    private func choose(_ windows: [ScreenWindow], _ app: String = "", exclude: [String] = []) throws -> String {
        try chooseWindow(windows, app: app, exclude: exclude, skip: []).app
    }

    func testChooseSkipsTheHudAndMatchesTheAppName() throws {
        let windows = [win("Ash Industry", 3), win("Safari", 2), win("시스템 설정", 1, visible: false)]
        XCTAssertEqual(try choose(windows), "Safari")
        XCTAssertEqual(try choose(windows, "시스템"), "시스템 설정")
        XCTAssertThrowsError(try choose(windows, "메모")) { error in
            XCTAssertFalse((error as? Refusal)?.message.contains("Safari") ?? true)
        }
    }

    func testSecretAppsAreNotRead() {
        for (window, asked) in [(win("1Password 8", 1), "1password"), (win("암호", 1), ""),
                                (win("ホゲ", 1, bundle: "com.apple.Passwords"), ""), (win("카카오톡", 1), "")] {
            XCTAssertThrowsError(try choose([window, win("Safari", 2)], asked, exclude: ["카카오톡"]), window.app)
        }
    }

    func testFindPrefersSameThenContainingThenSimilar() {
        let lines = [line("다크 모드는 밤에 좋다", 0.1), line("다크", 0.5), line("키브드", 0.7)]
        let same = findText(lines, ["다크 모드", "다크"])
        XCTAssertEqual(same.map(\.text), ["다크"])
        XCTAssertEqual(same[0].at.y, 0.51, accuracy: 0.001)
        XCTAssertEqual(findText(lines, ["다크모드"]).map(\.exact), [true])
        XCTAssertEqual(findText(lines, ["키보드"]).map(\.exact), [false])
        XCTAssertEqual(findText([line("야간 모드", 0.1), line("로그인", 0.2), line("끄기", 0.3)], ["다크 모드", "로그아웃", "켜기", " "]), [])
    }

    func testFindGoesTopDownAndAimsInsideAJoinedLine() {
        XCTAssertEqual(findText([line("Goals", 0.9), line("goals", 0.2)], ["GOALS"]).map { ($0.at.y * 100).rounded() }, [21, 91])
        XCTAssertEqual(findText([line("가나 다라 마바", 0, width: 0.6)], ["가나"])[0].at.x, 0.1, accuracy: 0.001)
    }

    func testOnlyWindowsInFrontCover() {
        let target = win("A", 5)
        let windows = [win("Front", 9, frame: CGRect(x: 0, y: 0, width: 100, height: 100)), target, win("Back", 1)]
        XCTAssertTrue(isCovered(windows, target, at: CGPoint(x: 50, y: 50)))
        XCTAssertFalse(isCovered(windows, target, at: CGPoint(x: 500, y: 500)))
    }

    func testFullScreenStripsAreReadWithTheirBody() throws {
        func piece(_ id: UInt32, _ y: Double, _ height: Double) -> ScreenWindow {
            win("Chrome", id, frame: CGRect(x: 0, y: y, width: 1920, height: height))
        }
        // 실측한 전체 화면 크롬의 창. 앞에 있는 순서
        let windows = [piece(1, 0, 41), piece(2, 41, 47), piece(3, 0, 124), piece(4, 88, 992)]
        let whole = try chooseWindow(windows, app: "chrome", exclude: [], skip: [])
        XCTAssertEqual(whole.id, 4)
        XCTAssertEqual(whole.frame, CGRect(x: 0, y: 0, width: 1920, height: 1080))
        XCTAssertEqual(Set(whole.parts), [1, 2, 3, 4])
        XCTAssertFalse(isCovered(windows, whole, at: CGPoint(x: 100, y: 20)))
        XCTAssertTrue(isCovered([win("Front", 9, frame: CGRect(x: 0, y: 0, width: 200, height: 200))] + windows, whole, at: CGPoint(x: 100, y: 20)))
    }

    func testOrdinaryWindowsAreNotJoined() throws {
        let front = win("A", 1, frame: CGRect(x: 0, y: 30, width: 800, height: 600))
        let back = win("A", 2, frame: CGRect(x: 0, y: 60, width: 800, height: 600))
        XCTAssertEqual(joined([front, back], front), front)
        XCTAssertEqual(joined([front, back], back), back)
    }

    func testPointerLabelIsOneShortLine() {
        XCTAssertEqual(pointerLabel("  다크\n모드 "), "다크 모드")
        XCTAssertEqual(pointerLabel(" "), "여기")
        XCTAssertEqual(pointerLabel(String(repeating: "가", count: 99)).count, 24)
    }

    func testShownPageIsAllowedAndNotOverlapped() {
        func page(_ url: String?, _ x: Double, _ width: Double) -> OpenPage {
            OpenPage(window: 1, windowSize: CGSize(width: 800, height: 600), url: url.flatMap(URL.init(string:)), frame: CGRect(x: x, y: 80, width: width, height: 500))
        }
        let mine = page("https://example.com", 0, 500), side = page("https://bank.net", 500, 300)
        XCTAssertEqual(shownPage([side, mine], sites: ["example.com"]), mine)
        XCTAssertNil(shownPage([mine, page(nil, 400, 200)], sites: ["example.com"]))
        XCTAssertNil(shownPage([side], sites: ["example.com"]))
        XCTAssertNil(shownPage([page("https://example.com", 0, 0)], sites: ["example.com"]))
    }
}
