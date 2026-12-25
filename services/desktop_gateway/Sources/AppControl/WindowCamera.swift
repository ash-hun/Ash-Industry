// [gateway/control] 창 하나를 찍는다. HUD 에 보일 줄인 JPEG 나 글자를 읽을 원래 크기로. 다른 데스크탑에 있는 창도 찍는다.
import AppKit
import GatewayRules
import ScreenCaptureKit

@MainActor
enum WindowCamera {
    private static let maxSide = 1200.0
    // 레티나 5K 화면을 채운 창까지 줄이지 않고 받는다. 줄이면 글자 인식이 틀린다
    private static let maxFullSide = 6000.0
    private static let quality = 0.6
    private static let failed = Refusal("창을 찍지 못했다")

    private static func windows() async throws -> [SCWindow] {
        guard let content = try? await SCShareableContent.excludingDesktopWindows(true, onScreenWindowsOnly: false) else { throw failed }
        return content.windows
    }

    private static func capture(_ window: SCWindow, scale: Double, alone: Bool = false) async throws -> CGImage {
        let setup = SCStreamConfiguration()
        setup.width = Int(window.frame.width * scale)
        setup.height = Int(window.frame.height * scale)
        // 사용자의 마우스는 넣지 않는다
        setup.showsCursor = false
        setup.ignoreShadowsSingleWindow = true
        if alone {
            // 전체 화면 브라우저의 탭과 주소창은 딸린 창이다. 빼지 않으면 그림에 합쳐져 다른 탭의 제목이 비친다
            guard #available(macOS 14.2, *) else { throw Refusal("브라우저 화면은 macOS 14.2 부터 보일 수 있다") }
            setup.includeChildWindows = false
        }
        guard let shot = try? await SCScreenshotManager.captureImage(
            contentFilter: SCContentFilter(desktopIndependentWindow: window), configuration: setup
        ) else { throw failed }
        return shot
    }

    /// 화면에 보이는 자리 그대로 찍는다. 창 하나만 찍으면 딸린 창까지 맞춰 줄어들어 글자의 자리가 밀린다.
    static func asShown(_ window: ScreenWindow) async throws -> CGImage {
        guard let content = try? await SCShareableContent.excludingDesktopWindows(true, onScreenWindowsOnly: true) else { throw failed }
        let parts = content.windows.filter { window.parts.contains($0.windowID) }
        // 자리는 창에 대한 비율로 돌려주므로 창이 화면 하나에 다 들어 있지 않으면 화면 밖은 빈 채로 남긴다
        func shown(_ display: SCDisplay) -> Double {
            let part = display.frame.intersection(window.frame)
            return part.isNull ? 0 : part.width * part.height
        }
        guard parts.contains(where: { $0.windowID == window.id }),
              let display = content.displays.max(by: { shown($0) < shown($1) }), shown(display) > 0
        else { throw failed }
        let seen = display.frame.intersection(window.frame)
        let filter = SCContentFilter(display: display, including: parts)
        let scale = min(Double(filter.pointPixelScale), maxFullSide / max(window.frame.width, window.frame.height))
        let setup = SCStreamConfiguration()
        setup.sourceRect = seen.offsetBy(dx: -display.frame.minX, dy: -display.frame.minY)
        setup.width = Int(seen.width * scale)
        setup.height = Int(seen.height * scale)
        setup.showsCursor = false
        guard let shot = try? await SCScreenshotManager.captureImage(contentFilter: filter, configuration: setup) else { throw failed }
        guard seen != window.frame else { return shot }
        let size = CGSize(width: window.frame.width * scale, height: window.frame.height * scale)
        guard let context = CGContext(
            data: nil, width: Int(size.width), height: Int(size.height), bitsPerComponent: 8, bytesPerRow: 0,
            space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue
        ) else { throw failed }
        context.draw(shot, in: CGRect(
            x: (seen.minX - window.frame.minX) * scale, y: (window.frame.maxY - seen.maxY) * scale,
            width: seen.width * scale, height: seen.height * scale
        ))
        guard let whole = context.makeImage() else { throw failed }
        return whole
    }

    /// page 를 주면 그 창에서 그 페이지 자리만 담고, 창을 찾지 못하거나 크기가 달라졌으면 찍지 않는다.
    static func shoot(
        pid: pid_t, prefer: [CGWindowID], page: OpenPage? = nil, _ overlay: (CGContext, CGRect) -> Void
    ) async throws -> Data {
        // 같은 프로세스의 창만 본다. 메뉴 막대처럼 얇은 것은 뺀다
        let windows = try await windows().filter {
            $0.owningApplication?.processID == pid && $0.windowLayer == 0 && $0.frame.width > 100 && $0.frame.height > 100
        }
        let window: SCWindow
        if let page {
            guard let same = windows.first(where: { $0.windowID == page.window }), same.frame.size == page.windowSize else { throw failed }
            window = same
        } else {
            let wanted = prefer.lazy.compactMap { id in windows.first { $0.windowID == id } }.first
            guard let found = wanted ?? windows.max(by: { $0.frame.width * $0.frame.height < $1.frame.width * $1.frame.height })
            else { throw failed }
            window = found
        }
        let frame = window.frame
        let part = page?.frame ?? CGRect(origin: .zero, size: frame.size)
        let scale = min(1, maxSide / max(part.width, part.height))
        // 가장자리 한 칸에 페이지 밖이 섞이지 않게 내림한다
        let width = Int(part.width * scale), height = Int(part.height * scale)
        guard width > 0, height > 0 else { throw failed }
        let shot = try await capture(window, scale: scale, alone: page != nil)
        guard let context = CGContext(
            data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0,
            space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue
        ) else { throw failed }
        context.scaleBy(x: scale, y: scale)
        // 창 전체를 밀어 그려 이 자리만 남긴다. context 의 원점은 왼쪽 아래다
        context.draw(shot, in: CGRect(x: -part.minX, y: part.maxY - frame.height, width: frame.width, height: frame.height))
        overlay(context, part.offsetBy(dx: frame.minX, dy: frame.minY))
        guard let image = context.makeImage(),
              let data = NSBitmapImageRep(cgImage: image).representation(using: .jpeg, properties: [.compressionFactor: quality])
        else { throw failed }
        return data
    }
}
