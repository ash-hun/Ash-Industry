// [gateway/control] 손쉬운 사용 권한으로 앱을 열고, 요소를 읽고, 누르고, 글을 넣는다. 권한을 쓰는 유일한 곳이다.
import AppKit
import ApplicationServices
import GatewayRules
import Security

/// 마우스와 키보드 신호를 만들지 않는다. 요소에 직접 동작을 시키므로 Enter 나 단축키가 나갈 길이 없고,
/// 작업 중에 들어온 입력은 모두 사용자 것이다.
@MainActor
public final class AppDriver: AppDriving {
    private var found: [(ref: AXUIElement, name: String)] = []
    private var readAt = Date.distantPast
    /// 우리가 시킨 동작 때문에 앱이 스스로 앞으로 나왔을 수 있는 동안. 이때의 입력은 사용자가 보던 앱에 하던 것이다
    private var acting = false
    private var monitor: Any?
    /// 마지막으로 만진 창. HUD 에 보일 창을 고를 때 쓴다
    private var lastWindow: CGWindowID?
    private var lastWindowRef: AXUIElement?
    private let cursor = AgentCursor()
    private let outline = ButtonOutline()

    public init() {}

    nonisolated public func trusted() -> Bool { AXIsProcessTrusted() }

    nonisolated public func screenLocked() -> Bool { isScreenLocked() }

    nonisolated public func isBrowser(_ app: AllowedApp) -> Bool {
        let web = URL(string: "https://example.com")!
        return NSWorkspace.shared.urlsForApplications(toOpen: web)
            .contains { Bundle(url: $0)?.bundleIdentifier?.caseInsensitiveCompare(app.bundleID) == .orderedSame }
    }

    public func open(_ app: AllowedApp, url: URL?) async throws -> Int32 {
        guard let place = NSWorkspace.shared.urlForApplication(withBundleIdentifier: app.bundleID) else {
            throw Refusal("'\(app.name)' 이 설치돼 있지 않다")
        }
        let options = NSWorkspace.OpenConfiguration()
        // 사용자가 보던 화면을 그대로 둔다
        options.activates = false
        let running: NSRunningApplication
        if let url {
            running = try await NSWorkspace.shared.open([url], withApplicationAt: place, configuration: options)
        } else {
            running = try await NSWorkspace.shared.openApplication(at: place, configuration: options)
        }
        let pid = running.processIdentifier
        try verify(pid, app)
        let root = AXUIElementCreateApplication(pid)
        // 크로미엄으로 만든 앱은 이것을 켜야 화면 요소를 알려 준다. 모르는 앱은 무시한다
        AXUIElementSetAttributeValue(root, "AXManualAccessibility" as CFString, kCFBooleanTrue)
        if isBrowser(app) { AXUIElementSetAttributeValue(root, "AXEnhancedUserInterface" as CFString, kCFBooleanTrue) }
        for _ in 0..<50 where WindowFinder.windows(of: root).isEmpty { try await Task.sleep(for: .milliseconds(100)) }
        return pid
    }

    private func verify(_ pid: Int32, _ app: AllowedApp) throws {
        var code: SecCode?
        var requirement: SecRequirement?
        let who = [kSecGuestAttributePid: pid] as CFDictionary
        guard SecCodeCopyGuestWithAttributes(nil, who, [], &code) == errSecSuccess, let code,
              SecRequirementCreateWithString(app.requirement as CFString, [], &requirement) == errSecSuccess,
              let requirement, SecCodeCheckValidity(code, [], requirement) == errSecSuccess
        else { throw Refusal("'\(app.name)' 이 꺼졌거나 서명이 목록과 다르다") }
    }

    public func elements(of pid: Int32, app: AllowedApp) async throws -> [FoundElement] {
        try verify(pid, app)
        let reader = ElementReader(browser: isBrowser(app))
        readAt = Date()
        let (items, refs) = try reader.read(AXUIElementCreateApplication(pid))
        found = refs.map { ($0, AX.name($0)) }
        return items
    }

    private func element(_ handle: Int) throws -> AXUIElement {
        guard found.indices.contains(handle) else { throw Refusal("화면이 바뀌었다. 다시 찾는다") }
        let (ref, name) = found[handle]
        guard AX.name(ref) == name else { throw Refusal("화면이 바뀌었다. 다시 찾는다") }
        return ref
    }

    /// 화면을 읽는 동안 들어온 입력은 감시가 아직 전하지 못했을 수 있어 실행 직전에 직접 본다.
    private func checkUnused(_ target: AXUIElement) throws {
        var pid: pid_t = 0
        AXUIElementGetPid(target, &pid)
        guard Self.inFront(pid) else { return }
        let sinceRead = Date().timeIntervalSince(readAt)
        let used = [CGEventType.keyDown, .leftMouseDown, .rightMouseDown, .scrollWheel].contains {
            CGEventSource.secondsSinceLastEventType(.hidSystemState, eventType: $0) < sinceRead
        }
        guard !used else { throw Refusal("사용자가 방금 이 앱을 썼다. 이어서 할지 물어본다") }
    }

    public func press(_ handle: Int) async throws {
        let target = try element(handle)
        try checkUnused(target)
        let before = NSWorkspace.shared.frontmostApplication
        acting = true
        defer { acting = false }
        await cursor.press()
        try activate(target)
        try? await Task.sleep(for: .milliseconds(400))
        giveBack(before, insteadOf: target)
    }

    /// 새 창을 만들며 앞으로 나온 앱 대신 사용자가 보던 앱을 다시 앞에 둔다.
    private func giveBack(_ before: NSRunningApplication?, insteadOf target: AXUIElement) {
        var pid: pid_t = 0
        AXUIElementGetPid(target, &pid)
        guard let before, before.processIdentifier != pid, Self.inFront(pid) else { return }
        let app = AXUIElementCreateApplication(before.processIdentifier)
        AXUIElementSetAttributeValue(app, kAXFrontmostAttribute as CFString, kCFBooleanTrue)
    }

    private func activate(_ target: AXUIElement) throws {
        guard AX.bool(target, kAXEnabledAttribute) != false else { throw Refusal("지금은 누를 수 없는 버튼이다(꺼져 있음)") }
        if AX.actions(target).contains(kAXPressAction) {
            let status = AXUIElementPerformAction(target, kAXPressAction as CFString)
            // 누르자마자 창이 닫히거나 대화 상자가 뜨면 답이 늦는다. 눌리기는 했다
            guard status == .success || status == .cannotComplete else { throw Refusal("누르지 못했다(코드 \(status.rawValue))") }
        } else {
            guard AXUIElementSetAttributeValue(target, kAXSelectedAttribute as CFString, kCFBooleanTrue) == .success else {
                throw Refusal("고르지 못했다")
            }
        }
    }

    public func insert(_ text: String, into handle: Int) async throws {
        let target = try element(handle)
        try checkUnused(target)
        let before = AX.string(target, kAXValueAttribute) ?? ""
        // 이미 적힌 글을 덮어쓰지 않게 맨 끝에 넣는다
        var end = CFRange(location: before.utf16.count, length: 0)
        let moved = AXValueCreate(.cfRange, &end).map {
            AXUIElementSetAttributeValue(target, kAXSelectedTextRangeAttribute as CFString, $0) == .success
        } ?? false
        if moved || before.isEmpty {
            AXUIElementSetAttributeValue(target, kAXSelectedTextAttribute as CFString, text as CFString)
        }
        try await Task.sleep(for: .milliseconds(150))
        if before.isEmpty, (AX.string(target, kAXValueAttribute) ?? "").isEmpty {
            AXUIElementSetAttributeValue(target, kAXValueAttribute as CFString, text as CFString)
            try await Task.sleep(for: .milliseconds(150))
        }
        guard let after = AX.string(target, kAXValueAttribute), after != before else {
            throw Refusal("이 칸에는 글을 넣지 못했다. 사용자에게 직접 입력해 달라고 한다")
        }
    }

    public func approach(_ handle: Int, _ text: String) async throws {
        outline.close()
        let target = try element(handle)
        lastWindow = SpacePlacer.id(of: target) ?? lastWindow
        lastWindowRef = AX.value(target, kAXWindowAttribute).map { $0 as! AXUIElement } ?? lastWindowRef
        await cursor.move(to: target, text: text)
    }

    public func point(at handle: Int) async throws {
        await outline.show(around: try element(handle))
    }

    nonisolated public func mayRecord() -> Bool { CGPreflightScreenCaptureAccess() }

    public func pages(of pid: Int32, app: AllowedApp) async throws -> [OpenPage] {
        try verify(pid, app)
        let root = AXUIElementCreateApplication(pid)
        AXUIElementSetMessagingTimeout(root, 0.5)
        // 닫힌 창은 자리를 답하지 않는다. 창을 모두 뒤지는 일은 느려 다른 길이 없을 때만 한다
        let window = [lastWindowRef, AX.value(root, kAXMainWindowAttribute).map { $0 as! AXUIElement }]
            .compactMap { $0 }.first { AX.frame($0) != nil } ?? WindowFinder.windows(of: root).first
        guard let window else { return [] }
        lastWindowRef = window
        return PageReader.pages(in: window)
    }

    public func picture(of pid: Int32, app: AllowedApp, page: OpenPage?) async throws -> Data {
        try verify(pid, app)
        if let page {
            return try await WindowCamera.shoot(pid: pid, prefer: [], page: page) { [cursor] context, frame in
                cursor.draw(in: context, over: flipped(frame))
            }
        }
        let root = AXUIElementCreateApplication(pid)
        let main = AX.value(root, kAXMainWindowAttribute).flatMap { SpacePlacer.id(of: $0 as! AXUIElement) }
        return try await WindowCamera.shoot(pid: pid, prefer: [lastWindow, main].compactMap { $0 }) { [cursor] context, frame in
            cursor.draw(in: context, over: flipped(frame))
        }
    }

    private static func inFront(_ pid: Int32) -> Bool {
        NSWorkspace.shared.frontmostApplication?.processIdentifier == pid
    }

    public func watchUse(of pid: Int32, _ onUse: @escaping @Sendable (String) -> Void) async {
        await stopWatching()
        monitor = NSEvent.addGlobalMonitorForEvents(
            matching: [.keyDown, .leftMouseDown, .rightMouseDown, .otherMouseDown, .scrollWheel]
        ) { [weak self] event in
            // 무슨 키인지는 보지 않는다
            let how = event.type == .keyDown ? "키보드" : event.type == .scrollWheel ? "스크롤" : "클릭"
            if self?.acting == true { return }
            if event.type != .leftMouseDown { return Self.inFront(pid) ? onUse(how) : () }
            // 그 앱을 눌러 앞으로 가져온 클릭도 잡으려고 잠깐 뒤에 본다
            Task { @MainActor in
                try? await Task.sleep(for: .milliseconds(200))
                if self?.acting != true, Self.inFront(pid) { onUse(how) }
            }
        }
    }

    public func stopWatching() async {
        if let monitor { NSEvent.removeMonitor(monitor) }
        monitor = nil
        found = []
        lastWindow = nil
        lastWindowRef = nil
        cursor.hide(after: 1.5)
    }
}
