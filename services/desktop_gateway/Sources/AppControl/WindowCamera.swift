// [gateway/control] 창 하나를 찍어 줄인 JPEG 로 만든다. 다른 데스크탑에 있는 창도 찍는다.
import AppKit
import GatewayRules
import ScreenCaptureKit

@MainActor
enum WindowCamera {
    private static let maxSide = 1200.0
    private static let quality = 0.6
    private static let failed = Refusal("창을 찍지 못했다")

    static func shoot(
        pid: pid_t, prefer: [CGWindowID], _ overlay: (CGContext, CGRect) -> Void
    ) async throws -> Data {
        guard let content = try? await SCShareableContent.excludingDesktopWindows(true, onScreenWindowsOnly: false) else { throw failed }
        // 같은 프로세스의 창만 본다. 메뉴 막대처럼 얇은 것은 뺀다
        let windows = content.windows.filter {
            $0.owningApplication?.processID == pid && $0.windowLayer == 0 && $0.frame.width > 100 && $0.frame.height > 100
        }
        let wanted = prefer.lazy.compactMap { id in windows.first { $0.windowID == id } }.first
        guard let window = wanted ?? windows.max(by: { $0.frame.width * $0.frame.height < $1.frame.width * $1.frame.height })
        else { throw failed }
        let frame = window.frame
        let scale = min(1, maxSide / max(frame.width, frame.height))
        let width = Int(frame.width * scale), height = Int(frame.height * scale)
        let setup = SCStreamConfiguration()
        setup.width = width
        setup.height = height
        // 사용자의 마우스는 넣지 않는다
        setup.showsCursor = false
        setup.ignoreShadowsSingleWindow = true
        guard let shot = try? await SCScreenshotManager.captureImage(
            contentFilter: SCContentFilter(desktopIndependentWindow: window), configuration: setup
        ), let context = CGContext(
            data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0,
            space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue
        ) else { throw failed }
        context.draw(shot, in: CGRect(x: 0, y: 0, width: width, height: height))
        context.scaleBy(x: scale, y: scale)
        overlay(context, frame)
        guard let image = context.makeImage(),
              let data = NSBitmapImageRep(cgImage: image).representation(using: .jpeg, properties: [.compressionFactor: quality])
        else { throw failed }
        return data
    }
}
