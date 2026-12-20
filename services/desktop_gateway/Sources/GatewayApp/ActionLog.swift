// [gateway/app] 무엇을 했는지 한 줄씩 남긴다. 입력한 글과 화면에서 읽은 글은 남기지 않는다.
import Foundation
import GatewayRules

final class ActionLog: ActionLogging, @unchecked Sendable {
    private static let maxBytes = 1_000_000
    private let file: URL
    private let queue = DispatchQueue(label: "action-log")

    init(file: URL) { self.file = file }

    func record(task: String, app: String, action: String, target: String, result: String) {
        let row = [
            "at": ISO8601DateFormatter().string(from: Date()), "task": task, "app": app, "action": action,
            "target": String(target.prefix(80)), "result": result,
        ]
        queue.async { [file] in
            guard var data = try? JSONSerialization.data(withJSONObject: row, options: [.sortedKeys, .withoutEscapingSlashes]) else { return }
            data.append(0x0A)
            let files = FileManager.default
            if let size = (try? files.attributesOfItem(atPath: file.path))?[.size] as? Int, size > Self.maxBytes {
                let old = file.appendingPathExtension("1")
                try? files.removeItem(at: old)
                try? files.moveItem(at: file, to: old)
            }
            if !files.fileExists(atPath: file.path) {
                files.createFile(atPath: file.path, contents: nil, attributes: [.posixPermissions: 0o600])
            }
            guard let handle = try? FileHandle(forWritingTo: file) else { return }
            defer { try? handle.close() }
            _ = try? handle.seekToEnd()
            try? handle.write(contentsOf: data)
        }
    }
}
