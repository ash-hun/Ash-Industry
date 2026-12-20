// [gateway/approval] Touch ID 나 로그인 암호로 이 Mac 의 주인인지 확인한다.
import GatewayRules
import LocalAuthentication

public struct OwnerCheck: OwnerChecking {
    private let timeout: Double
    public init(timeout: Double = 60) { self.timeout = timeout }

    public func confirm(_ reason: String) async -> Bool {
        let context = LAContext()
        context.localizedCancelTitle = "거절"
        // 방금 다른 일로 확인한 것을 이어 쓰지 않는다
        context.touchIDAuthenticationAllowableReuseDuration = 0
        let expiry = Task {
            try await Task.sleep(for: .seconds(timeout))
            context.invalidate()
        }
        defer { expiry.cancel() }
        return (try? await context.evaluatePolicy(.deviceOwnerAuthentication, localizedReason: reason)) ?? false
    }
}
