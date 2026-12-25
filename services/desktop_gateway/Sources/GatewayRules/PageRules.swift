// [gateway/rules] 브라우저 창에서 HUD 에 보여도 되는 자리를 정한다.
import CoreGraphics
import Foundation

/// 브라우저 창에 지금 보이는 웹페이지 하나. frame 은 창의 왼쪽 위를 원점으로 한 자리다
public struct OpenPage: Equatable, Sendable {
    public var window: UInt32
    public var windowSize: CGSize
    public var url: URL?
    public var frame: CGRect

    public init(window: UInt32, windowSize: CGSize, url: URL?, frame: CGRect) {
        self.window = window
        self.windowSize = windowSize
        self.url = url
        self.frame = frame
    }
}

/// 허용한 사이트의 페이지 가운데 가장 큰 것. 탭과 주소창은 페이지 밖이라 빠진다.
/// 허용하지 않은 페이지가 그 자리에 겹치면 비칠 수 있어 아무것도 주지 않는다.
public func shownPage(_ pages: [OpenPage], sites: [String]) -> OpenPage? {
    func allowed(_ page: OpenPage) -> Bool { (try? checkSite(page.url, sites: sites)) != nil }
    guard let page = pages.filter(allowed).max(by: { $0.frame.width * $0.frame.height < $1.frame.width * $1.frame.height }),
          page.frame.width >= 1, page.frame.height >= 1,
          !pages.contains(where: { !allowed($0) && $0.window == page.window && $0.frame.intersects(page.frame) })
    else { return nil }
    return page
}
