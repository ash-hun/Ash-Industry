// [test] 금지 앱, 사이트, 이름 찾기, 마지막 버튼, 입력 규칙.
import XCTest
@testable import GatewayRules

private func element(_ labels: String..., kind: FoundElement.Kind = .button, dialog: Bool = false, secure: Bool = false,
                     multiline: Bool = false, page: String? = nil) -> FoundElement {
    FoundElement(handle: 0, kind: kind, labels: labels, secure: secure, inDialog: dialog, multiline: multiline,
                 inBrowser: page != nil, page: page.flatMap(URL.init(string:)))
}

private let notes = AllowedApp(bundleID: "com.apple.Notes", name: "메모", requirement: "anchor apple")

final class GatewayRulesTests: XCTestCase {
    func testBlockedAppsCannotBeUsedEvenIfListed() {
        for id in ["com.apple.Terminal", "com.microsoft.VSCode", "com.1password.1password", "com.trycua.driver", "com.ash.desktop-gateway", "com.apple.systempreferences", ""] {
            XCTAssertTrue(isBlocked(id), id)
        }
        XCTAssertFalse(isBlocked("com.apple.Notes"))
        let terminal = AllowedApp(bundleID: "com.apple.Terminal", name: "터미널", requirement: "")
        XCTAssertThrowsError(try findAllowed("터미널", in: [terminal]))
    }

    func testFindAllowedNeedsTheWholeName() throws {
        XCTAssertEqual(try findAllowed(" 메모 ", in: [notes]), notes)
        XCTAssertEqual(try findAllowed("com.apple.notes", in: [notes]), notes)
        XCTAssertThrowsError(try findAllowed("메", in: [notes]))
    }

    func testSiteHostRejectsLocalAndLookalikes() {
        XCTAssertEqual(siteHost("https://Mail.Example.com/a?b"), "mail.example.com")
        for bad in ["http://example.com", "localhost", "https://127.0.0.1:7777", "nas.local", "https://a@example.com", "", "javascript:alert(1)"] {
            XCTAssertNil(siteHost(bad), bad)
        }
        XCTAssertNoThrow(try checkSite(URL(string: "https://www.example.com/x"), sites: ["example.com"]))
        for bad in ["https://example.com.evil.net", "https://notexample.com", "http://example.com"] {
            XCTAssertThrowsError(try checkSite(URL(string: bad), sites: ["example.com"]), bad)
        }
        XCTAssertThrowsError(try checkSite(nil, sites: ["example.com"]))
    }

    func testMatchingPrefersExactNameAndAsksWhenAmbiguous() throws {
        let all = [element("새로운 메모"), element("메모"), element("메모")]
        let found = try XCTUnwrap(matching(all, texts: ["없음", "메모"]))
        XCTAssertEqual(found.hits.count, 2)
        XCTAssertThrowsError(try pickOne(found.hits, text: "메모", nth: 0))
        XCTAssertThrowsError(try pickOne(found.hits, text: "메모", nth: 3))
        XCTAssertNoThrow(try pickOne(found.hits, text: "메모", nth: 2))
        XCTAssertNil(matching(all, texts: [" ", "삭제"]))
    }

    func testPicksTheObviousOneWithoutAsking() throws {
        let button = element("새로운 메모"), row = element("새로운 메모", kind: .row)
        var off = element("새로운 메모", kind: .menu)
        off.enabled = false
        let menu = element("새로운 메모", kind: .menu)
        XCTAssertEqual(try pickOne([row, button, menu, off], text: "", nth: 0), button)
        XCTAssertEqual(try pickOne([row, row, menu, off], text: "", nth: 0), menu)
        XCTAssertThrowsError(try pickOne([row, row], text: "", nth: 0))
        XCTAssertThrowsError(try pickOne([button, button], text: "", nth: 0))
        var cursor = element("본문", kind: .field)
        cursor.focused = true
        XCTAssertEqual(try pickOne([element("본문", kind: .field), cursor], text: "", nth: 0), cursor)
    }

    func testListTellsSameNamesApart() {
        var field = element("본문", kind: .field)
        field.notes = ["맨 앞 창", "커서 있음"]
        var menu = element("새로운 메모", kind: .menu)
        menu.notes = ["'파일' 메뉴"]
        XCTAssertEqual(listed([field, menu]), "1: 입력 칸, 창 가운데, 맨 앞 창, 커서 있음 / 2: 메뉴, '파일' 메뉴")
    }

    func testFinalButtonsAreOnlyPointedAt() throws {
        for label in ["보내기", "메시지 전송", "Send now", "휴지통으로 이동", "Delete…", "결제하기"] {
            XCTAssertEqual(try judgePress(element(label), app: notes), .pointOnly, label)
        }
        // 보이는 이름은 평범해도 설명에 드러나면 누르지 않는다
        XCTAssertEqual(try judgePress(element("다음", "Submit order"), app: notes), .pointOnly)
        for label in ["새로운 메모", "Sender list", "굵게", "Posture"] {
            XCTAssertEqual(try judgePress(element(label), app: notes), .press, label)
        }
        var strict = notes
        strict.finalWords = ["마무리"]
        XCTAssertEqual(try judgePress(element("마무리 하기"), app: strict), .pointOnly)
    }

    func testDialogsOnlyAllowBackingOut() throws {
        XCTAssertEqual(try judgePress(element("확인", dialog: true), app: notes), .pointOnly)
        XCTAssertEqual(try judgePress(element("취소", dialog: true), app: notes), .press)
    }

    func testBrowserElementsFollowTheirOwnPage() {
        var browser = notes
        browser.sites = ["example.com"]
        XCTAssertNoThrow(try judgePress(element("다음", page: "https://example.com"), app: browser))
        XCTAssertThrowsError(try judgePress(element("다음", page: "https://evil.net"), app: browser))
    }

    func testTypingRules() {
        let field = element("제목", kind: .field)
        XCTAssertNoThrow(try checkType("안녕", into: field, app: notes))
        XCTAssertNoThrow(try checkType("가\n나", into: element("본문", kind: .field, multiline: true), app: notes))
        XCTAssertThrowsError(try checkType("가\n나", into: field, app: notes))
        XCTAssertThrowsError(try checkType("암호", into: element("암호", kind: .field, secure: true), app: notes))
        XCTAssertThrowsError(try checkType("가", into: element("제목"), app: notes))
        XCTAssertThrowsError(try checkType("", into: field, app: notes))
        XCTAssertThrowsError(try checkType("a\u{1B}[A", into: field, app: notes))
        XCTAssertThrowsError(try checkType(String(repeating: "가", count: maxTypedCharacters + 1), into: field, app: notes))
    }
}
