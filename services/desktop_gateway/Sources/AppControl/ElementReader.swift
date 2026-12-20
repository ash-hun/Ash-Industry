// [gateway/control] 앱의 창과 메뉴를 훑어 이름 있는 요소를 모은다.
import ApplicationServices
import Foundation
import GatewayRules

enum AX {
    static func value(_ element: AXUIElement, _ name: String) -> CFTypeRef? {
        var out: CFTypeRef?
        return AXUIElementCopyAttributeValue(element, name as CFString, &out) == .success ? out : nil
    }

    static func string(_ element: AXUIElement, _ name: String) -> String? { value(element, name) as? String }
    static func bool(_ element: AXUIElement, _ name: String) -> Bool? { value(element, name) as? Bool }
    static func list(_ element: AXUIElement, _ name: String) -> [AXUIElement] { value(element, name) as? [AXUIElement] ?? [] }

    static func name(_ element: AXUIElement) -> String {
        [kAXRoleAttribute, kAXTitleAttribute, kAXDescriptionAttribute].map { string(element, $0) ?? "" }.joined(separator: "|")
    }

    static func actions(_ element: AXUIElement) -> [String] {
        var out: CFArray?
        return AXUIElementCopyActionNames(element, &out) == .success ? out as? [String] ?? [] : []
    }

    static func settable(_ element: AXUIElement, _ name: String) -> Bool {
        var out = DarwinBoolean(false)
        return AXUIElementIsAttributeSettable(element, name as CFString, &out) == .success && out.boolValue
    }

    static func frame(_ element: AXUIElement) -> CGRect? {
        guard let place = value(element, kAXPositionAttribute), let size = value(element, kAXSizeAttribute) else { return nil }
        var point = CGPoint.zero
        var box = CGSize.zero
        AXValueGetValue(place as! AXValue, .cgPoint, &point)
        AXValueGetValue(size as! AXValue, .cgSize, &box)
        return CGRect(origin: point, size: box)
    }
}

struct ElementReader {
    // ponytail: 요소 5000개나 4초에서 그친다, 큰 화면에서 못 찾는 일이 보이면 보이는 영역부터 훑는다
    private static let maxNodes = 5000
    private static let maxSeconds = 4.0
    private static let fields: Set<String> = [kAXTextFieldRole, kAXTextAreaRole, kAXComboBoxRole]
    private static let menus: Set<String> = [kAXMenuItemRole, kAXMenuBarItemRole]
    private static let dialogs: Set<String> = [
        kAXDialogSubrole, kAXSystemDialogSubrole, "AXApplicationDialog", "AXApplicationAlertDialog",
    ]
    let browser: Bool

    private struct Place {
        var window = CGRect.zero
        var inDialog = false
        var page: URL?
        var origin = ""
        var depth = 0
    }

    private struct Read {
        var items: [FoundElement] = []
        var refs: [AXUIElement] = []
        var nodes = 0
        var focused: AXUIElement?
        let end = Date().addingTimeInterval(ElementReader.maxSeconds)
        var full: Bool { nodes >= ElementReader.maxNodes || Date() > end }
    }

    func read(_ app: AXUIElement) throws -> ([FoundElement], [AXUIElement]) {
        AXUIElementSetMessagingTimeout(app, 1.0)
        var out = Read()
        out.focused = AX.value(app, kAXFocusedUIElementAttribute).map { $0 as! AXUIElement }
        let windows = WindowFinder.windows(of: app)
        guard !windows.isEmpty else { throw Refusal("이 앱의 창을 찾지 못했다. 사용자에게 앱 창을 열어 달라고 한다") }
        for window in windows {
            let origin = windows.count == 1 ? "" : AX.bool(window, kAXMainAttribute) == true ? "맨 앞 창" : "뒤에 있는 창"
            walk(window, Place(window: AX.frame(window) ?? .zero, origin: origin), &out)
        }
        if !browser, let bar = AX.value(app, kAXMenuBarAttribute) {
            // 첫 항목은 애플 메뉴(종료, 재시동, 잠금)라 뺀다
            for menu in AX.list(bar as! AXUIElement, kAXChildrenAttribute).dropFirst() {
                walk(menu, Place(origin: "'\(AX.string(menu, kAXTitleAttribute) ?? "")' 메뉴"), &out)
            }
        }
        return (out.items, out.refs)
    }

    /// 이 요소 아래의 글을 돌려준다. 이름 없는 버튼과 목록 줄은 안에 든 글을 이름으로 쓴다.
    @discardableResult
    private func walk(_ element: AXUIElement, _ above: Place, _ out: inout Read) -> [String] {
        guard !out.full, above.depth < 60 else { return [] }
        out.nodes += 1
        var place = above
        place.depth += 1
        let role = AX.string(element, kAXRoleAttribute) ?? ""
        let subrole = AX.string(element, kAXSubroleAttribute) ?? ""
        if role == kAXSheetRole || Self.dialogs.contains(subrole) || AX.bool(element, kAXModalAttribute) == true {
            place.inDialog = true
        }
        if role == "AXWebArea" { place.page = AX.value(element, kAXURLAttribute) as? URL }

        let isField = Self.fields.contains(role)
        let secure = subrole == kAXSecureTextFieldSubrole
        // 안쪽 요소보다 이 요소를 먼저 싣되, 이름은 안쪽을 훑은 뒤 채운다
        let slot = out.items.count
        var inner: [String] = []
        if !secure {
            for child in AX.list(element, kAXChildrenAttribute) { inner += walk(child, place, &out) }
        }
        var labels = [kAXTitleAttribute, kAXDescriptionAttribute, kAXHelpAttribute, kAXPlaceholderValueAttribute]
            .compactMap { AX.string(element, $0) }
        if let title = AX.value(element, kAXTitleUIElementAttribute) {
            let source = title as! AXUIElement
            labels += [AX.string(source, kAXValueAttribute), AX.string(source, kAXTitleAttribute)].compactMap { $0 }
        }
        let isText = role == kAXStaticTextRole
        if isText, let text = AX.string(element, kAXValueAttribute) { labels.append(text) }

        let actions = isField || isText ? [] : AX.actions(element)
        let pressable = actions.contains(kAXPressAction)
        let row = !pressable && role == kAXRowRole && AX.settable(element, kAXSelectedAttribute)
        if pressable || row { labels += inner.prefix(12) }
        labels = labels.map { $0.trimmingCharacters(in: .whitespacesAndNewlines) }.filter { !$0.isEmpty }

        let kind: FoundElement.Kind? = isField ? .field : Self.menus.contains(role) ? .menu : pressable ? .button
            : row ? .row : isText ? .text : nil
        if let kind, !labels.isEmpty || kind == .field {
            let frame = AX.frame(element) ?? .zero
            let window = place.window
            if pressable || row {
                // 버튼이나 줄 안의 글은 그 버튼을 가리킬 뿐이라 따로 싣지 않는다
                for index in (slot..<out.items.count).reversed() where out.items[index].kind == .text {
                    out.items.remove(at: index)
                    out.refs.remove(at: index)
                }
            }
            if kind == .field, labels.isEmpty { labels = ["본문"] }
            let focused = kind == .field && out.focused.map { CFEqual($0, element) } == true
            let enabled = !pressable || AX.bool(element, kAXEnabledAttribute) != false
            var notes = place.origin.isEmpty ? [] : [place.origin]
            if kind == .field {
                notes.append(role == kAXTextAreaRole ? "여러 줄" : "한 줄")
                if focused { notes.append("커서 있음") }
            }
            if !enabled { notes.append("지금은 꺼짐") }
            var item = FoundElement(
                handle: 0, kind: kind, labels: labels, secure: secure, inDialog: place.inDialog,
                multiline: role == kAXTextAreaRole, inBrowser: browser, page: place.page,
                x: window.width > 0 ? (frame.midX - window.minX) / window.width : 0.5,
                y: window.height > 0 ? (frame.midY - window.minY) / window.height : 0.5,
                notes: notes
            )
            item.enabled = enabled
            item.focused = focused
            out.items.append(item)
            out.refs.append(element)
        }
        if above.depth == 0 { for index in out.items.indices { out.items[index].handle = index } }
        return isText ? labels : inner
    }
}
