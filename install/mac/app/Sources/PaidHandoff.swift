import CryptoKit
import Foundation

/// Option 2: hand off to the ColorsChat AI paid installer.
///
/// This app holds no license logic and never sees a license key. The buyer's
/// purchase email gives an HTTPS link to a signed .pkg and its SHA-256 (or an
/// eightball://paid?url=...&sha256=... link that fills both in). The app:
///   1. downloads the .pkg over HTTPS,
///   2. checks the SHA-256,
///   3. checks the Developer ID Installer signature with pkgutil and Gatekeeper
///      (spctl), and the Team ID when EightBallPaidInstallerTeamID is set,
///   4. opens it in Apple's Installer, which runs the paid activation.
/// See docs/mac-installer-interface.md for the contract with the paid side.
enum PaidHandoff {
    enum Failure: LocalizedError {
        case badURL, badChecksumFormat, download(String), checksum(String), signature(String), gatekeeper(String), team(String)
        var errorDescription: String? {
            switch self {
            case .badURL: return "The installer link must start with https:// and end in .pkg."
            case .badChecksumFormat: return "The SHA-256 must be 64 characters (0-9, a-f)."
            case .download(let m): return "Couldn't download the installer: \(m)"
            case .checksum(let got): return "The installer failed its SHA-256 check (got \(got)). Nothing was opened."
            case .signature(let m): return "The installer is not signed with a valid Developer ID Installer certificate. Nothing was opened.\n\(m)"
            case .gatekeeper(let m): return "macOS Gatekeeper rejected the installer (not notarized). Nothing was opened.\n\(m)"
            case .team(let m): return "The installer is signed by a different developer than expected. Nothing was opened.\n\(m)"
            }
        }
    }

    static func validate(urlString: String, sha256: String) throws -> URL {
        guard let url = URL(string: urlString.trimmingCharacters(in: .whitespaces)),
              url.scheme?.lowercased() == "https",
              url.path.lowercased().hasSuffix(".pkg") else { throw Failure.badURL }
        let sha = sha256.trimmingCharacters(in: .whitespaces).lowercased()
        guard sha.count == 64, sha.allSatisfy({ $0.isHexDigit }) else { throw Failure.badChecksumFormat }
        return url
    }

    /// Downloads and verifies. Returns the local .pkg, ready to open.
    static func fetchAndVerify(url: URL, sha256: String, log: @escaping (String) -> Void) async throws -> URL {
        log("Downloading \(url.host ?? "installer")…")
        let tmp: URL
        do {
            let (file, response) = try await URLSession.shared.download(from: url)
            if let http = response as? HTTPURLResponse, !(200...299).contains(http.statusCode) {
                throw Failure.download("HTTP \(http.statusCode)")
            }
            tmp = file
        } catch let f as Failure {
            throw f
        } catch {
            throw Failure.download(error.localizedDescription)
        }
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent("8ball-paid-\(UUID().uuidString)")
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        let pkg = dir.appendingPathComponent(url.lastPathComponent)
        try FileManager.default.moveItem(at: tmp, to: pkg)

        let got = try sha256Hex(of: pkg)
        guard got == sha256.lowercased() else {
            try? FileManager.default.removeItem(at: dir)
            throw Failure.checksum(got)
        }
        log("SHA-256 matches.")

        let (sigStatus, sigOut) = Runner.capture("/usr/sbin/pkgutil", ["--check-signature", pkg.path])
        guard sigStatus == 0, sigOut.contains("Developer ID Installer") else {
            try? FileManager.default.removeItem(at: dir)
            throw Failure.signature(sigOut)
        }
        let team = Payload.paidTeamID
        if !team.isEmpty, !sigOut.contains("(\(team))") {
            try? FileManager.default.removeItem(at: dir)
            throw Failure.team(sigOut)
        }
        log("Signature OK.")

        let (gkStatus, gkOut) = Runner.capture("/usr/sbin/spctl", ["--assess", "--type", "install", "-v", pkg.path])
        guard gkStatus == 0 else {
            try? FileManager.default.removeItem(at: dir)
            throw Failure.gatekeeper(gkOut)
        }
        log("Gatekeeper accepts it (notarized). Opening Installer…")
        return pkg
    }

    static func sha256Hex(of file: URL) throws -> String {
        let h = try FileHandle(forReadingFrom: file)
        defer { try? h.close() }
        var hasher = SHA256()
        while true {
            let chunk = h.readData(ofLength: 4 << 20)
            if chunk.isEmpty { break }
            hasher.update(data: chunk)
        }
        return hasher.finalize().map { String(format: "%02x", $0) }.joined()
    }

    /// eightball://paid?url=<https link>&sha256=<hex>. Only fills the form;
    /// the buyer still presses the button.
    static func parse(link: URL) -> (url: String, sha: String)? {
        guard link.scheme?.lowercased() == "eightball", link.host?.lowercased() == "paid",
              let items = URLComponents(url: link, resolvingAgainstBaseURL: false)?.queryItems else { return nil }
        let u = items.first { $0.name == "url" }?.value ?? ""
        let s = items.first { $0.name == "sha256" }?.value ?? ""
        return (u.isEmpty && s.isEmpty) ? nil : (u, s)
    }
}
