import AppKit
import SwiftUI

/// Holds an eightball:// link that opened the app, for the paid sheet.
final class LinkInbox: ObservableObject {
    @Published var paid: (url: String, sha: String)?
}

final class AppDelegate: NSObject, NSApplicationDelegate {
    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }
}

struct EightBallApp: App {
    @NSApplicationDelegateAdaptor(AppDelegate.self) var delegate
    @StateObject private var runner = Runner()
    @StateObject private var links = LinkInbox()

    var body: some Scene {
        WindowGroup("8-BALL") {
            ContentView()
                .environmentObject(runner)
                .environmentObject(links)
                .onOpenURL { url in
                    if let p = PaidHandoff.parse(link: url) { links.paid = p }
                }
        }
        .windowResizability(.contentMinSize)
    }
}

/// Command-line modes, used by CI and support. The app window is the default.
///   8-BALL --self-test        check the bundled payload and runtimes (no installs)
///   8-BALL --hardware         print what the app sees about this Mac as JSON
///   8-BALL --verify-ollama    download Ollama and check its signature, no install
///   8-BALL --run-option N     run menu option 1, 3 or 4 without the window
///   8-BALL --uninstall [--remove-ollama] [--dry-run]
@main
enum Entry {
    static func main() {
        let args = Array(CommandLine.arguments.dropFirst())
        switch args.first {
        case "--self-test": exit(SelfTest.run())
        case "--hardware": print(HardwareInfo.current().json); exit(0)
        case "--verify-ollama": exit(Runner.runBlocking(script: Payload.verifyOllamaScript))
        case "--run-option":
            guard args.count >= 2, ["1", "3", "4"].contains(args[1]) else {
                print("Usage: 8-BALL --run-option 1|3|4  (option 2 needs the window)")
                exit(2)
            }
            exit(Runner.runBlocking(script: Payload.menuScript, arguments: ["--option", args[1]]))
        case "--uninstall":
            exit(Runner.runBlocking(script: Payload.uninstallScript, arguments: Array(args.dropFirst())))
        case "--version": print(Payload.version); exit(0)
        default: EightBallApp.main()
        }
    }
}

/// Checks that need no network and change nothing on the Mac.
enum SelfTest {
    static var failures = 0

    static func check(_ name: String, _ ok: Bool, _ detail: String = "") {
        if !ok { failures += 1 }
        let d = detail.trimmingCharacters(in: .whitespacesAndNewlines)
        print("\(ok ? "PASS" : "FAIL")  \(name)\(d.isEmpty ? "" : "  — \(d.prefix(300))")")
    }

    static func run() -> Int32 {
        let fm = FileManager.default
        let env = Payload.environment()
        let hw = HardwareInfo.current()
        print("8-BALL self-test \(Payload.version)")
        print("hardware \(hw.json)")
        check("macOS 14 or newer", hw.macOSSupported, hw.versionString)

        let lane = hw.isAppleSilicon ? "apple-silicon" : "intel"
        let required = [
            "install/mac/8ball.sh", "install/mac/trial-install.sh", "install/mac/uninstall.sh",
            "install/mac/verify-ollama.sh", "install/mac/lib/macos-common.sh",
            "install/mac/\(lane)/trial-install.sh", "install/mac/\(lane)/8.1.sh",
            "install/mac/\(lane)/8.2.sh", "install/mac/\(lane)/8.3.sh",
            "install/shared/installer-smoke-contract.sh", "install/shared/8ball-jets-offer.sh",
            "scripts/macos-observe-host.sh", "LEGAL-AGREEMENT-v1.0.md",
        ]
        for rel in required {
            check("payload \(rel)", fm.fileExists(atPath: Payload.root.appendingPathComponent(rel).path))
        }

        if let walker = fm.enumerator(at: Payload.root, includingPropertiesForKeys: nil) {
            var scripts = 0, bad: [String] = [], brew: [String] = []
            for case let url as URL in walker where url.pathExtension == "sh" {
                scripts += 1
                let (s, out) = Runner.capture("/bin/bash", ["-n", url.path])
                if s != 0 { bad.append("\(url.lastPathComponent): \(out)") }
                if let text = try? String(contentsOf: url, encoding: .utf8),
                   text.range(of: #"\bbrew (install|list|--prefix|shellenv)"#, options: .regularExpression) != nil {
                    brew.append(url.lastPathComponent)
                }
            }
            check("bash -n on \(scripts) payload scripts", bad.isEmpty, bad.joined(separator: "; "))
            check("no Homebrew calls in payload", brew.isEmpty, brew.joined(separator: ", "))
        }

        let py = Runner.capture(Payload.python.path, ["-I", "-c", """
            import json, sqlite3, ssl, sys
            c = sqlite3.connect(':memory:'); c.execute('create virtual table t using fts5(x)')
            print(sys.version.split()[0], ssl.OPENSSL_VERSION)
            """], env: env)
        check("bundled Python runs (json, ssl, sqlite FTS5)", py.0 == 0, py.1)
        let node = Runner.capture(Payload.node.path, ["--version"], env: env)
        check("bundled Node runs", node.0 == 0, node.1)
        let npm = Runner.capture(Payload.npm.path, ["--version"], env: env)
        check("bundled npm runs", npm.0 == 0, npm.1)

        let tmp = fm.temporaryDirectory.appendingPathComponent("8ball-selftest-\(UUID().uuidString)")
        try? fm.createDirectory(at: tmp, withIntermediateDirectories: true)
        let obs = Runner.capture("/bin/bash", [Payload.root.appendingPathComponent("scripts/macos-observe-host.sh").path, tmp.path], env: env)
        let obsOK = obs.0 == 0 && (try? JSONSerialization.jsonObject(with: Data(obs.1.utf8))) != nil
        check("hardware observation with bundled Python (no system python3)", obsOK, obsOK ? "" : obs.1)
        if obsOK { print(obs.1) }

        var preEnv = env
        preEnv["EIGHTBALL_ROOT"] = tmp.path
        let pre = Runner.capture("/bin/bash", [Payload.root.appendingPathComponent("install/mac/\(lane)/trial-install.sh").path, "--preflight"], env: preEnv)
        check("trial-install.sh --preflight (\(lane))", pre.0 == 0, pre.1)

        let un = Runner.capture("/bin/bash", [Payload.uninstallScript.path, "--dry-run"], env: preEnv)
        check("uninstall.sh --dry-run", un.0 == 0, un.1)

        let menu = Runner.capture("/bin/bash", [Payload.menuScript.path, "--help"], env: env)
        check("8ball.sh --help", menu.0 == 0 && menu.1.contains("NINEBALL_BUNDLE_URL"), menu.0 == 0 ? "" : menu.1)

        try? fm.removeItem(at: tmp)
        print(failures == 0 ? "SELF-TEST PASSED" : "SELF-TEST FAILED (\(failures))")
        return failures == 0 ? 0 : 1
    }
}
