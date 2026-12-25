// [gateway/control] 화면 안내를 위해 창을 모으고, 하나를 찍어 macOS 글자 인식으로 읽고, 포인터를 띄운다.
import AppKit
import GatewayRules
import ScreenCaptureKit
import Vision

public final class ScreenReader: ScreenReading {
    private static let pointerSeconds = 15.0
    private static let languages = ["ko-KR", "en-US"]
    private static let warmUpSide = 256
    /// 전체 화면 앱의 띠(가장 낮은 것이 41)까지 받는다. 작은 창을 거르는 일은 규칙이 한다
    private static let minStripSide = 20.0
    @MainActor private static let cursor = AgentCursor(width: 380)

    public init() {}

    public func screenLocked() -> Bool { isScreenLocked() }
    public func mayRecord() -> Bool { CGPreflightScreenCaptureAccess() }

    public func windows() async -> [ScreenWindow] {
        let shown = Self.list([.optionOnScreenOnly, .excludeDesktopElements], visible: true)
        let ids = Set(shown.map(\.id))
        return shown + Self.list([.optionAll, .excludeDesktopElements], visible: false).filter { !ids.contains($0.id) }
    }

    /// 창 관리자는 화면에 뜬 창을 앞에서 뒤로 준다.
    private static func list(_ options: CGWindowListOption, visible: Bool) -> [ScreenWindow] {
        let all = CGWindowListCopyWindowInfo(options, kCGNullWindowID) as? [[CFString: Any]] ?? []
        return all.compactMap { item in
            guard item[kCGWindowLayer] as? Int == 0, let id = item[kCGWindowNumber] as? UInt32,
                  let pid = item[kCGWindowOwnerPID] as? pid_t, let bounds = item[kCGWindowBounds] as? NSDictionary,
                  let frame = CGRect(dictionaryRepresentation: bounds),
                  frame.width >= minStripSide, frame.height >= minStripSide,
                  (item[kCGWindowAlpha] as? Double ?? 1) > 0
            else { return nil }
            let app = NSRunningApplication(processIdentifier: pid)
            let name = app?.localizedName ?? item[kCGWindowOwnerName] as? String ?? ""
            return ScreenWindow(app: name, bundleID: app?.bundleIdentifier ?? "", id: id, frame: frame, visible: visible)
        }
    }

    public func lines(in window: ScreenWindow) async throws -> [TextLine] {
        try await Self.recognize(try await WindowCamera.asShown(window))
    }

    /// 첫 인식은 모델을 올리느라 길게는 15초쯤 걸린다. 빈 그림으로 미리 올린다.
    public func warmUp() async {
        let side = Self.warmUpSide
        guard let canvas = CGContext(
            data: nil, width: side, height: side, bitsPerComponent: 8, bytesPerRow: 0,
            space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue
        ), let blank = canvas.makeImage() else { return }
        _ = try? await Self.recognize(blank)
    }

    private static func recognize(_ picture: CGImage) async throws -> [TextLine] {
        try await withCheckedThrowingContinuation { done in
            // 인식은 수백 ms 를 붙들므로 화면 스레드와 async 스레드 밖에서 한다
            DispatchQueue.global(qos: .userInitiated).async {
                let lines: [TextLine]? = autoreleasepool {
                    let request = VNRecognizeTextRequest()
                    request.recognitionLevel = .accurate
                    request.recognitionLanguages = languages
                    request.usesLanguageCorrection = false
                    guard (try? VNImageRequestHandler(cgImage: picture).perform([request])) != nil else { return nil }
                    return (request.results ?? []).compactMap { found in
                        // Vision 의 좌표는 0~1 이고 원점이 왼쪽 아래다
                        let box = found.boundingBox
                        return found.topCandidates(1).first.map {
                            TextLine($0.string, CGRect(x: box.minX, y: 1 - box.maxY, width: box.width, height: box.height))
                        }
                    }
                }
                done.resume(with: lines.map(Result.success) ?? .failure(Refusal("macOS 글자 인식이 실패했다")))
            }
        }
    }

    @MainActor public func showPointer(at point: CGPoint, label: String) async {
        await Self.cursor.appear(at: point, text: label, seconds: Self.pointerSeconds)
    }

    @MainActor public func hidePointer() async -> Bool { Self.cursor.close() }
}

func isScreenLocked() -> Bool {
    let session = CGSessionCopyCurrentDictionary() as? [String: Any]
    return session == nil || session?["CGSSessionScreenIsLocked"] as? Bool == true
}
