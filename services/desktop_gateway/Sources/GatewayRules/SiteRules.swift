// [gateway/rules] 브라우저에서 조작해도 되는 사이트.
import Foundation

/// "https://Mail.Example.com/a" 나 "mail.example.com" 을 "mail.example.com" 으로. 허용할 수 없는 주소면 nil.
public func siteHost(_ raw: String) -> String? {
    let text = raw.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
    guard let parts = URLComponents(string: text.contains("://") ? text : "https://" + text),
          parts.scheme == "https", parts.user == nil, let host = parts.host, host.contains("."),
          !host.hasPrefix("."), !host.hasSuffix("."),
          // 집 안 기기와 이 Mac 의 HUD 는 사이트로 허용하지 않는다. 승인을 스스로 누르게 되는 길이다
          !host.hasSuffix(".local"), !host.hasSuffix(".localhost"), !host.hasSuffix(".internal"),
          host.split(separator: ".").last?.contains(where: \.isLetter) == true
    else { return nil }
    return host
}

public func checkSite(_ url: URL?, sites: [String]) throws {
    guard let url else { throw Refusal("웹페이지 밖(주소창, 탭, 메뉴)은 브라우저에서 조작하지 않는다") }
    guard let host = siteHost(url.absoluteString),
          sites.compactMap(siteHost).contains(where: { host == $0 || host.hasSuffix("." + $0) })
    else { throw Refusal("지금 열린 사이트는 허용 목록에 없다. 사용자에게 게이트웨이에서 사이트를 더해 달라고 한다") }
}
