// [gateway/app] 허용 앱 목록을 보고 고치는 창.
import GatewayRules
import SwiftUI
import UniformTypeIdentifiers

struct AllowlistView: View {
    @ObservedObject var model: AllowlistModel
    @State private var choosing = false

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text("Jarvis가 조작할 수 있는 앱").font(.title2.bold())
            Text("여기 없는 앱은 조작하지 못합니다. 보내기, 삭제, 결제 같은 버튼은 허용한 앱에서도 가리키기만 합니다.")
                .foregroundStyle(.secondary)
            if model.draft.isEmpty {
                ContentUnavailableView("허용한 앱이 없습니다", systemImage: "lock.shield", description: Text("앱을 추가하면 처음에는 찾기만 허용됩니다."))
            } else {
                List { ForEach($model.draft) { $app in AppRow(app: $app, proposed: model.proposed.contains(app.bundleID)) { model.draft.removeAll { $0.id == app.id } } } }
            }
            HStack {
                Button("앱 추가…") { choosing = true }
                Text(model.message).foregroundStyle(.secondary).lineLimit(2)
                Spacer()
                Button("되돌리기") { model.reload() }.disabled(!model.changed)
                Button("저장") { Task { await model.save() } }.buttonStyle(.borderedProminent).disabled(!model.changed)
            }
        }
        .padding(16)
        .frame(minWidth: 760, minHeight: 420)
        .fileImporter(isPresented: $choosing, allowedContentTypes: [.application]) { result in
            if case .success(let url) = result { model.add(url) }
        }
        .fileDialogDefaultDirectory(URL(fileURLWithPath: "/Applications"))
    }
}

private struct AppRow: View {
    @Binding var app: AllowedApp
    let proposed: Bool
    let remove: () -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack {
                Text(app.name).font(.headline)
                if proposed { Text("Jarvis가 요청함").font(.caption).padding(.horizontal, 6).background(.orange.opacity(0.25), in: Capsule()) }
                Text(app.bundleID).font(.caption).foregroundStyle(.secondary)
                Spacer()
                Button("빼기", role: .destructive, action: remove)
            }
            HStack(spacing: 16) {
                Toggle("찾기", isOn: allows(.find))
                Toggle("누르기", isOn: allows(.press))
                Toggle("입력", isOn: allows(.type))
                Toggle("화면 글을 Anthropic에 보내기", isOn: $app.sendsText)
                Toggle("HUD에 화면 보이기", isOn: $app.showsLive)
            }
            TextField("허용 사이트(브라우저만, 쉼표로 구분): mail.example.com", text: words(\.sites))
            TextField("직접 누를 버튼 이름 추가(쉼표로 구분)", text: words(\.finalWords))
        }
        .padding(.vertical, 6)
    }

    private func allows(_ action: AppAction) -> Binding<Bool> {
        Binding(get: { app.actions.contains(action) }, set: { if $0 { app.actions.insert(action) } else { app.actions.remove(action) } })
    }

    private func words(_ key: WritableKeyPath<AllowedApp, [String]>) -> Binding<String> {
        Binding(
            get: { app[keyPath: key].joined(separator: ",") },
            set: { app[keyPath: key] = $0.isEmpty ? [] : $0.components(separatedBy: ",").map { $0.trimmingCharacters(in: .whitespaces) } }
        )
    }
}
