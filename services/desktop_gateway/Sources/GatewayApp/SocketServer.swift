// [gateway/app] 유닉스 소켓으로 한 줄 JSON 요청을 받고 한 줄로 답한다.
import Darwin
import Foundation

struct SocketServer {
    private static let maxRequest = 64 * 1024
    let path: String
    let handle: @Sendable (Data) async -> Data

    /// 이미 떠 있는 게이트웨이가 있으면 false.
    func start() -> Bool {
        signal(SIGPIPE, SIG_IGN)
        if let other = connected() {
            close(other)
            return false
        }
        unlink(path)
        let server = socket(AF_UNIX, SOCK_STREAM, 0)
        let old = umask(0o177)
        let bound = withAddress { bind(server, $0, $1) }
        umask(old)
        guard server >= 0, bound == 0, listen(server, 8) == 0 else { return false }
        Thread.detachNewThread { [self] in
            while true {
                let client = accept(server, nil, nil)
                if client < 0 {
                    usleep(100_000)
                    continue
                }
                Thread.detachNewThread { serve(client) }
            }
        }
        return true
    }

    private func connected() -> Int32? {
        let probe = socket(AF_UNIX, SOCK_STREAM, 0)
        if withAddress({ connect(probe, $0, $1) }) == 0 { return probe }
        close(probe)
        return nil
    }

    private func withAddress(_ body: (UnsafePointer<sockaddr>, socklen_t) -> Int32) -> Int32 {
        var address = sockaddr_un()
        address.sun_family = sa_family_t(AF_UNIX)
        guard path.utf8.count < MemoryLayout.size(ofValue: address.sun_path) else { return -1 }
        withUnsafeMutableBytes(of: &address.sun_path) { $0.copyBytes(from: path.utf8) }
        return withUnsafePointer(to: &address) {
            $0.withMemoryRebound(to: sockaddr.self, capacity: 1) { body($0, socklen_t(MemoryLayout<sockaddr_un>.size)) }
        }
    }

    private func serve(_ client: Int32) {
        var user: uid_t = 0
        var group: gid_t = 0
        guard getpeereid(client, &user, &group) == 0, user == getuid() else {
            close(client)
            return
        }
        var wait = timeval(tv_sec: 5, tv_usec: 0)
        setsockopt(client, SOL_SOCKET, SO_RCVTIMEO, &wait, socklen_t(MemoryLayout<timeval>.size))
        var request = Data()
        var buffer = [UInt8](repeating: 0, count: 8192)
        while !request.contains(0x0A) {
            let count = read(client, &buffer, buffer.count)
            guard count > 0, request.count + count <= Self.maxRequest else {
                close(client)
                return
            }
            request.append(contentsOf: buffer[0..<count])
        }
        let line = request.prefix { $0 != 0x0A }
        Task {
            var reply = await handle(Data(line))
            reply.append(0x0A)
            reply.withUnsafeBytes { bytes in
                var sent = 0
                while sent < bytes.count {
                    let count = write(client, bytes.baseAddress! + sent, bytes.count - sent)
                    if count <= 0 { break }
                    sent += count
                }
            }
            close(client)
        }
    }
}
