// [gateway/app] 받은 요청을 검사해 작업 흐름으로 넘기고 답을 만든다.
import Foundation
import GatewayRules
import ScreenGuide
import TaskApproval

struct Request: Decodable {
    var op: String
    var app: String?
    var goal: String?
    var minutes: Int?
    var url: String?
    var task: String?
    var texts: [String]?
    var steps: [Step]?
    var finish: Bool?
    var nth: Int?
    var exclude: [String]?
    var skip: [String]?
}

struct RequestRouter: Sendable {
    let service: TaskService
    let guide: GuideService
    let propose: @Sendable (String) async throws -> String

    func reply(to data: Data) async -> Data {
        var out: [String: Any]
        do {
            guard let request = try? JSONDecoder().decode(Request.self, from: data) else { throw Refusal("요청을 읽지 못했다") }
            if request.op == "frame" {
                let frame = try await service.frame()
                out = ["ok": true, "text": frame.state.rawValue, "app": frame.app]
                out["image"] = frame.image?.base64EncodedString()
            } else {
                out = ["ok": true, "text": try await run(request)]
            }
        } catch let refusal as Refusal {
            out = ["ok": false, "text": refusal.message]
        } catch {
            out = ["ok": false, "text": "게이트웨이 안에서 실패했다"]
        }
        return (try? JSONSerialization.data(withJSONObject: out)) ?? Data("{\"ok\":false}".utf8)
    }

    private func run(_ request: Request) async throws -> String {
        let task = request.task ?? "", texts = request.texts ?? []
        switch request.op {
        case "apps": return try await service.allowedApps()
        case "request_app": return try await propose(request.app ?? "")
        case "start":
            return try await service.start(
                app: request.app ?? "", goal: request.goal ?? "", minutes: request.minutes ?? 0, url: request.url ?? ""
            )
        case "find": return try await service.find(task: task, texts: texts)
        case "run": return try await service.run(task: task, steps: request.steps ?? [], finish: request.finish ?? false)
        case "read": return try await service.read(task: task)
        case "finish": return try await service.finish(task: task)
        case "point":
            return try await guide.point(
                texts: texts, app: request.app ?? "", nth: request.nth ?? 1, exclude: request.exclude ?? [], skip: request.skip ?? []
            )
        case "clear_pointer": return await guide.clear()
        default: throw Refusal("모르는 요청이다")
        }
    }
}
