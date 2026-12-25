// [gateway/rules] 화면 안내에서 어느 창을 읽을지, 어디를 가리킬지 정한다.
import CoreGraphics
import Foundation

public struct ScreenWindow: Equatable, Sendable {
    public var app: String
    public var bundleID: String
    public var id: UInt32
    public var frame: CGRect
    /// 지금 보는 데스크탑에 떠 있는가
    public var visible: Bool
    /// 함께 읽을 창. 전체 화면 앱은 탭과 도구 막대가 본문과 다른 창이다
    public var parts: [UInt32]

    public init(app: String, bundleID: String = "", id: UInt32, frame: CGRect, visible: Bool = true) {
        self.app = app
        self.bundleID = bundleID
        self.id = id
        self.frame = frame
        self.visible = visible
        parts = [id]
    }
}

/// 창에서 읽은 글 한 줄. 자리는 왼쪽 위가 원점인 0~1 비율이다. 글은 게이트웨이 밖으로 내보내지 않는다
public struct TextLine: Equatable, Sendable {
    public var text: String
    public var box: CGRect

    public init(_ text: String, _ box: CGRect) {
        self.text = text
        self.box = box
    }
}

/// 찾은 자리. text 는 화면의 글이 아니라 찾아 달라고 받은 글이다
public struct TextSpot: Equatable, Sendable {
    public var text: String
    public var at: CGPoint
    public var exact: Bool
}

/// 이보다 작은 창은 메뉴 막대 조각이나 도구 막대다
public let minWindowSide = 100.0
/// 전체 화면 앱의 본문 위에 붙는 띠의 최대 높이. 크롬의 탭, 주소창, 책갈피를 합치면 124 다
private let maxStripHeight = 200.0
private let labelMax = 24
/// 글자 인식이 획 하나를 틀린 것("키보드"를 "키브드")까지 같은 글로 본다. 짧은 글은 다른 낱말과 헷갈려 보지 않는다
private let similarRatio = 0.8
private let similarMinCharacters = 3
/// 질문을 적는 화면. 맨 앞 창을 고를 때 건너뛴다
private let hudNames = ["Ash Industry"]
/// 비밀이 보이는 앱. 이름은 macOS 언어에 따라 바뀌어 번들 ID 도 함께 본다
private let secretNames = [
    "1Password", "Bitwarden", "Dashlane", "LastPass", "Enpass", "KeePassXC", "Proton Pass",
    "Passwords", "암호", "Keychain Access", "키체인 접근",
]
private let secretIDs = [
    "com.1password.", "com.agilebits.", "com.bitwarden.", "com.dashlane.", "com.lastpass.", "in.sinew.enpass",
    "org.keepassxc.", "me.proton.pass", "com.apple.passwords", "com.apple.keychainaccess",
]

/// 앱 이름이 목록의 이름으로 시작하는가. "1Password 8" 도 걸린다.
private func named(_ app: String, _ names: [String]) -> Bool {
    let name = app.precomposedStringWithCanonicalMapping.lowercased()
    return names.contains { !$0.isEmpty && name.hasPrefix($0.precomposedStringWithCanonicalMapping.lowercased()) }
}

/// 띠와 본문으로 나뉜 전체 화면 창을 하나로 묶는다. 나뉘지 않았으면 그대로 준다.
/// 띠는 본문과 왼쪽 끝과 너비가 같고 그 위에 있다. 앞에 있는 띠만 읽으면 본문의 글을 하나도 찾지 못한다.
public func joined(_ windows: [ScreenWindow], _ chosen: ScreenWindow) -> ScreenWindow {
    let same = windows.filter {
        $0.visible && $0.app == chosen.app && $0.bundleID == chosen.bundleID
            && $0.frame.minX == chosen.frame.minX && $0.frame.width == chosen.frame.width
    }
    func isStrip(_ strip: ScreenWindow, of body: ScreenWindow) -> Bool {
        let above = body.frame.minY - strip.frame.minY
        return strip.frame.height <= maxStripHeight && body.frame.height > maxStripHeight && above > 0 && above <= maxStripHeight
    }
    guard let body = chosen.frame.height > maxStripHeight ? chosen : same.first(where: { isStrip(chosen, of: $0) }) else { return chosen }
    let strips = same.filter { isStrip($0, of: body) }
    var out = body
    out.parts += strips.map(\.id)
    out.frame = strips.reduce(body.frame) { $0.union($1.frame) }
    return out
}

/// 읽을 창. 앱을 주면 그 앱의 맨 앞 창, 비우면 HUD 를 뺀 맨 앞 창. windows 는 앞에 있는 순서다.
public func chooseWindow(_ windows: [ScreenWindow], app: String, exclude: [String], skip: [String]) throws -> ScreenWindow {
    let whole = windows.filter(isWhole)
    let wanted = plain(app)
    let chosen: ScreenWindow
    if wanted.isEmpty {
        guard let front = whole.first(where: { $0.visible && !named($0.app, hudNames + skip) })
        else { throw Refusal("지금 화면에 읽을 창이 없다. 사용자에게 앱 이름을 물어본다") }
        chosen = front
    } else {
        let hits = whole.filter { plain($0.app).contains(wanted) }
        guard let hit = hits.first(where: \.visible) ?? hits.first
        else { throw Refusal("'\(app)' 창이 없다. 사용자에게 앱을 열어 달라고 하거나 앱 이름을 물어본다") }
        chosen = hit
    }
    let id = chosen.bundleID.lowercased()
    guard !named(chosen.app, secretNames + exclude), !secretIDs.contains(where: id.hasPrefix)
    else { throw Refusal("'\(chosen.app)' 은 비밀이 보이는 앱이라 읽지 않는다") }
    return joined(windows, chosen)
}

private func isWhole(_ window: ScreenWindow) -> Bool {
    window.frame.width >= minWindowSide && window.frame.height >= minWindowSide
}

/// 찾는 글이 있는 자리를 위에서 아래로. 똑같은 줄, 글을 품은 줄, 비슷한 줄 순으로 처음 걸린 종류만 준다.
public func findText(_ lines: [TextLine], _ texts: [String]) -> [TextSpot] {
    let wanted = texts.map { ($0, plain($0)) }.filter { !$0.1.isEmpty }
    let seen = lines.sorted { ($0.box.minY, $0.box.minX) < ($1.box.minY, $1.box.minX) }.map { ($0.box, plain($0.text)) }
    for (text, key) in wanted {
        let same = seen.filter { $0.1 == key }.map { TextSpot(text: text, at: CGPoint(x: $0.0.midX, y: $0.0.midY), exact: true) }
        if !same.isEmpty { return same }
    }
    for (text, key) in wanted {
        let inside = seen.compactMap { box, line -> TextSpot? in
            guard let range = line.range(of: key) else { return nil }
            // 한 줄에 메뉴 여럿이 붙어 읽히기도 한다. 줄 속 글자 위치의 비율로 자리를 어림한다
            let before = Double(line.distance(from: line.startIndex, to: range.lowerBound))
            let part = (before + Double(key.count) / 2) / Double(line.count)
            return TextSpot(text: text, at: CGPoint(x: box.minX + box.width * part, y: box.midY), exact: true)
        }
        if !inside.isEmpty { return inside }
    }
    for (text, key) in wanted {
        let close = seen.filter { similar(key, $0.1) }
            .map { TextSpot(text: text, at: CGPoint(x: $0.0.midX, y: $0.0.midY), exact: false) }
        if !close.isEmpty { return close }
    }
    return []
}

func similar(_ wanted: String, _ line: String) -> Bool {
    guard min(wanted.count, line.count) >= similarMinCharacters else { return false }
    // 한글을 자모로 풀어 견준다. 음절로 견주면 획 하나 차이가 한 글자 차이가 된다
    let a = Array(wanted.decomposedStringWithCanonicalMapping.unicodeScalars)
    let b = Array(line.decomposedStringWithCanonicalMapping.unicodeScalars)
    let total = Double(a.count + b.count)
    guard 2 * Double(min(a.count, b.count)) / total >= similarRatio else { return false }
    return 2 * Double(common(a[...], b[...])) / total >= similarRatio
}

/// 가장 긴 공통 조각을 찾고 그 양옆을 되풀이해 겹치는 글자 수를 센다.
private func common(_ a: ArraySlice<UnicodeScalar>, _ b: ArraySlice<UnicodeScalar>) -> Int {
    var best = (length: 0, a: a.startIndex, b: b.startIndex)
    var above = [Int](repeating: 0, count: b.count + 1)
    for i in a.indices {
        var row = [Int](repeating: 0, count: b.count + 1)
        for (n, j) in b.indices.enumerated() where a[i] == b[j] {
            row[n + 1] = above[n] + 1
            if row[n + 1] > best.length { best = (row[n + 1], i - row[n + 1] + 1, j - row[n + 1] + 1) }
        }
        above = row
    }
    guard best.length > 0 else { return 0 }
    return best.length + common(a[a.startIndex..<best.a], b[b.startIndex..<best.b])
        + common(a[(best.a + best.length)...], b[(best.b + best.length)...])
}

/// 그 자리를 앞에 있는 다른 창이 가리는가. windows 는 앞에 있는 순서다.
public func isCovered(_ windows: [ScreenWindow], _ target: ScreenWindow, at point: CGPoint) -> Bool {
    windows.prefix { $0.id != target.id }.contains {
        $0.visible && isWhole($0) && !target.parts.contains($0.id) && $0.frame.contains(point)
    }
}

/// 포인터 밑에 붙는 글. 한 줄로 줄이고, 비면 "여기".
public func pointerLabel(_ text: String) -> String {
    let line = text.split(whereSeparator: \.isWhitespace).joined(separator: " ").prefix(labelMax)
    return line.isEmpty ? "여기" : line.trimmingCharacters(in: .whitespaces)
}
