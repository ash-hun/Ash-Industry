// [gateway/approval] 작업 하나를 승인받아 열고, 동작마다 목록, 시간, 중지를 다시 본 뒤 실행한다.
import Foundation
import GatewayRules

public struct TaskLimits: Sendable {
    public var defaultMinutes = 5
    public var maxMinutes = 15
    public var actions = 100
    /// MCP 호출 상한(30초)보다 짧게 기다린다. 넘으면 승인 대기로 답하고 같은 요청으로 이어 기다린다
    public var waitSeconds = 25.0
    /// 거절한 뒤 바로 다시 묻지 못하게 막는 시간
    public var quietSeconds = 60.0
    public var steps = 10
    /// 묶음 하나에 쓰는 시간. MCP 호출 상한(30초) 안에 어디까지 했는지 답해야 한다
    public var runSeconds = 20.0
    /// 누른 뒤 새 화면이 그려질 때까지 이름을 다시 찾아보는 시간
    public var appearSeconds = 2.0
    /// 브라우저 창을 찍고 주소를 다시 보기까지 기다리는 시간
    public var pageSettleSeconds = 0.1
    public init() {}
}

public struct Step: Decodable, Sendable {
    public enum Kind: String, Decodable, Sendable { case press, type }
    public var kind: Kind
    public var names: [String]
    public var text: String?
    public var nth: Int?

    public init(_ kind: Kind, _ names: [String], text: String? = nil, nth: Int? = nil) {
        self.kind = kind
        self.names = names
        self.text = text
        self.nth = nth
    }
}

public actor TaskService {
    struct Job: Equatable {
        var bundleID: String
        var goal: String
        var url: String
    }

    struct Active {
        var id: String
        var job: Job
        var name: String
        var pid: Int32
        var endsAt: Date
        var actionsLeft: Int
    }

    private let list: AllowlistReading
    private let owner: OwnerChecking
    private let driver: AppDriving
    private let log: ActionLogging
    private let limits: TaskLimits
    private let now: @Sendable () -> Date
    private let newID: @Sendable () -> String
    private var active: Active?
    /// 마지막으로 읽은 화면
    private var screen: [FoundElement] = []
    private var pending: Job?
    private var failure: Refusal?
    private var quietUntil = Date.distantPast
    private var enabled = true
    private var busy = false

    public init(
        list: AllowlistReading, owner: OwnerChecking, driver: AppDriving, log: ActionLogging,
        limits: TaskLimits = TaskLimits(), now: @escaping @Sendable () -> Date = { Date() },
        newID: @escaping @Sendable () -> String = { String(UUID().uuidString.prefix(8)).lowercased() }
    ) {
        self.list = list
        self.owner = owner
        self.driver = driver
        self.log = log
        self.limits = limits
        self.now = now
        self.newID = newID
    }

    public func start(app name: String, goal: String, minutes: Int = 0, url: String = "") async throws -> String {
        try checkReady()
        let app = try findAllowed(name, in: try list.load())
        let purpose = goal.split(whereSeparator: \.isWhitespace).joined(separator: " ")
        guard !purpose.isEmpty, purpose.count <= 120 else { throw Refusal("할 일은 1~120자로 적는다") }
        let page = try checkedURL(url, app: app)
        let job = Job(bundleID: app.bundleID, goal: purpose, url: url)
        if let active {
            guard active.job == job else { throw Refusal("다른 작업이 도는 중이다. finish_app_task 로 끝내고 시작한다") }
            return started(active)
        }
        if let pending {
            guard pending == job else { throw Refusal("다른 작업의 승인을 기다리는 중이다") }
        } else {
            guard now() >= quietUntil else { throw Refusal("사용자가 방금 거절했다. 다시 묻지 말고 사용자에게 말로 확인한다") }
            let span = min(max(minutes == 0 ? limits.defaultMinutes : minutes, 1), limits.maxMinutes)
            pending = job
            failure = nil
            Task { await self.ask(job, app: app, page: page, minutes: span) }
        }
        let deadline = Date().addingTimeInterval(limits.waitSeconds)
        while pending == job, Date() < deadline { try? await Task.sleep(for: .milliseconds(100)) }
        if let active, active.job == job { return started(active) }
        if pending == job { return "승인 대기 중이다. 사용자에게 Mac 의 확인 창을 봐 달라고 하고, 같은 인자로 start_app_task 를 다시 부른다" }
        throw failure ?? Refusal("작업을 시작하지 못했다")
    }

    private func ask(_ job: Job, app: AllowedApp, page: URL?, minutes: Int) async {
        defer { pending = nil }
        let site = page?.host.map { " (\($0))" } ?? ""
        let agreed = await owner.confirm("'\(app.name)'\(site) 앱을 \(minutes)분 동안 조작하도록 허용합니다. 요청한 일: \(job.goal)")
        guard agreed else {
            quietUntil = now().addingTimeInterval(limits.quietSeconds)
            failure = Refusal("사용자가 승인하지 않았다")
            log.record(task: "-", app: app.name, action: "start", target: "", result: "denied")
            return
        }
        do {
            // 묻는 사이 목록에서 빠지거나 멈췄을 수 있다
            try checkReady()
            let current = try findAllowed(app.bundleID, in: try list.load())
            let pid = try await driver.open(current, url: page)
            let task = Active(
                id: newID(), job: job, name: current.name, pid: pid,
                endsAt: now().addingTimeInterval(Double(minutes) * 60), actionsLeft: limits.actions
            )
            active = task
            await driver.watchUse(of: pid) { [weak self] how in
                guard let self else { return }
                Task { await self.stop("사용자가 그 앱을 썼다(\(how))", only: task.id) }
            }
            log.record(task: task.id, app: task.name, action: "start", target: "", result: "approved")
        } catch let refusal as Refusal {
            failure = refusal
        } catch {
            failure = Refusal("앱을 열지 못했다")
        }
    }

    public func find(task id: String, texts: [String]) async throws -> String {
        try await act(id, .find, "find", texts.first ?? "") { app, pid in
            guard let found = matching(try await self.usable(pid, app), texts: texts) else { throw Self.missing }
            return "'\(found.text)' 이 \(found.hits.count)곳에 있다. \(listed(found.hits))"
        }
    }

    /// 여러 동작을 차례로 한다. 검사는 동작마다 따로 하고, 하나라도 막히면 거기서 멈추고 어디까지 했는지 알린다.
    public func run(task id: String, steps: [Step], finish: Bool) async throws -> String {
        guard !steps.isEmpty, steps.count <= limits.steps else { throw Refusal("동작은 한 번에 1~\(limits.steps)개다") }
        var done: [String] = []
        let end = Date().addingTimeInterval(limits.runSeconds)
        func halted(_ why: String) -> String {
            let before = done.isEmpty ? "아무것도 하지 않았다." : "한 것: \(done.joined(separator: " / "))."
            return "\(done.count + 1)번째 동작에서 멈췄다. \(before) 멈춘 까닭: \(why) 한 것은 다시 하지 않는다"
        }
        var pressed = false
        for step in steps {
            guard Date() < end else { throw Refusal(halted("시간이 다 됐다.")) }
            do {
                let (text, acted) = try await perform(step, id, afterPress: pressed)
                guard acted else { return halted(text) }
                done.append(text)
                pressed = step.kind == .press
            } catch let refusal as Refusal {
                throw Refusal(halted(refusal.message + "."))
            }
        }
        if finish { _ = try await self.finish(task: id) }
        return done.joined(separator: " / ") + (finish ? " / 작업을 끝냈다" : "")
    }

    private func perform(_ step: Step, _ id: String, afterPress: Bool) async throws -> (String, Bool) {
        let before = afterPress ? screen : nil
        let end = Date().addingTimeInterval(limits.appearSeconds)
        while true {
            do {
                switch step.kind {
                case .press: return try await press(task: id, texts: step.names, nth: step.nth ?? 0)
                case .type: return (try await type(task: id, field: step.names, value: step.text ?? "", nth: step.nth ?? 0, after: before), true)
                }
            } catch let refusal as Refusal where refusal == Self.missing && Date() < end {
                try await Task.sleep(for: .milliseconds(250))
            }
        }
    }

    /// 누른 결과가 그려지기 전에 입력하면 그 전 화면(열려 있던 메모 등)에 들어간다. 화면이 바뀌고 멎을 때까지 기다린다.
    private func waitForChange(_ pid: Int32, _ app: AllowedApp, from before: [FoundElement]) async throws {
        let end = Date().addingTimeInterval(limits.appearSeconds)
        var last = before
        while Date() < end {
            _ = try await usable(pid, app)
            let now = screen
            if now != before, now == last { return }
            last = now
            try await Task.sleep(for: .milliseconds(100))
        }
        // 계속 움직이는 화면은 바뀌기만 했으면 된다
        guard last != before else { throw Refusal("누른 뒤 화면이 바뀌지 않아 입력하지 않았다") }
    }

    private static let missing = Refusal("그 이름이 화면에 없다")

    /// 돌려주는 값은 설명과, 실제로 눌렀는지다. 사용자가 누를 버튼이면 가리키기만 하고 false 다.
    func press(task id: String, texts: [String], nth: Int = 0) async throws -> (String, Bool) {
        var acted = true
        let text = try await act(id, .press, "press", texts.first ?? "") { app, pid in
            let targets = try await self.usable(pid, app).filter { $0.kind != .text && $0.kind != .field }
            let (text, element) = try self.one(targets, texts, nth)
            switch try judgePress(element, app: app) {
            case .press:
                // idempotent: 켜고 끄는 버튼은 두 번 누르면 되돌아간다. 같은 요청을 거르려면 호출마다 번호를 받는다
                try await self.driver.approach(element.handle, "Jarvis")
                try self.stillRunning(id)
                try await self.driver.press(element.handle)
                return "'\(text)' \(element.kind.rawValue)을(를) 눌렀다"
            case .pointOnly:
                try await self.driver.approach(element.handle, "직접 눌러 주세요")
                try await self.driver.point(at: element.handle)
                acted = false
                return "'\(text)' 은 사용자가 직접 눌러야 하는 버튼이라 누르지 않고 가리켰다. 사용자에게 확인하고 눌러 달라고 한다"
            }
        }
        return (text, acted)
    }

    func type(task id: String, field texts: [String], value: String, nth: Int = 0, after: [FoundElement]? = nil) async throws -> String {
        try await act(id, .type, "type", texts.first ?? "") { app, pid in
            if let after { try await self.waitForChange(pid, app, from: after) }
            let fields = try await self.usable(pid, app).filter { $0.kind == .field }
            let (text, element) = try self.one(fields, texts, nth)
            try checkType(value, into: element, app: app)
            try await self.driver.approach(element.handle, "Jarvis 입력 중")
            try self.stillRunning(id)
            try await self.driver.insert(value, into: element.handle)
            return "'\(text)' 칸에 \(value.count)자를 입력했다. 보내지는 않았다"
        }
    }

    public func read(task id: String) async throws -> String {
        try await act(id, .find, "read", "") { app, pid in
            guard app.sendsText else { throw Refusal("'\(app.name)' 은 화면 글을 모델에 보내지 않도록 설정돼 있다") }
            let all = try await self.usable(pid, app).filter { !$0.secure }
            var seen = Set<String>()
            let lines = all.flatMap(\.labels).filter { seen.insert($0).inserted }
            return String(lines.joined(separator: "\n").prefix(12_000))
        }
    }

    /// 승인된 작업이 도는 동안에만, 보이기로 한 앱의 창만 준다. HUD 만 부르고 MCP 도구로는 내지 않는다.
    public func frame() async throws -> LiveFrame {
        guard let task = active, enabled, !driver.screenLocked() else { return LiveFrame(.idle) }
        guard now() < task.endsAt else {
            await stop("limit", only: task.id)
            return LiveFrame(.idle)
        }
        let app = try findAllowed(task.job.bundleID, in: try list.load())
        guard app.showsLive else { return LiveFrame(.hidden, app: app.name) }
        guard driver.mayRecord() else { return LiveFrame(.noPermission, app: app.name) }
        let browser = driver.isBrowser(app)
        // 브라우저는 탭과 주소에 다른 사이트가 비쳐, 허용한 사이트의 페이지 자리만 준다
        let page = browser ? shownPage(try await driver.pages(of: task.pid, app: app), sites: app.sites) : nil
        if browser, page == nil { return LiveFrame(.browser, app: app.name) }
        let image = try await driver.picture(of: task.pid, app: app, page: page)
        if let page {
            // 찍는 사이 탭이 바뀌었으면 버린다. 주소는 그림보다 조금 늦게 바뀔 수 있어 잠깐 뒤에 본다
            try await Task.sleep(for: .seconds(limits.pageSettleSeconds))
            let after = shownPage(try await driver.pages(of: task.pid, app: app), sites: app.sites)
            guard after?.window == page.window, after?.frame == page.frame else { return LiveFrame(.browser, app: app.name) }
        }
        // 찍는 사이 작업이 멈췄으면 버린다
        guard active?.id == task.id else { return LiveFrame(.idle) }
        return LiveFrame(.live, app: app.name, image: image)
    }

    public func finish(task id: String) async throws -> String {
        guard let active, active.id == id else { return "이미 끝난 작업이다" }
        await stop("finished", only: id)
        return "'\(active.name)' 작업을 끝냈다"
    }

    public func allowedApps() throws -> String {
        let apps = try list.load().filter { !isBlocked($0.bundleID) }
        guard !apps.isEmpty else { return "허용한 앱이 없다. request_app 으로 요청한다" }
        let names: [AppAction: String] = [.find: "찾기", .press: "누르기", .type: "입력"]
        return apps.map { app in
            let can = AppAction.allCases.filter(app.actions.contains).compactMap { names[$0] }.joined(separator: ", ")
            let sites = app.sites.isEmpty ? "" : ", 사이트 \(app.sites.joined(separator: " "))"
            return "\(app.name): \(can), 화면 글 \(app.sendsText ? "읽을 수 있음" : "읽을 수 없음")\(sites)"
        }.joined(separator: "\n")
    }

    public func stop(_ reason: String, only id: String? = nil) async {
        guard let task = active, id == nil || task.id == id else { return }
        active = nil
        await driver.stopWatching()
        log.record(task: task.id, app: task.name, action: "stop", target: "", result: reason)
    }

    /// 메뉴 막대의 켜고 끄기. 끄면 도는 작업도 멈추고 새 작업을 받지 않는다.
    public func setEnabled(_ on: Bool) async {
        enabled = on
        if !on { await stop("사용자가 껐다") }
    }

    public func currentTask() -> String? { active.map { "\($0.name): \($0.job.goal)" } }

    private func checkReady() throws {
        guard enabled else { throw Refusal("사용자가 화면 조작을 꺼 두었다") }
        guard driver.trusted() else {
            throw Refusal("게이트웨이에 손쉬운 사용 권한이 없다. 시스템 설정 > 개인정보 보호 및 보안 > 손쉬운 사용에서 Ash Desktop Gateway 를 켜 달라고 한다")
        }
        guard !driver.screenLocked() else { throw Refusal("화면이 잠겨 있다") }
    }

    private func checkedURL(_ raw: String, app: AllowedApp) throws -> URL? {
        guard !raw.isEmpty else { return nil }
        guard driver.isBrowser(app) else { throw Refusal("url 은 브라우저에만 준다") }
        let url = URL(string: raw)
        try checkSite(url, sites: app.sites)
        return url
    }

    private func started(_ task: Active) -> String {
        "작업 \(task.id) 을 시작했다. 앱: \(task.name). 남은 시간 \(max(0, Int(task.endsAt.timeIntervalSince(now()))))초."
            + " 사용자가 그 앱을 직접 쓰면 멈춘다. 다른 앱은 써도 된다"
    }

    private func stillRunning(_ id: String) throws {
        try checkReady()
        guard let active, active.id == id else { throw Refusal("작업이 멈췄다. 사용자에게 이어서 할지 물어본다") }
    }

    private func usable(_ pid: Int32, _ app: AllowedApp) async throws -> [FoundElement] {
        let all = try await driver.elements(of: pid, app: app)
        screen = all
        guard driver.isBrowser(app) else { return all }
        // 허용하지 않은 사이트는 무엇이 있는지도 알려 주지 않는다. 끼워 넣은 다른 사이트의 틀도 자기 주소로 본다
        let allowed = all.filter { (try? checkSite($0.page, sites: app.sites)) != nil }
        if allowed.isEmpty { try checkSite(all.first { $0.page != nil }?.page, sites: app.sites) }
        return allowed
    }

    private func one(_ elements: [FoundElement], _ texts: [String], _ nth: Int) throws -> (String, FoundElement) {
        guard let found = matching(elements, texts: texts) else { throw Self.missing }
        return (found.text, try pickOne(found.hits, text: found.text, nth: nth))
    }

    private func act(
        _ id: String, _ action: AppAction, _ name: String, _ target: String,
        _ body: (AllowedApp, Int32) async throws -> String
    ) async throws -> String {
        try stillRunning(id)
        guard let task = active else { throw Refusal("작업이 멈췄다") }
        guard !busy else { throw Refusal("앞 동작이 아직 끝나지 않았다") }
        guard now() < task.endsAt, task.actionsLeft > 0 else {
            await stop("limit", only: id)
            throw Refusal("승인한 시간이나 횟수를 다 썼다. 더 하려면 새로 시작해 승인받는다")
        }
        busy = true
        defer { busy = false }
        active?.actionsLeft -= 1
        do {
            let app = try findAllowed(task.job.bundleID, in: try list.load())
            guard app.actions.contains(action) else { throw Refusal("'\(app.name)' 에는 이 동작이 허용돼 있지 않다") }
            let result = try await body(app, task.pid)
            log.record(task: id, app: app.name, action: name, target: target, result: "ok")
            return result
        } catch let refusal as Refusal {
            log.record(task: id, app: task.name, action: name, target: target, result: "refused")
            throw refusal
        }
    }
}
