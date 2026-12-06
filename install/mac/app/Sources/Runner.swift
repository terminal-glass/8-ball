import Foundation

/// Runs one installer script at a time, streams its output into the window and
/// into ~/Library/Logs/8-BALL/<name>-<timestamp>.log.
final class Runner: ObservableObject {
    enum State: Equatable { case idle, running(String), succeeded(String), failed(String, Int32) }

    @Published private(set) var state: State = .idle
    @Published private(set) var output: String = ""
    @Published private(set) var lastLog: URL?

    private var process: Process?
    private var logHandle: FileHandle?

    var isRunning: Bool { if case .running = state { return true }; return false }

    /// Starts `bash script args...`. Returns false if something is already running.
    @discardableResult
    func run(title: String, script: URL, arguments: [String] = [], extraEnv: [String: String] = [:]) -> Bool {
        guard !isRunning else { return false }
        output = ""
        let log = Runner.openLog(name: title)
        lastLog = log.url
        logHandle = log.handle

        let p = Process()
        p.executableURL = URL(fileURLWithPath: "/bin/bash")
        p.arguments = [script.path] + arguments
        p.currentDirectoryURL = script.deletingLastPathComponent()
        var env = Payload.environment()
        for (k, v) in extraEnv { env[k] = v }
        p.environment = env
        p.standardInput = FileHandle.nullDevice

        let pipe = Pipe()
        p.standardOutput = pipe
        p.standardError = pipe
        pipe.fileHandleForReading.readabilityHandler = { [weak self] h in
            let data = h.availableData
            guard !data.isEmpty else { return }
            self?.logHandle?.write(data)
            let text = String(decoding: data, as: UTF8.self)
            DispatchQueue.main.async { self?.append(text) }
        }
        p.terminationHandler = { [weak self] proc in
            pipe.fileHandleForReading.readabilityHandler = nil
            let rest = pipe.fileHandleForReading.readDataToEndOfFile()
            DispatchQueue.main.async {
                guard let self else { return }
                if !rest.isEmpty {
                    self.logHandle?.write(rest)
                    self.append(String(decoding: rest, as: UTF8.self))
                }
                try? self.logHandle?.close()
                self.logHandle = nil
                self.process = nil
                self.state = proc.terminationStatus == 0
                    ? .succeeded(title) : .failed(title, proc.terminationStatus)
            }
        }
        do {
            state = .running(title)
            append("▶︎ \(title)\n")
            try p.run()
            process = p
            return true
        } catch {
            append("Couldn't start \(script.lastPathComponent): \(error.localizedDescription)\n")
            state = .failed(title, -1)
            return false
        }
    }

    func cancel() { process?.terminate() }

    func note(_ text: String) { append(text.hasSuffix("\n") ? text : text + "\n") }

    private func append(_ text: String) {
        output += text
        // Keep the window responsive on long model downloads.
        if output.count > 200_000 { output = String(output.suffix(150_000)) }
    }

    static func openLog(name: String) -> (url: URL, handle: FileHandle?) {
        let fm = FileManager.default
        try? fm.createDirectory(at: Payload.logDir, withIntermediateDirectories: true)
        let stamp = ISO8601DateFormatter().string(from: Date()).replacingOccurrences(of: ":", with: "-")
        let safe = name.lowercased().map { $0.isLetter || $0.isNumber ? $0 : "-" }
        let url = Payload.logDir.appendingPathComponent("\(String(safe))-\(stamp).log")
        fm.createFile(atPath: url.path, contents: nil, attributes: [.posixPermissions: 0o600])
        return (url, try? FileHandle(forWritingTo: url))
    }

    /// Synchronous run for the command-line modes (CI and support). Streams to stdout.
    static func runBlocking(script: URL, arguments: [String] = [], extraEnv: [String: String] = [:]) -> Int32 {
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "/bin/bash")
        p.arguments = [script.path] + arguments
        p.currentDirectoryURL = script.deletingLastPathComponent()
        var env = Payload.environment()
        for (k, v) in extraEnv { env[k] = v }
        p.environment = env
        p.standardInput = FileHandle.nullDevice
        do { try p.run() } catch {
            print("Couldn't start \(script.path): \(error)")
            return 127
        }
        p.waitUntilExit()
        return p.terminationStatus
    }

    /// Runs a program and returns (status, combined output). Used for checks.
    static func capture(_ path: String, _ args: [String], env: [String: String]? = nil) -> (Int32, String) {
        let p = Process()
        p.executableURL = URL(fileURLWithPath: path)
        p.arguments = args
        if let env { p.environment = env }
        let pipe = Pipe()
        p.standardOutput = pipe
        p.standardError = pipe
        p.standardInput = FileHandle.nullDevice
        do { try p.run() } catch { return (127, "\(error)") }
        let data = pipe.fileHandleForReading.readDataToEndOfFile()
        p.waitUntilExit()
        return (p.terminationStatus, String(decoding: data, as: UTF8.self))
    }
}
