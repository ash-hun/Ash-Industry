// [gateway/rules] 허용 앱 한 줄의 모양과 요청한 이름으로 그 줄을 찾는 규칙.
import Foundation

/// 할 수 없다. 글은 그대로 모델에 간다. 화면 내용을 넣지 않는다.
public struct Refusal: Error, Equatable {
    public let message: String
    public init(_ message: String) { self.message = message }
}

public enum AppAction: String, Codable, CaseIterable, Sendable {
    case find, press, type
}

public struct AllowedApp: Codable, Equatable, Identifiable, Sendable {
    public var bundleID: String
    public var name: String
    /// 개발사 서명까지 맞는지 보는 macOS 코드 요구 조건. 이름만 흉내 낸 앱을 거른다
    public var requirement: String
    public var actions: Set<AppAction>
    public var sendsText: Bool
    /// 작업하는 동안 그 앱의 창을 HUD 에 보인다. 모델에는 가지 않는다
    public var showsLive: Bool
    public var sites: [String]
    public var finalWords: [String]

    public var id: String { bundleID }

    public init(
        bundleID: String, name: String, requirement: String, actions: Set<AppAction> = [.find],
        sendsText: Bool = false, showsLive: Bool = false, sites: [String] = [], finalWords: [String] = []
    ) {
        self.bundleID = bundleID
        self.name = name
        self.requirement = requirement
        self.actions = actions
        self.sendsText = sendsText
        self.showsLive = showsLive
        self.sites = sites
        self.finalWords = finalWords
    }

    public init(from decoder: Decoder) throws {
        let box = try decoder.container(keyedBy: CodingKeys.self)
        bundleID = try box.decode(String.self, forKey: .bundleID)
        name = try box.decode(String.self, forKey: .name)
        requirement = try box.decode(String.self, forKey: .requirement)
        actions = try box.decode(Set<AppAction>.self, forKey: .actions)
        sendsText = try box.decode(Bool.self, forKey: .sendsText)
        // 이 설정이 생기기 전에 저장한 목록에는 없다
        showsLive = try box.decodeIfPresent(Bool.self, forKey: .showsLive) ?? false
        sites = try box.decode([String].self, forKey: .sites)
        finalWords = try box.decode([String].self, forKey: .finalWords)
    }
}

public func findAllowed(_ asked: String, in apps: [AllowedApp]) throws -> AllowedApp {
    let wanted = plain(asked)
    guard !wanted.isEmpty else { throw Refusal("앱 이름이 비었다") }
    guard let app = apps.first(where: { plain($0.name) == wanted || plain($0.bundleID) == wanted }) else {
        throw Refusal("'\(asked)' 은 허용 앱 목록에 없다. list_allowed_apps 로 보고, 필요하면 request_app 으로 사용자에게 요청한다")
    }
    // 목록에 어떻게 들어왔든 금지 앱은 조작하지 않는다
    guard !isBlocked(app.bundleID) else { throw Refusal("'\(app.name)' 은 조작할 수 없는 앱이다") }
    return app
}
