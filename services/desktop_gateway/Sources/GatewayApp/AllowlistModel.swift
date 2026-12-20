// [gateway/app] 허용 목록 화면의 상태. 고친 것은 본인 확인을 거쳐 저장할 때만 적용된다.
import AllowlistStore
import AppKit
import Foundation
import GatewayRules
import TaskApproval

@MainActor
final class AllowlistModel: ObservableObject {
    @Published var draft: [AllowedApp] = []
    @Published var proposed: Set<String> = []
    @Published var message = ""
    @Published private(set) var saved: [AllowedApp] = []
    private let store: AllowlistStore
    private let owner: OwnerChecking
    var openWindow: () -> Void = {}

    init(store: AllowlistStore, owner: OwnerChecking) {
        self.store = store
        self.owner = owner
        reload()
    }

    var changed: Bool { draft != saved }

    func reload() {
        do {
            saved = try store.load()
            message = ""
        } catch {
            message = (error as? Refusal)?.message ?? "목록을 읽지 못했다"
        }
        draft = saved
        proposed = []
    }

    func add(_ url: URL) {
        do {
            let app = try identify(url)
            if !draft.contains(where: { $0.bundleID == app.bundleID }) { draft.append(app) }
            message = ""
        } catch {
            message = (error as? Refusal)?.message ?? "앱을 읽지 못했다"
        }
    }

    /// Jarvis 의 요청. 화면에 올려 둘 뿐 저장하지 않는다.
    func propose(_ name: String) throws -> String {
        let wanted = name.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !wanted.isEmpty else { throw Refusal("앱 이름이 비었다") }
        guard let url = locate(wanted) else { throw Refusal("'\(wanted)' 앱을 찾지 못했다") }
        let app = try identify(url)
        if saved.contains(where: { $0.bundleID == app.bundleID }) { return "'\(app.name)' 은 이미 허용 목록에 있다" }
        if !draft.contains(where: { $0.bundleID == app.bundleID }) { draft.append(app) }
        proposed.insert(app.bundleID)
        openWindow()
        return "'\(app.name)' 추가를 요청했다. 사용자가 게이트웨이 창에서 허용할 동작을 고르고 저장해야 쓸 수 있다"
    }

    private func locate(_ name: String) -> URL? {
        if let url = NSWorkspace.shared.urlForApplication(withBundleIdentifier: name) { return url }
        if let app = NSWorkspace.shared.runningApplications.first(where: {
            $0.activationPolicy == .regular && $0.localizedName?.localizedCaseInsensitiveCompare(name) == .orderedSame
        }) { return app.bundleURL }
        let files = FileManager.default
        let folders = ["/Applications", "/System/Applications", "/System/Applications/Utilities", NSHomeDirectory() + "/Applications"]
        for folder in folders {
            let items = (try? files.contentsOfDirectory(atPath: folder)) ?? []
            for item in items where item.hasSuffix(".app") {
                let path = folder + "/" + item
                let shown = files.displayName(atPath: path).replacingOccurrences(of: ".app", with: "")
                if [shown, String(item.dropLast(4))].contains(where: { $0.localizedCaseInsensitiveCompare(name) == .orderedSame }) {
                    return URL(fileURLWithPath: path)
                }
            }
        }
        return nil
    }

    func save() async {
        for index in draft.indices {
            draft[index].sites.removeAll(where: \.isEmpty)
            draft[index].finalWords.removeAll(where: \.isEmpty)
        }
        for app in draft {
            if let bad = app.sites.first(where: { siteHost($0) == nil }) {
                message = "'\(bad)' 은 사이트로 쓸 수 없다. mail.example.com 처럼 적는다"
                return
            }
        }
        // 확인하는 사이 목록이 바뀌어도 사용자가 본 것을 저장한다
        let wanted = draft
        let names = wanted.map(\.name).joined(separator: ", ")
        guard await owner.confirm("화면 조작 허용 목록을 바꿉니다. 허용하는 앱: \(names.isEmpty ? "없음" : names)") else {
            message = "저장하지 않았다"
            return
        }
        do {
            try store.save(wanted)
            saved = wanted
            proposed = []
            // 처음 켤 때 macOS 가 화면 기록 권한을 묻고 설정 목록에 이 앱을 올린다
            if wanted.contains(where: \.showsLive), !CGPreflightScreenCaptureAccess() { CGRequestScreenCaptureAccess() }
            message = draft == wanted ? "저장했다" : "저장했다. 그 뒤 바뀐 것은 다시 저장한다"
        } catch {
            message = (error as? Refusal)?.message ?? "저장하지 못했다"
        }
    }
}
