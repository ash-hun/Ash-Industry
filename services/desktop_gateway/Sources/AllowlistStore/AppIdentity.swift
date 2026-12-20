// [gateway/allowlist] 앱 파일에서 이름, 고유 ID, 개발사 서명 조건을 읽는다.
import Foundation
import GatewayRules
import Security

public func identify(_ url: URL) throws -> AllowedApp {
    guard let bundle = Bundle(url: url), let id = bundle.bundleIdentifier else { throw Refusal("앱이 아니다") }
    let shown = FileManager.default.displayName(atPath: url.path)
    let name = shown.hasSuffix(".app") ? String(shown.dropLast(4)) : shown
    guard !isBlocked(id) else { throw Refusal("'\(name)' 은 명령 실행, 비밀, 승인을 다루는 앱이라 넣을 수 없다") }
    var code: SecStaticCode?
    var requirement: SecRequirement?
    var text: CFString?
    guard SecStaticCodeCreateWithPath(url as CFURL, [], &code) == errSecSuccess, let code,
          SecCodeCopyDesignatedRequirement(code, [], &requirement) == errSecSuccess, let requirement,
          SecRequirementCopyString(requirement, [], &text) == errSecSuccess, let text = text as String?,
          // 인증서 없이 서명한 앱은 조건이 파일 지문뿐이라 누가 만들었는지 알 수 없다
          text.contains("anchor")
    else { throw Refusal("'\(name)' 에 개발사 서명이 없어 넣을 수 없다") }
    return AllowedApp(bundleID: id, name: name, requirement: text)
}
