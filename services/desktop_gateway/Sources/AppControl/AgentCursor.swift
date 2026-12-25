// [gateway/control] Jarvis 의 커서. 사용자의 마우스와 따로 움직이는 그림이고 클릭은 통과한다.
import AppKit
import ApplicationServices

func overlay(_ view: NSView) -> NSWindow {
    let window = NSWindow(contentRect: view.frame, styleMask: .borderless, backing: .buffered, defer: false)
    window.isOpaque = false
    window.backgroundColor = .clear
    window.hasShadow = false
    window.level = .screenSaver
    window.ignoresMouseEvents = true
    window.isReleasedWhenClosed = false
    window.contentView = view
    return window
}

/// 손쉬운 사용 좌표(주 화면 왼쪽 위 원점)를 창 좌표(왼쪽 아래 원점)로.
@MainActor
func flipped(_ frame: CGRect) -> CGRect {
    let top = NSScreen.screens.first?.frame.maxY ?? 0
    return CGRect(x: frame.minX, y: top - frame.maxY, width: frame.width, height: frame.height)
}

final class CursorView: NSView {
    static let color = NSColor(calibratedRed: 0.0, green: 0.72, blue: 0.95, alpha: 1)
    /// 화살표 끝이 놓이는 자리(왼쪽 아래 원점)
    static let tip = CGPoint(x: 24, y: 56)
    var text = "Jarvis" { didSet { needsDisplay = true } }
    var pressing = false { didSet { needsDisplay = true } }

    override func draw(_ dirtyRect: NSRect) {
        let tip = Self.tip
        if pressing {
            Self.color.withAlphaComponent(0.35).setFill()
            NSBezierPath(ovalIn: CGRect(x: tip.x - 20, y: tip.y - 20, width: 40, height: 40)).fill()
        }
        let arrow = NSBezierPath()
        arrow.move(to: tip)
        for (x, y) in [(0.0, -24.0), (6, -18), (10, -27), (14.5, -25), (10.5, -16), (18, -16)] {
            arrow.line(to: CGPoint(x: tip.x + x, y: tip.y + y))
        }
        arrow.close()
        arrow.lineJoinStyle = .round
        arrow.lineWidth = 3
        NSColor.white.setStroke()
        arrow.stroke()
        Self.color.setFill()
        arrow.fill()
        let words = NSAttributedString(string: text, attributes: [
            .font: NSFont.systemFont(ofSize: 12, weight: .semibold), .foregroundColor: NSColor.white,
        ])
        let size = words.size()
        let badge = CGRect(x: tip.x + 16, y: tip.y - 48, width: size.width + 14, height: size.height + 6)
        Self.color.setFill()
        NSBezierPath(roundedRect: badge, xRadius: 8, yRadius: 8).fill()
        words.draw(at: CGPoint(x: badge.minX + 7, y: badge.minY + 3))
    }
}

@MainActor
final class AgentCursor {
    private let view: CursorView
    private var window: NSWindow?
    private var hiding: Task<Void, Never>?

    init(width: Double = 190) { view = CursorView(frame: CGRect(x: 0, y: 0, width: width, height: 80)) }

    private func origin(for point: CGPoint) -> CGPoint { CGPoint(x: point.x - CursorView.tip.x, y: point.y - CursorView.tip.y) }

    /// 요소 가운데로 부드럽게 움직인다. 처음에는 그 창 근처에서 나타난다.
    func move(to element: AXUIElement, text: String) async {
        guard let frame = AX.frame(element), frame.width > 0 else { return }
        hiding?.cancel()
        view.text = text
        let box = flipped(frame)
        let end = origin(for: CGPoint(x: box.midX, y: box.midY))
        let window = window ?? overlay(view)
        if self.window == nil {
            window.setFrameOrigin(CGPoint(x: end.x - 120, y: end.y - 120))
            self.window = window
        }
        await SpacePlacer.show(window, with: element)
        await glide(window, to: end)
    }

    /// 지금 보는 화면의 한 자리에 띄우고 seconds 뒤에 지운다. point 는 주 화면 왼쪽 위가 원점이다.
    func appear(at point: CGPoint, text: String, seconds: Double) async {
        hiding?.cancel()
        view.text = text
        let end = origin(for: flipped(CGRect(origin: point, size: .zero)).origin)
        let window = window ?? overlay(view)
        if self.window == nil {
            // 전체 화면 앱 위에도 뜨게 한다
            window.collectionBehavior = [.fullScreenAuxiliary, .moveToActiveSpace]
            window.setFrameOrigin(CGPoint(x: end.x - 120, y: end.y - 120))
            self.window = window
        }
        window.orderFrontRegardless()
        // 움직이는 동안 지워 달라고 할 수 있어 지울 시각을 먼저 정한다
        hide(after: seconds)
        await glide(window, to: end)
    }

    /// 지운 것이 있으면 true.
    func close() -> Bool {
        hiding?.cancel()
        defer { window = nil }
        window?.close()
        return window != nil
    }

    private func glide(_ window: NSWindow, to end: CGPoint) async {
        let start = window.frame.origin
        let steps = min(max(Int(hypot(end.x - start.x, end.y - start.y) / 18), 12), 40)
        for step in 1...steps {
            let t = Double(step) / Double(steps), eased = t * t * (3 - 2 * t)
            window.setFrameOrigin(CGPoint(x: start.x + (end.x - start.x) * eased, y: start.y + (end.y - start.y) * eased))
            try? await Task.sleep(for: .milliseconds(16))
        }
    }

    /// 찍은 그림에 커서를 그린다. 커서는 따로 뜬 창이라 앱 창만 찍으면 빠진다. context 는 왼쪽 아래 원점에 1점이 1칸이다.
    func draw(in context: CGContext, over box: CGRect) {
        guard let window, window.alphaValue > 0 else { return }
        let origin = window.frame.origin
        context.saveGState()
        context.translateBy(x: origin.x - box.minX, y: origin.y - box.minY)
        NSGraphicsContext.saveGraphicsState()
        NSGraphicsContext.current = NSGraphicsContext(cgContext: context, flipped: false)
        view.draw(view.bounds)
        NSGraphicsContext.restoreGraphicsState()
        context.restoreGState()
    }

    func press() async {
        view.pressing = true
        try? await Task.sleep(for: .milliseconds(180))
        view.pressing = false
    }

    func hide(after seconds: Double) {
        hiding?.cancel()
        hiding = Task { [weak self] in
            try? await Task.sleep(for: .seconds(seconds))
            guard !Task.isCancelled else { return }
            self?.window?.close()
            self?.window = nil
        }
    }
}

/// 사용자가 직접 누를 버튼 둘레의 테두리. 버튼이 사라지거나 움직이면 지운다.
@MainActor
final class ButtonOutline {
    private static let maxSeconds = 300
    private var window: NSWindow?
    private var watching: Task<Void, Never>?

    func show(around element: AXUIElement) async {
        close()
        guard let frame = AX.frame(element), frame.width > 0 else { return }
        let box = flipped(frame).insetBy(dx: -6, dy: -6)
        let view = NSView(frame: CGRect(origin: .zero, size: box.size))
        view.wantsLayer = true
        view.layer?.borderColor = NSColor.systemOrange.cgColor
        view.layer?.borderWidth = 4
        view.layer?.cornerRadius = 8
        let window = overlay(view)
        window.setFrameOrigin(box.origin)
        self.window = window
        await SpacePlacer.show(window, with: element)
        watching = Task { [weak self] in
            for _ in 0..<Self.maxSeconds {
                try? await Task.sleep(for: .seconds(1))
                if Task.isCancelled { return }
                if AX.frame(element) != frame { break }
            }
            self?.close()
        }
    }

    func close() {
        watching?.cancel()
        window?.close()
        window = nil
    }
}
