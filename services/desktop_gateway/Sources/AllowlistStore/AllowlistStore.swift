// [gateway/allowlist] 허용 앱 목록을 이 앱만 읽는 키체인 항목 하나에 둔다. 앞 버전으로 되돌린 파일도 생기지 않는다.
import Foundation
import GatewayRules
import Security

public struct AllowlistStore: AllowlistReading {
    private let service: String
    private let account = "allowlist"

    public init(service: String = "com.ash.desktop-gateway") { self.service = service }

    private var query: [CFString: Any] {
        [kSecClass: kSecClassGenericPassword, kSecAttrService: service, kSecAttrAccount: account]
    }

    public func load() throws -> [AllowedApp] {
        var item: CFTypeRef?
        let status = SecItemCopyMatching(query.merging([kSecReturnData: true]) { $1 } as CFDictionary, &item)
        if status == errSecItemNotFound { return [] }
        guard status == errSecSuccess, let data = item as? Data,
              let apps = try? JSONDecoder().decode([AllowedApp].self, from: data)
        else { throw Refusal("허용 앱 목록을 읽지 못했다. 사용자에게 게이트웨이를 열어 확인해 달라고 한다") }
        return apps
    }

    public func save(_ apps: [AllowedApp]) throws {
        let data = try JSONEncoder().encode(apps)
        let status = SecItemUpdate(query as CFDictionary, [kSecValueData: data] as CFDictionary)
        let final = status == errSecItemNotFound
            ? SecItemAdd(query.merging([kSecValueData: data]) { $1 } as CFDictionary, nil) : status
        guard final == errSecSuccess else { throw Refusal("허용 앱 목록을 저장하지 못했다(코드 \(final))") }
    }
}
