// [test] 승인, 멈춤, 시간과 횟수, 목록 변경, 마지막 버튼이 작업 흐름에서 지켜지는지.
import GatewayRules
import XCTest
@testable import TaskApproval

private final class World: AllowlistReading, OwnerChecking, AppDriving, ActionLogging, @unchecked Sendable {
    var apps = [AllowedApp(bundleID: "com.apple.Notes", name: "메모", requirement: "", actions: [.find, .press, .type])]
    var broken = false, isTrusted = true, locked = false, browser = false
    var answer = true, answerDelay = 0.0
    var asked: [String] = [], did: [String] = [], logged: [String] = []
    var screen = [
        FoundElement(handle: 0, kind: .button, labels: ["새로운 메모"]),
        FoundElement(handle: 1, kind: .button, labels: ["보내기"]),
        FoundElement(handle: 2, kind: .field, labels: ["본문"], multiline: true),
        FoundElement(handle: 3, kind: .text, labels: ["비밀 일기"]),
    ]
    var onUse: (@Sendable (String) -> Void)?
    var duringMove: (() async -> Void)?
    var duringRead: (() async -> Void)?
    var redraws = true
    var clock = Date(timeIntervalSince1970: 0)

    func load() throws -> [AllowedApp] {
        if broken { throw Refusal("목록을 읽지 못했다") }
        return apps
    }
    func confirm(_ reason: String) async -> Bool {
        asked.append(reason)
        if answerDelay > 0 { try? await Task.sleep(for: .seconds(answerDelay)) }
        return answer
    }
    func trusted() -> Bool { isTrusted }
    func screenLocked() -> Bool { locked }
    func isBrowser(_ app: AllowedApp) -> Bool { browser }
    func open(_ app: AllowedApp, url: URL?) async throws -> Int32 { did.append("open"); return 7 }
    func elements(of pid: Int32, app: AllowedApp) async throws -> [FoundElement] { await duringRead?(); return screen }
    func approach(_ handle: Int, _ text: String) async throws { await duringMove?() }
    func press(_ handle: Int) async throws {
        did.append("press \(handle)")
        if redraws { screen.append(FoundElement(handle: screen.count, kind: .text, labels: ["새 화면"])) }
    }
    func insert(_ text: String, into handle: Int) async throws { did.append("type \(handle)") }
    func point(at handle: Int) async throws { did.append("point \(handle)") }
    func watchUse(of pid: Int32, _ onUse: @escaping @Sendable (String) -> Void) async { self.onUse = onUse }
    func stopWatching() async { onUse = nil }
    var recordable = true
    var duringShot: (() async -> Void)?
    func mayRecord() -> Bool { recordable }
    var open: [OpenPage] = []
    var shown: [OpenPage?] = []
    func pages(of pid: Int32, app: AllowedApp) async throws -> [OpenPage] { open }
    func picture(of pid: Int32, app: AllowedApp, page: OpenPage?) async throws -> Data { shown.append(page); did.append("shot"); await duringShot?(); return Data([1]) }
    func record(task: String, app: String, action: String, target: String, result: String) {
        logged.append("\(action) \(target) \(result)")
    }
}

final class TaskServiceTests: XCTestCase {
    private let world = World()
    private var limits = TaskLimits()

    private func service() -> TaskService {
        let world = world
        return TaskService(list: world, owner: world, driver: world, log: world, limits: limits, now: { world.clock }, newID: { "t1" })
    }

    private func refused(_ expected: String, _ body: () async throws -> String, line: UInt = #line) async {
        do {
            let text = try await body()
            XCTFail("거절해야 한다: \(text)", line: line)
        } catch let refusal as Refusal {
            XCTAssertTrue(refusal.message.contains(expected), refusal.message, line: line)
        } catch { XCTFail("\(error)", line: line) }
    }

    func testStartAsksOnceAndSameRequestJoins() async throws {
        let tasks = service()
        let first = try await tasks.start(app: "메모", goal: "장보기 적기")
        let second = try await tasks.start(app: "메모", goal: "장보기 적기")
        XCTAssertTrue(first.contains("t1") && second.contains("t1"))
        XCTAssertEqual(world.asked.count, 1)
        XCTAssertTrue(world.asked[0].contains("메모") && world.asked[0].contains("장보기 적기"))
        await refused("다른 작업") { try await tasks.start(app: "메모", goal: "다른 일") }
    }

    func testSlowApprovalReturnsWaitingThenJoins() async throws {
        world.answerDelay = 0.5
        limits.waitSeconds = 0.1
        let tasks = service()
        let waiting = try await tasks.start(app: "메모", goal: "일")
        XCTAssertTrue(waiting.contains("승인 대기"))
        try await Task.sleep(for: .seconds(0.7))
        let joined = try await tasks.start(app: "메모", goal: "일")
        XCTAssertTrue(joined.contains("t1"))
        XCTAssertEqual(world.asked.count, 1)
    }

    func testDenialOpensNothingAndQuietsRepeats() async {
        world.answer = false
        let tasks = service()
        await refused("승인하지 않았다") { try await tasks.start(app: "메모", goal: "일") }
        await refused("방금 거절") { try await tasks.start(app: "메모", goal: "일") }
        XCTAssertEqual(world.asked.count, 1)
        XCTAssertEqual(world.did, [])
    }

    func testNothingIsAskedWhenNotReadyOrNotListed() async {
        let tasks = service()
        await refused("목록에 없다") { try await tasks.start(app: "Slack", goal: "일") }
        world.isTrusted = false
        await refused("권한") { try await tasks.start(app: "메모", goal: "일") }
        world.isTrusted = true
        world.locked = true
        await refused("잠겨") { try await tasks.start(app: "메모", goal: "일") }
        world.locked = false
        world.broken = true
        await refused("읽지 못했다") { try await tasks.start(app: "메모", goal: "일") }
        XCTAssertEqual(world.asked, [])
    }

    func testPressTypeAndFinalButton() async throws {
        let tasks = service()
        _ = try await tasks.start(app: "메모", goal: "일")
        _ = try await tasks.press(task: "t1", texts: ["새로운 메모"])
        _ = try await tasks.type(task: "t1", field: ["본문"], value: "우유")
        let send = try await tasks.press(task: "t1", texts: ["보내기"])
        XCTAssertTrue(send.0.contains("직접 눌러야") && !send.1)
        await refused("화면에 없다") { try await tasks.press(task: "t1", texts: ["비밀 일기"]).0 }
        XCTAssertEqual(world.did, ["open", "press 0", "type 2", "point 1"])
        XCTAssertFalse(world.logged.joined().contains("우유"))
    }

    func testRunDoesStepsInOrderAndFinishes() async throws {
        let tasks = service()
        _ = try await tasks.start(app: "메모", goal: "일")
        let text = try await tasks.run(task: "t1", steps: [Step(.press, ["새로운 메모"]), Step(.type, ["본문"], text: "우유")], finish: true)
        XCTAssertEqual(world.did, ["open", "press 0", "type 2"])
        XCTAssertTrue(text.contains("끝냈다"))
        await refused("멈췄다") { try await tasks.find(task: "t1", texts: ["본문"]) }
    }

    func testRunStopsAtTheFirstStepItMayNotDo() async throws {
        limits.appearSeconds = 0.1
        let tasks = service()
        _ = try await tasks.start(app: "메모", goal: "일")
        let last = Step(.press, ["새로운 메모"])
        let text = try await tasks.run(task: "t1", steps: [Step(.type, ["본문"], text: "가"), Step(.press, ["보내기"]), last], finish: true)
        XCTAssertTrue(text.contains("2번째") && text.contains("직접 눌러야"))
        await refused("1번째") { try await tasks.run(task: "t1", steps: [Step(.press, ["없는 것"]), last], finish: true) }
        await refused("1~10개") { try await tasks.run(task: "t1", steps: [], finish: true) }
        XCTAssertEqual(world.did, ["open", "type 2", "point 1"])
    }

    func testRunDoesNotTypeIntoTheOldScreen() async throws {
        limits.appearSeconds = 0.3
        world.redraws = false
        let tasks = service()
        _ = try await tasks.start(app: "메모", goal: "일")
        await refused("바뀌지 않아") {
            try await tasks.run(task: "t1", steps: [Step(.press, ["새로운 메모"]), Step(.type, ["본문"], text: "우유")], finish: true)
        }
        XCTAssertEqual(world.did, ["open", "press 0"])
    }

    func testRunWaitsForTheNextScreen() async throws {
        let tasks = service()
        _ = try await tasks.start(app: "메모", goal: "일")
        let field = world.screen.remove(at: 2)
        Task { [world] in
            try? await Task.sleep(for: .seconds(0.4))
            world.screen.append(field)
        }
        _ = try await tasks.run(task: "t1", steps: [Step(.type, ["본문"], text: "가")], finish: false)
        XCTAssertEqual(world.did, ["open", "type 2"])
    }

    func testLiveFrameOnlyForAShownAppWhileTheTaskRuns() async throws {
        let tasks = service()
        var frame = try await tasks.frame()
        XCTAssertEqual(frame.state, .idle)
        _ = try await tasks.start(app: "메모", goal: "일")
        frame = try await tasks.frame()
        XCTAssertEqual(frame, LiveFrame(.hidden, app: "메모"))
        world.apps[0].showsLive = true
        frame = try await tasks.frame()
        XCTAssertEqual(frame, LiveFrame(.live, app: "메모", image: Data([1])))
        world.recordable = false
        frame = try await tasks.frame()
        XCTAssertEqual(frame.state, .noPermission)
        world.recordable = true
        world.locked = true
        frame = try await tasks.frame()
        XCTAssertEqual(frame.state, .idle)
        world.locked = false
        world.clock += 3600
        frame = try await tasks.frame()
        XCTAssertEqual(frame.state, .idle)
        XCTAssertEqual(world.did, ["open", "shot"])
    }

    func testLiveFrameTakenWhileStoppingIsThrownAway() async throws {
        world.apps[0].showsLive = true
        let tasks = service()
        _ = try await tasks.start(app: "메모", goal: "일")
        world.duringShot = { await tasks.stop("test") }
        let frame = try await tasks.frame()
        XCTAssertEqual(frame, LiveFrame(.idle))
    }

    func testLiveFrameOfABrowserShowsOnlyTheAllowedPage() async throws {
        limits.pageSettleSeconds = 0
        world.browser = true
        world.apps[0].showsLive = true
        world.apps[0].sites = ["example.com"]
        func page(_ url: String) -> OpenPage {
            OpenPage(window: 1, windowSize: CGSize(width: 800, height: 600), url: URL(string: url), frame: CGRect(x: 0, y: 80, width: 800, height: 520))
        }
        let mine = page("https://example.com/a"), other = page("https://bank.net")
        let tasks = service()
        _ = try await tasks.start(app: "메모", goal: "일")
        world.open = [mine]
        var frame = try await tasks.frame()
        XCTAssertEqual(frame.state, .live)
        XCTAssertEqual(world.shown, [mine])
        world.open = [other]
        frame = try await tasks.frame()
        XCTAssertEqual(frame, LiveFrame(.browser, app: "메모"))
        XCTAssertEqual(world.shown.count, 1)
        // 찍는 사이 다른 탭으로 바뀌면 그 그림을 버린다
        world.open = [mine]
        world.duringShot = { [world] in world.open = [other] }
        frame = try await tasks.frame()
        XCTAssertEqual(frame, LiveFrame(.browser, app: "메모"))
    }

    func testScreenTextStaysUnlessAllowed() async throws {
        let tasks = service()
        _ = try await tasks.start(app: "메모", goal: "일")
        await refused("보내지 않도록") { try await tasks.read(task: "t1") }
        world.apps[0].sendsText = true
        let text = try await tasks.read(task: "t1")
        XCTAssertTrue(text.contains("비밀 일기"))
    }

    func testUsingTheAppStopsEvenMidAction() async throws {
        let tasks = service()
        _ = try await tasks.start(app: "메모", goal: "일")
        world.duringRead = { [world] in
            world.onUse?("키보드")
            try? await Task.sleep(for: .seconds(0.1))
        }
        await refused("멈췄다") { try await tasks.press(task: "t1", texts: ["새로운 메모"]).0 }
        XCTAssertEqual(world.did, ["open"])
        await refused("멈췄다") { try await tasks.find(task: "t1", texts: ["본문"]) }
    }

    func testStoppingWhileTheCursorMovesPreventsThePress() async throws {
        let tasks = service()
        _ = try await tasks.start(app: "메모", goal: "일")
        world.duringMove = { await tasks.setEnabled(false) }
        await refused("꺼 두었다") { try await tasks.press(task: "t1", texts: ["새로운 메모"]).0 }
        XCTAssertEqual(world.did, ["open"])
    }

    func testListChangeTimeAndCountEndPermission() async throws {
        limits.actions = 2
        let tasks = service()
        _ = try await tasks.start(app: "메모", goal: "일", minutes: 99)
        world.apps[0].actions = [.find]
        await refused("허용돼 있지 않다") { try await tasks.press(task: "t1", texts: ["새로운 메모"]).0 }
        _ = try await tasks.find(task: "t1", texts: ["본문"])
        await refused("다 썼다") { try await tasks.find(task: "t1", texts: ["본문"]) }
        _ = try await tasks.start(app: "메모", goal: "일", minutes: 99)
        world.clock += 15 * 60
        await refused("다 썼다") { try await tasks.find(task: "t1", texts: ["본문"]) }
    }

    func testTurningOffStopsAndFinishTwiceIsFine() async throws {
        let tasks = service()
        _ = try await tasks.start(app: "메모", goal: "일")
        await tasks.setEnabled(false)
        await refused("꺼 두었다") { try await tasks.press(task: "t1", texts: ["새로운 메모"]).0 }
        await tasks.setEnabled(true)
        _ = try await tasks.start(app: "메모", goal: "일")
        _ = try await tasks.finish(task: "t1")
        let again = try await tasks.finish(task: "t1")
        XCTAssertEqual(again, "이미 끝난 작업이다")
    }

    func testOtherSitesAreNotEvenListed() async throws {
        world.browser = true
        world.apps[0].sites = ["example.com"]
        world.screen = [
            FoundElement(handle: 0, kind: .button, labels: ["다음"], inBrowser: true, page: URL(string: "https://example.com")),
            FoundElement(handle: 1, kind: .button, labels: ["은행"], inBrowser: true, page: URL(string: "https://bank.net")),
        ]
        let tasks = service()
        await refused("허용 목록에 없다") { try await tasks.start(app: "메모", goal: "일", url: "https://bank.net") }
        _ = try await tasks.start(app: "메모", goal: "일", url: "https://example.com/a")
        _ = try await tasks.press(task: "t1", texts: ["다음"])
        await refused("화면에 없다") { try await tasks.find(task: "t1", texts: ["은행"]) }
        world.screen.removeFirst()
        await refused("허용 목록에 없다") { try await tasks.find(task: "t1", texts: ["은행"]) }
    }
}
