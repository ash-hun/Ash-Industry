// [gateway/control] 우리 그림 창을 조작 중인 앱 창이 있는 데스크탑에만 놓는다.
import AppKit
import ApplicationServices

// ponytail: 데스크탑을 다루는 공개 API 가 없어 비공개 함수를 쓴다. 없어지면 그림이 지금 보는 데스크탑에만 뜨고 조작은 그대로 된다
@MainActor
enum SpacePlacer {
    private typealias Connection = @convention(c) () -> Int32
    private typealias SpacesOf = @convention(c) (Int32, Int32, CFArray) -> Unmanaged<CFArray>?
    private typealias Change = @convention(c) (Int32, CFArray, CFArray) -> Void
    private typealias WindowID = @convention(c) (AXUIElement, UnsafeMutablePointer<CGWindowID>) -> AXError

    private static func load<T>(_ name: String, as type: T.Type) -> T? {
        dlsym(UnsafeMutableRawPointer(bitPattern: -2), name).map { unsafeBitCast($0, to: type) }
    }

    private static let connection = load("CGSMainConnectionID", as: Connection.self)?()
    private static let spacesOf = load("CGSCopySpacesForWindows", as: SpacesOf.self)
    private static let add = load("CGSAddWindowsToSpaces", as: Change.self)
    private static let remove = load("CGSRemoveWindowsFromSpaces", as: Change.self)
    private static let windowID = load("_AXUIElementGetWindow", as: WindowID.self)

    static func id(of element: AXUIElement) -> CGWindowID? {
        var id: CGWindowID = 0
        guard let windowID, windowID(element, &id) == .success, id != 0 else { return nil }
        return id
    }

    private static func spaces(_ window: Int) -> [NSNumber] {
        guard let connection, let spacesOf else { return [] }
        return spacesOf(connection, 7, [window] as CFArray)?.takeRetainedValue() as? [NSNumber] ?? []
    }

    /// 우리 창을 그 요소가 든 창의 데스크탑으로 옮기고, 거기 놓인 것을 확인한 뒤에 보이게 한다.
    /// 자리를 확인하지 못하면 숨긴 채로 둔다. 사용자가 보던 화면에 잘못 뜨는 것보다 낫다.
    static func show(_ window: NSWindow, with element: AXUIElement) async {
        guard let connection, let add, let remove, windowID != nil, spacesOf != nil else {
            window.alphaValue = 1
            return window.orderFrontRegardless()
        }
        guard let id = id(of: element), case let wanted = spaces(Int(id)), !wanted.isEmpty else {
            window.alphaValue = 0
            return
        }
        if window.isVisible, spaces(window.windowNumber) == wanted { return window.alphaValue = 1 }
        window.alphaValue = 0
        window.orderFrontRegardless()
        // 막 띄운 창은 창 관리자가 조금 뒤에 지금 데스크탑에 놓는다. 그래서 놓인 것을 볼 때까지 되풀이한다
        for _ in 0..<15 {
            try? await Task.sleep(for: .milliseconds(40))
            let current = spaces(window.windowNumber)
            if current == wanted { return window.alphaValue = 1 }
            if current.isEmpty { continue }
            add(connection, [window.windowNumber] as CFArray, wanted as CFArray)
            let extra = current.filter { !wanted.contains($0) }
            if !extra.isEmpty { remove(connection, [window.windowNumber] as CFArray, extra as CFArray) }
        }
    }
}
