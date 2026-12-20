// [gateway/rules] 화면 요소를 이름으로 고르고, 눌러도 되는지 입력해도 되는지 정한다.
import Foundation

public struct FoundElement: Equatable, Sendable {
    public enum Kind: String, Sendable { case button = "버튼", menu = "메뉴", field = "입력 칸", row = "목록 항목", text = "글" }

    public var handle: Int
    public var kind: Kind
    /// 이름으로 쓰이는 속성 전부(제목, 설명, 도움말, 자리 표시 글). 하나라도 마지막 버튼 이름이면 누르지 않는다
    public var labels: [String]
    public var secure: Bool
    public var inDialog: Bool
    public var multiline: Bool
    public var inBrowser: Bool
    public var page: URL?
    /// 창 안에서의 자리(0~1). 같은 이름이 여럿일 때 모델이 고르게 어림만 알려 준다
    public var x: Double
    public var y: Double
    /// 화면의 글이 아니라 요소의 상태와 메뉴 이름만 담는다
    public var notes: [String]
    public var enabled = true
    public var focused = false

    public init(
        handle: Int, kind: Kind, labels: [String], secure: Bool = false, inDialog: Bool = false,
        multiline: Bool = false, inBrowser: Bool = false, page: URL? = nil, x: Double = 0.5, y: Double = 0.5,
        notes: [String] = []
    ) {
        self.handle = handle
        self.kind = kind
        self.labels = labels
        self.secure = secure
        self.inDialog = inDialog
        self.multiline = multiline
        self.inBrowser = inBrowser
        self.page = page
        self.x = x
        self.y = y
        self.notes = notes
    }

    public var summary: String {
        ([kind.rawValue] + (kind == .menu ? [] : [place]) + notes).joined(separator: ", ")
    }

    private var place: String {
        let row = y < 0.34 ? "위" : y < 0.67 ? "가운데" : "아래"
        let column = x < 0.34 ? "왼쪽" : x < 0.67 ? "가운데" : "오른쪽"
        return row == "가운데" && column == "가운데" ? "창 가운데" : "창 \(column) \(row)"
    }
}

public enum PressVerdict: Equatable, Sendable {
    case press
    /// 사용자가 직접 누를 버튼. 가리키기만 한다
    case pointOnly
}

public let maxTypedCharacters = 4000
private let finalKorean = [
    "보내기", "전송", "발송", "삭제", "지우기", "제거", "휴지통", "비우기", "결제", "구매", "주문", "송금", "이체", "입금", "출금",
    "게시", "발행", "등록", "제출", "신청", "공유", "업로드", "올리기", "동의", "서명", "설치", "허용", "초기화", "재설정",
    "로그아웃", "탈퇴", "종료", "초대", "통화", "매수", "매도", "덮어쓰기", "대치",
]
private let finalEnglish: Set<String> = [
    "send", "delete", "remove", "erase", "trash", "pay", "buy", "purchase", "order", "checkout", "transfer", "post",
    "publish", "submit", "share", "upload", "agree", "accept", "sign", "install", "allow", "reset", "logout", "quit",
    "invite", "call", "empty", "confirm", "replace", "overwrite", "unsubscribe", "merge", "deploy",
]
private let dismissWords: Set<String> = ["취소", "닫기", "cancel", "close", "아니요", "no"]

func plain(_ text: String) -> String {
    text.precomposedStringWithCompatibilityMapping.lowercased().filter { !$0.isWhitespace && !$0.isNewline }
}

/// 찾는 글과 똑같은 이름이 있으면 그것만, 없으면 이름에 그 글이 든 것. texts 는 맞을 것 같은 순서다.
public func matching(_ elements: [FoundElement], texts: [String]) -> (text: String, hits: [FoundElement])? {
    let wanted = texts.map { ($0, plain($0)) }.filter { !$0.1.isEmpty }
    for test in [{ (label: String, text: String) in label == text }, { $0.contains($1) }] {
        for (text, key) in wanted {
            let hits = elements.filter { $0.labels.contains { test(plain($0), key) } }
            if !hits.isEmpty { return (text, hits) }
        }
    }
    return nil
}

/// nth 는 1부터. 0 이면 하나로 정해질 때만 고른다: 하나뿐이거나, 커서가 있는 칸이거나, 하나뿐인 버튼이나 메뉴다.
/// 목록 항목은 이름이 같아도 다른 것이라 여럿 가운데 대신 고르지 않는다.
public func pickOne(_ hits: [FoundElement], text: String, nth: Int) throws -> FoundElement {
    if nth == 0 {
        let ready = hits.filter(\.enabled)
        let choices = [ready, ready.filter(\.focused), ready.filter { $0.kind == .button }, ready.filter { $0.kind == .menu }]
        if let only = choices.first(where: { $0.count == 1 })?.first { return only }
        if hits.count == 1 { return hits[0] }
    }
    guard nth >= 1, nth <= hits.count else { throw Refusal("'\(text)' 이 \(hits.count)곳에 있다. nth 로 고른다. \(listed(hits))") }
    return hits[nth - 1]
}

public func listed(_ hits: [FoundElement]) -> String {
    hits.prefix(10).enumerated().map { "\($0.offset + 1): \($0.element.summary)" }
        .joined(separator: " / ")
}

public func isFinal(_ labels: [String], extra: [String]) -> Bool {
    labels.contains { label in
        let text = plain(label)
        let words = Set(label.lowercased().split { !$0.isLetter }.map(String.init))
        return finalKorean.contains { text.contains($0) } || !finalEnglish.isDisjoint(with: words)
            || extra.map(plain).contains { !$0.isEmpty && text.contains($0) }
    }
}

public func judgePress(_ element: FoundElement, app: AllowedApp) throws -> PressVerdict {
    if element.inBrowser { try checkSite(element.page, sites: app.sites) }
    if isFinal(element.labels, extra: app.finalWords) { return .pointOnly }
    // 확인 창의 "확인" 은 이름만으로 무엇을 확정하는지 알 수 없다. 물러나는 버튼만 누른다
    if element.inDialog, !element.labels.contains(where: { dismissWords.contains(plain($0)) }) { return .pointOnly }
    return .press
}

public func checkType(_ text: String, into element: FoundElement, app: AllowedApp) throws {
    if element.inBrowser { try checkSite(element.page, sites: app.sites) }
    guard !element.secure else { throw Refusal("비밀번호 칸에는 입력하지 않는다. 사용자가 직접 입력한다") }
    guard element.kind == .field else { throw Refusal("그 자리는 입력 칸이 아니다") }
    guard !text.isEmpty, text.count <= maxTypedCharacters else { throw Refusal("글은 1~\(maxTypedCharacters)자만 입력한다") }
    let lineBreak = text.contains(where: \.isNewline)
    guard !lineBreak || element.multiline else { throw Refusal("한 줄 칸에는 줄바꿈을 입력하지 않는다") }
    let control = text.unicodeScalars.contains { $0.properties.generalCategory == .control && $0 != "\n" && $0 != "\t" }
    guard !control else { throw Refusal("글에 제어 문자가 있다") }
}
