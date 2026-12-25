// [gateway/app] 부품을 조립하고 메뉴 막대와 허용 목록 창을 띄운다.
import AllowlistStore
import AppControl
import AppKit
import ApplicationServices
import GatewayRules
import ScreenGuide
import SwiftUI
import TaskApproval

@MainActor
final class GatewayDelegate: NSObject, NSApplicationDelegate, NSMenuDelegate {
    private let model: AllowlistModel
    private let service: TaskService
    private let screen = ScreenReader()
    private let guide: GuideService
    private var item: NSStatusItem?
    private var window: NSWindow?
    private var enabled = true
    private let home = URL(fileURLWithPath: NSHomeDirectory() + "/.ash/desktop-gateway")

    override init() {
        guide = GuideService(screen: screen)
        let store = AllowlistStore()
        let owner = OwnerCheck()
        model = AllowlistModel(store: store, owner: owner)
        service = TaskService(
            list: store, owner: owner, driver: AppDriver(), log: ActionLog(file: home.appendingPathComponent("actions.jsonl"))
        )
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        try? FileManager.default.createDirectory(at: home, withIntermediateDirectories: true, attributes: [.posixPermissions: 0o700])
        model.openWindow = { [weak self] in self?.showList() }
        let router = RequestRouter(service: service, guide: guide) { [model] name in try await model.propose(name) }
        let server = SocketServer(path: home.appendingPathComponent("gateway.sock").path) { await router.reply(to: $0) }
        guard server.start() else {
            NSLog("desktop gateway is already running or the socket is not available")
            return NSApp.terminate(nil)
        }
        let item = NSStatusBar.system.statusItem(withLength: NSStatusItem.squareLength)
        item.button?.image = NSImage(systemSymbolName: "hand.point.up.left", accessibilityDescription: "Ash Desktop Gateway")
        item.menu = NSMenu()
        item.menu?.delegate = self
        self.item = item
        if screen.mayRecord() { Task.detached { [screen] in await screen.warmUp() } }
    }

    func menuNeedsUpdate(_ menu: NSMenu) {
        menu.removeAllItems()
        menu.addItem(withTitle: enabled ? "화면 조작 켜짐" : "화면 조작 꺼짐", action: nil, keyEquivalent: "")
        add(menu, enabled ? "멈추고 끄기" : "켜기", #selector(toggle))
        add(menu, "허용 앱 목록…", #selector(showList))
        if !AXIsProcessTrusted() { add(menu, "손쉬운 사용 권한 열기…", #selector(openPermission)) }
        if !screen.mayRecord() { add(menu, "화면 기록 권한 열기…", #selector(openRecording)) }
        menu.addItem(.separator())
        add(menu, "종료", #selector(quit))
    }

    private func add(_ menu: NSMenu, _ title: String, _ action: Selector) {
        menu.addItem(withTitle: title, action: action, keyEquivalent: "").target = self
    }

    @objc private func toggle() {
        enabled.toggle()
        let on = enabled
        item?.button?.appearsDisabled = !on
        Task {
            await service.setEnabled(on)
            await guide.setEnabled(on)
        }
    }

    @objc private func showList() {
        if window == nil {
            let window = NSWindow(contentViewController: NSHostingController(rootView: AllowlistView(model: model)))
            window.title = "Ash Desktop Gateway"
            window.isReleasedWhenClosed = false
            window.center()
            self.window = window
        }
        NSApp.activate()
        window?.makeKeyAndOrderFront(nil)
    }

    @objc private func openPermission() {
        NSWorkspace.shared.open(URL(string: "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility")!)
    }

    @objc private func openRecording() {
        CGRequestScreenCaptureAccess()
        NSWorkspace.shared.open(URL(string: "x-apple.systempreferences:com.apple.preference.security?Privacy_ScreenCapture")!)
    }

    @objc private func quit() { NSApp.terminate(nil) }
}

@main
enum GatewayMain {
    @MainActor
    static func main() {
        let app = NSApplication.shared
        let delegate = GatewayDelegate()
        app.delegate = delegate
        app.setActivationPolicy(.accessory)
        withExtendedLifetime(delegate) { app.run() }
    }
}
