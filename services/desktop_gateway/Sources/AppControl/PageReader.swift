// [gateway/control] 브라우저 창 하나에 지금 보이는 웹페이지의 주소와 자리를 읽는다.
import ApplicationServices
import Foundation
import GatewayRules

@MainActor
enum PageReader {
    // ponytail: 요소 1500개나 0.5초에서 그친다. 다 보지 못하면 겹친 페이지를 놓칠 수 있어 아무것도 주지 않는다
    private static let maxNodes = 1500
    private static let maxSeconds = 0.5

    static func pages(in window: AXUIElement) -> [OpenPage] {
        guard let frame = AX.frame(window), let id = SpacePlacer.id(of: window) else { return [] }
        var found: [OpenPage] = []
        var left = maxNodes
        let end = Date().addingTimeInterval(maxSeconds)
        // 페이지가 창보다 크게 답하기도 한다(스크롤). 위 요소들과 겹치는 만큼만 보이는 자리다
        var queue = [(window, frame)]
        while let (element, seen) = queue.popLast() {
            left -= 1
            guard left > 0, Date() < end else { return [] }
            let shown = AX.frame(element).map { $0.isEmpty ? seen : $0.intersection(seen) } ?? seen
            if AX.string(element, kAXRoleAttribute) == "AXWebArea" {
                guard !shown.isNull, !shown.isEmpty else { continue }
                found.append(OpenPage(
                    window: id, windowSize: frame.size, url: AX.value(element, kAXURLAttribute) as? URL,
                    frame: shown.offsetBy(dx: -frame.minX, dy: -frame.minY)
                ))
                // 페이지 안의 틀은 그 페이지의 일부로 본다
                continue
            }
            queue += AX.list(element, kAXChildrenAttribute).map { ($0, shown.isNull ? .zero : shown) }
        }
        return found
    }
}
