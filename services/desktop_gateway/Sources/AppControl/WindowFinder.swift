// [gateway/control] 앱의 창을 모은다. 다른 데스크탑에 있는 창까지 찾는다.
import ApplicationServices
import Foundation

enum WindowFinder {
    private typealias FromToken = @convention(c) (CFData) -> Unmanaged<AXUIElement>?
    // ponytail: 공개 API 는 지금 보는 데스크탑의 창만 준다. 창 전환 앱들이 쓰는 비공개 함수로 나머지를 찾고,
    // macOS 가 이 함수를 없애면 지금 데스크탑의 창만 다룬다
    private static let fromToken: FromToken? = {
        guard let symbol = dlsym(UnsafeMutableRawPointer(bitPattern: -2), "_AXUIElementCreateWithRemoteToken") else { return nil }
        return unsafeBitCast(symbol, to: FromToken.self)
    }()
    private static let maxID: UInt64 = 2000
    private static let maxSeconds = 0.5

    static func windows(of app: AXUIElement) -> [AXUIElement] {
        var found = AX.list(app, kAXWindowsAttribute)
        for name in [kAXMainWindowAttribute, kAXFocusedWindowAttribute] {
            if let window = AX.value(app, name) { add(window as! AXUIElement, to: &found) }
        }
        var pid: pid_t = 0
        AXUIElementGetPid(app, &pid)
        guard found.count < realWindows(of: pid) else { return found }
        let end = Date().addingTimeInterval(maxSeconds)
        for id in 0..<maxID where Date() < end {
            if let element = element(pid, id), AX.string(element, kAXRoleAttribute) == kAXWindowRole { add(element, to: &found) }
        }
        return found
    }

    private static func add(_ window: AXUIElement, to found: inout [AXUIElement]) {
        if !found.contains(where: { CFEqual($0, window) }) { found.append(window) }
    }

    /// 창 관리자가 아는 보통 창의 수. 제목은 읽지 않으므로 화면 기록 권한이 필요 없다.
    private static func realWindows(of pid: pid_t) -> Int {
        let all = CGWindowListCopyWindowInfo(.optionAll, kCGNullWindowID) as? [[CFString: Any]] ?? []
        return all.filter { item in
            let box = (item[kCGWindowBounds] as? NSDictionary).flatMap { CGRect(dictionaryRepresentation: $0) } ?? .zero
            return item[kCGWindowOwnerPID] as? pid_t == pid && item[kCGWindowLayer] as? Int == 0
                && box.width > 100 && box.height > 100
        }.count
    }

    private static func element(_ pid: pid_t, _ id: UInt64) -> AXUIElement? {
        var token = Data()
        withUnsafeBytes(of: pid) { token.append(contentsOf: $0) }
        withUnsafeBytes(of: Int32(0)) { token.append(contentsOf: $0) }
        withUnsafeBytes(of: Int32(0x636f_636f)) { token.append(contentsOf: $0) }
        withUnsafeBytes(of: id) { token.append(contentsOf: $0) }
        return fromToken?(token as CFData)?.takeRetainedValue()
    }
}
