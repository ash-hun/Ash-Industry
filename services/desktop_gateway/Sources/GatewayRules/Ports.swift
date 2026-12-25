// [gateway/rules] 작업 흐름이 쓰는 바깥 일(목록, 본인 확인, 앱 조작, 기록)의 약속.
import CoreGraphics
import Foundation

public protocol AllowlistReading: Sendable {
    /// 읽지 못하거나 손댄 흔적이 있으면 던진다. 빈 목록으로 넘기지 않는다
    func load() throws -> [AllowedApp]
}

public protocol OwnerChecking: Sendable {
    /// Touch ID 나 로그인 암호로 본인을 확인한다. 거절, 시간 초과면 false
    func confirm(_ reason: String) async -> Bool
}

public protocol AppDriving: Sendable {
    func trusted() -> Bool
    func screenLocked() -> Bool
    func isBrowser(_ app: AllowedApp) -> Bool
    /// 앱을 열고 서명을 확인한 뒤 프로세스 번호를 준다
    func open(_ app: AllowedApp, url: URL?) async throws -> Int32
    /// 서명을 다시 확인하고 지금 화면의 요소를 새로 읽는다. 앞에 준 handle 은 무효가 된다
    func elements(of pid: Int32, app: AllowedApp) async throws -> [FoundElement]
    /// Jarvis 의 커서를 그 요소로 옮긴다. 사용자의 마우스는 움직이지 않는다
    func approach(_ handle: Int, _ text: String) async throws
    func press(_ handle: Int) async throws
    func insert(_ text: String, into handle: Int) async throws
    func point(at handle: Int) async throws
    /// 사용자가 조작 중인 앱을 직접 쓰면 알린다. 다른 앱이나 다른 데스크탑에서 하는 일은 알리지 않는다
    func watchUse(of pid: Int32, _ onUse: @escaping @Sendable (String) -> Void) async
    func stopWatching() async
    func mayRecord() -> Bool
    /// 조작 중인 브라우저 창에 지금 보이는 웹페이지들
    func pages(of pid: Int32, app: AllowedApp) async throws -> [OpenPage]
    /// 조작 중인 창 하나와 Jarvis 의 커서를 그린 JPEG. page 를 주면 그 페이지 자리만 담는다. 파일로 남기지 않는다
    func picture(of pid: Int32, app: AllowedApp, page: OpenPage?) async throws -> Data
}

public protocol ScreenReading: Sendable {
    func screenLocked() -> Bool
    func mayRecord() -> Bool
    /// 앞에 있는 순서로. 다른 데스크탑의 창은 뒤에 붙는다
    func windows() async -> [ScreenWindow]
    /// 창 하나를 찍어 글자를 읽는다. 그림과 글은 게이트웨이 밖으로 내보내지 않는다
    func lines(in window: ScreenWindow) async throws -> [TextLine]
    func showPointer(at point: CGPoint, label: String) async
    /// 지운 것이 있으면 true
    func hidePointer() async -> Bool
}

/// HUD 에 보일 한 장. 그림이 없으면 state 가 까닭이다
public struct LiveFrame: Equatable, Sendable {
    public enum State: String, Sendable {
        case live, idle, hidden, browser
        case noPermission = "no_permission"
    }

    public var state: State
    public var app: String
    public var image: Data?

    public init(_ state: State, app: String = "", image: Data? = nil) {
        self.state = state
        self.app = app
        self.image = image
    }
}

public protocol ActionLogging: Sendable {
    func record(task: String, app: String, action: String, target: String, result: String)
}
