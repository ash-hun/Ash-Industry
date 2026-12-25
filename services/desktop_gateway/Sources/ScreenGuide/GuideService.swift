// [gateway/guide] 창을 읽어 찾는 글의 자리에 포인터를 띄운다. 읽은 글과 그림은 돌려주지 않는다.
import CoreGraphics
import Foundation
import GatewayRules

public actor GuideService {
    private static let maxTexts = 8
    private let screen: ScreenReading
    private var enabled = true

    public init(screen: ScreenReading) { self.screen = screen }

    /// 답에는 앱 이름, 찾아 달라고 받은 글, 몇 곳인지만 담는다.
    public func point(texts: [String], app: String, nth: Int, exclude: [String], skip: [String]) async throws -> String {
        guard enabled else { throw Refusal("사용자가 화면 조작을 꺼 두었다") }
        guard !texts.isEmpty, texts.count <= Self.maxTexts else { throw Refusal("찾을 글은 1~\(Self.maxTexts)개다") }
        guard !screen.screenLocked() else { throw Refusal("화면이 잠겨 있다") }
        guard screen.mayRecord() else {
            throw Refusal("게이트웨이에 화면 기록 권한이 없다. 시스템 설정 > 개인정보 보호 및 보안 > 화면 및 시스템 오디오 녹음에서 Ash Desktop Gateway 를 켜 달라고 한다")
        }
        let window = try chooseWindow(await screen.windows(), app: app, exclude: exclude, skip: skip)
        let front = "사용자에게 '\(window.app)' 창을 앞으로 가져와 달라고 한다"
        guard window.visible else { throw Refusal("'\(window.app)' 창이 지금 화면에 없다. \(front)") }
        let spots = findText(try await screen.lines(in: window), texts)
        guard !spots.isEmpty else { throw Refusal("'\(window.app)' 창에 그 글자가 보이지 않는다") }
        guard spots.indices.contains(nth - 1) else { throw Refusal("그 글자는 \(spots.count)곳에만 있다") }
        // 읽는 사이 창이 옮겨지거나 가려졌을 수 있다
        let windows = await screen.windows()
        guard let now = windows.first(where: { $0.id == window.id && $0.visible }).map({ joined(windows, $0) })
        else { throw Refusal("읽는 사이 '\(window.app)' 창이 사라졌다") }
        let spot = spots[nth - 1]
        let place = CGPoint(x: now.frame.minX + spot.at.x * now.frame.width, y: now.frame.minY + spot.at.y * now.frame.height)
        guard !isCovered(windows, now, at: place) else { throw Refusal("그 자리를 다른 창이 가린다. \(front)") }
        guard enabled else { throw Refusal("사용자가 화면 조작을 꺼 두었다") }
        await screen.showPointer(at: place, label: pointerLabel(spot.text))
        var told = ["'\(window.app)' 창에서 '\(spot.text)' 자리에 포인터를 띄웠다."]
        if !spot.exact { told.append("글자가 똑같지는 않고 비슷하다.") }
        if spots.count > 1 { told.append("같은 글이 \(spots.count)곳에 있고 위에서 \(nth)번째를 가리켰다.") }
        return told.joined(separator: " ")
    }

    public func clear() async -> String { await screen.hidePointer() ? "지웠다" : "띄운 포인터가 없다" }

    public func setEnabled(_ on: Bool) async {
        enabled = on
        if !on { _ = await screen.hidePointer() }
    }
}
