import Foundation

/// Paths inside the app bundle and the environment every installer script gets.
/// The app adds no install logic of its own for options 1, 3 and 4: it runs the
/// same scripts as the Terminal menu (install/mac/8ball.sh), with a bundled
/// Python and Node runtime on PATH so nothing comes from Homebrew or Xcode.
enum Payload {
    static var resources: URL { Bundle.main.resourceURL ?? URL(fileURLWithPath: ".") }
    static var root: URL { resources.appendingPathComponent("payload") }
    static var runtime: URL { resources.appendingPathComponent("runtime") }
    static var menuScript: URL { root.appendingPathComponent("install/mac/8ball.sh") }
    static var uninstallScript: URL { root.appendingPathComponent("install/mac/uninstall.sh") }
    static var verifyOllamaScript: URL { root.appendingPathComponent("install/mac/verify-ollama.sh") }
    static var python: URL { runtime.appendingPathComponent("python/bin/python3") }
    static var node: URL { runtime.appendingPathComponent("node/bin/node") }
    static var npm: URL { runtime.appendingPathComponent("node/bin/npm") }

    static var home: URL { FileManager.default.homeDirectoryForCurrentUser }
    static var stateRoot: URL { home.appendingPathComponent("Library/Application Support/8-BALL") }
    static var logDir: URL { home.appendingPathComponent("Library/Logs/8-BALL") }

    /// Build-time settings written into Info.plist by build.sh.
    static func setting(_ key: String) -> String {
        (Bundle.main.object(forInfoDictionaryKey: key) as? String)?
            .trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
    }

    static var glassBundleURL: String { setting("EightBallGlassBundleURL") }
    static var glassBundleSHA256: String { setting("EightBallGlassBundleSHA256") }
    static var nineBallBundleURL: String { setting("EightBallNineBallBundleURL") }
    static var nineBallBundleSHA256: String { setting("EightBallNineBallBundleSHA256") }
    static var paidTeamID: String { setting("EightBallPaidInstallerTeamID") }
    static var ollamaTeamID: String { setting("EightBallOllamaTeamID") }
    static var version: String { setting("CFBundleShortVersionString") }

    static var glassAvailable: Bool { !glassBundleURL.isEmpty && !glassBundleSHA256.isEmpty }
    static var nineBallAvailable: Bool { !nineBallBundleURL.isEmpty && !nineBallBundleSHA256.isEmpty }

    static func environment() -> [String: String] {
        let base = ProcessInfo.processInfo.environment
        var env: [String: String] = [:]
        for key in ["HOME", "USER", "LOGNAME", "TMPDIR", "LANG", "SHELL"] {
            if let v = base[key] { env[key] = v }
        }
        if env["LANG"] == nil { env["LANG"] = "en_US.UTF-8" }
        let path = [
            runtime.appendingPathComponent("python/bin").path,
            runtime.appendingPathComponent("node/bin").path,
            "/Applications/Ollama.app/Contents/Resources",
            home.appendingPathComponent("Applications/Ollama.app/Contents/Resources").path,
            "/usr/bin", "/bin", "/usr/sbin", "/sbin",
        ]
        env["PATH"] = path.joined(separator: ":")
        env["EIGHTBALL_PYTHON"] = python.path
        env["EIGHTBALL_RUNTIME_DIR"] = runtime.path
        env["EIGHTBALL_NODE"] = node.path
        env["EIGHTBALL_NPM"] = npm.path
        env["EIGHTBALL_INSTALL_OLLAMA"] = "1"
        env["EIGHTBALL_GUI"] = "1"
        env["NO_COLOR"] = "1"
        // npm installs (OpenClaw) go to the user's own prefix, never /usr/local.
        env["NPM_CONFIG_PREFIX"] = home.appendingPathComponent(".8ball-node").path
        if !ollamaTeamID.isEmpty { env["OLLAMA_TEAM_ID"] = ollamaTeamID }
        if glassAvailable {
            env["GLASS_BUNDLE_URL"] = glassBundleURL
            env["GLASS_BUNDLE_SHA256"] = glassBundleSHA256
        }
        if nineBallAvailable {
            env["NINEBALL_BUNDLE_URL"] = nineBallBundleURL
            env["NINEBALL_BUNDLE_SHA256"] = nineBallBundleSHA256
        }
        return env
    }
}

/// What the app can see about this Mac before installing anything.
struct HardwareInfo {
    let architecture: String
    let memoryGiB: Int
    let freeDiskGiB: Int
    let macOSVersion: OperatingSystemVersion

    static func current() -> HardwareInfo {
        var sys = utsname()
        uname(&sys)
        let machine = withUnsafePointer(to: &sys.machine) {
            $0.withMemoryRebound(to: CChar.self, capacity: Int(_SYS_NAMELEN)) { String(cString: $0) }
        }
        let mem = Int(ProcessInfo.processInfo.physicalMemory / 1_073_741_824)
        var free = 0
        if let values = try? Payload.home.resourceValues(forKeys: [.volumeAvailableCapacityForImportantUsageKey]),
           let bytes = values.volumeAvailableCapacityForImportantUsage {
            free = Int(bytes / 1_073_741_824)
        }
        return HardwareInfo(architecture: machine, memoryGiB: mem, freeDiskGiB: free,
                            macOSVersion: ProcessInfo.processInfo.operatingSystemVersion)
    }

    var versionString: String {
        "\(macOSVersion.majorVersion).\(macOSVersion.minorVersion).\(macOSVersion.patchVersion)"
    }
    var isAppleSilicon: Bool { architecture == "arm64" }
    var macOSSupported: Bool { macOSVersion.majorVersion >= 14 }
    /// Mirrors install/mac/lib/macos-common.sh: the smallest model needs 3 GiB free.
    var diskSupported: Bool { freeDiskGiB >= 3 }

    /// Same ladder as mac_build_candidate_ladder, shown before anything is installed.
    var firstModel: String {
        switch memoryGiB {
        case 24...: return "qwen3:14b"
        case 12...: return "qwen3:8b"
        case 8...: return "qwen3:4b"
        case 4...: return "qwen3:1.7b"
        default: return "qwen3:0.6b"
        }
    }

    var problems: [String] {
        var out: [String] = []
        if !macOSSupported { out.append("macOS 14 or newer is required (this Mac has \(versionString)).") }
        if !(architecture == "arm64" || architecture == "x86_64") { out.append("Unknown Mac architecture: \(architecture).") }
        if !diskSupported { out.append("At least 3 GB of free disk space is needed (\(freeDiskGiB) GB free).") }
        return out
    }

    var json: String {
        """
        {"architecture":"\(architecture)","memory_gib":\(memoryGiB),"free_disk_gib":\(freeDiskGiB),\
        "macos":"\(versionString)","macos_supported":\(macOSSupported),"first_model":"\(firstModel)"}
        """
    }
}
