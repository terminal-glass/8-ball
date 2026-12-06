import AppKit
import SwiftUI

struct ContentView: View {
    @EnvironmentObject var runner: Runner
    @EnvironmentObject var links: LinkInbox
    @State private var hardware = HardwareInfo.current()
    @State private var showPaid = false
    @State private var paidURL = ""
    @State private var paidSHA = ""
    @State private var paidBusy = false
    @State private var paidError: String?
    @State private var confirmUninstall = false
    @State private var removeOllama = false

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            header
            hardwareCard
            options
            logArea
        }
        .padding(20)
        .frame(minWidth: 720, minHeight: 640)
        .onChange(of: links.paid?.url ?? "") { _ in
            if let p = links.paid { paidURL = p.url; paidSHA = p.sha; showPaid = true }
        }
        .sheet(isPresented: $showPaid) { paidSheet }
        .alert("Remove 8-BALL from this Mac?", isPresented: $confirmUninstall) {
            Button("Remove", role: .destructive) {
                runner.run(title: "Uninstall", script: Payload.uninstallScript,
                           arguments: removeOllama ? ["--remove-ollama"] : [])
            }
            Button("Cancel", role: .cancel) {}
        } message: {
            Text(removeOllama
                 ? "This removes the model 8-BALL downloaded, its settings and logs, and Ollama if 8-BALL installed it. Models you had before stay."
                 : "This removes the model 8-BALL downloaded, its settings and logs. Ollama and models you had before stay.")
        }
    }

    private var header: some View {
        HStack {
            Text("🎱 8-BALL").font(.largeTitle.bold())
            Text("private AI, sized to your Mac").foregroundStyle(.secondary)
            Spacer()
            Text("v\(Payload.version)").font(.caption).foregroundStyle(.secondary)
        }
    }

    private var hardwareCard: some View {
        GroupBox("This Mac") {
            VStack(alignment: .leading, spacing: 4) {
                Text("\(hardware.isAppleSilicon ? "Apple Silicon" : "Intel") · \(hardware.memoryGiB) GB memory · \(hardware.freeDiskGiB) GB free · macOS \(hardware.versionString)")
                Text("First model to try: \(hardware.firstModel) (smaller ones are tried if it doesn't pass)")
                    .foregroundStyle(.secondary)
                ForEach(hardware.problems, id: \.self) { Text("⚠️ \($0)").foregroundStyle(.red) }
            }
            .frame(maxWidth: .infinity, alignment: .leading)
        }
    }

    private var options: some View {
        let blocked = runner.isRunning || !hardware.problems.isEmpty
        return VStack(spacing: 8) {
            optionRow(1, "Hardware test and free trial", "No license needed. Installs Ollama and the largest model that runs well here.",
                      enabled: !blocked) { runMenu(1, "Free trial") }
            optionRow(2, "ColorsChat AI", "Paid license. Opens the signed ColorsChat AI installer from your purchase email.",
                      enabled: !runner.isRunning) { showPaid = true }
            optionRow(3, "TerminalGlass Freeware 8-ball Agent",
                      Payload.glassAvailable ? "Free. OpenClaw agent with your local model. (Agent-8 is the commercial version, unlocked with a Glass license.)"
                                             : "Coming soon to Mac. See terminal.glass.",
                      enabled: !blocked && Payload.glassAvailable) { runMenu(3, "Terminal Glass agent") }
            optionRow(4, "9-Ball", Payload.nineBallAvailable ? "OpenClaw agent for the OSAMP network." : "Coming soon to Mac.",
                      enabled: !blocked && Payload.nineBallAvailable) { runMenu(4, "9-Ball") }
            HStack {
                Button("Uninstall…") { confirmUninstall = true }.disabled(runner.isRunning)
                Toggle("Also remove Ollama (only if 8-BALL installed it)", isOn: $removeOllama).toggleStyle(.checkbox)
                Spacer()
                if runner.isRunning { Button("Stop") { runner.cancel() } }
                Button("Show logs") { NSWorkspace.shared.open(Payload.logDir) }
            }
        }
    }

    private func optionRow(_ n: Int, _ title: String, _ detail: String, enabled: Bool, action: @escaping () -> Void) -> some View {
        HStack(alignment: .top) {
            Text("\(n)").font(.title2.bold()).frame(width: 28)
            VStack(alignment: .leading, spacing: 2) {
                Text(title).font(.headline)
                Text(detail).font(.callout).foregroundStyle(.secondary)
            }
            Spacer()
            Button(n == 2 ? "Open…" : "Install", action: action).disabled(!enabled)
        }
        .padding(10)
        .background(RoundedRectangle(cornerRadius: 8).fill(Color(nsColor: .controlBackgroundColor)))
    }

    private var logArea: some View {
        VStack(alignment: .leading, spacing: 6) {
            switch runner.state {
            case .idle: Text("Choose an option.").foregroundStyle(.secondary)
            case .running(let t): HStack { ProgressView().controlSize(.small); Text("\(t)… this can take a while on the first model download.") }
            case .succeeded(let t): Text("✅ \(t) finished.").foregroundStyle(.green)
            case .failed(let t, let code):
                HStack {
                    Text("❌ \(t) stopped (code \(code)). Your Mac was not changed beyond the steps shown below.").foregroundStyle(.red)
                    Spacer()
                    Button("Try again") { retry(t) }
                }
            }
            ScrollViewReader { proxy in
                ScrollView {
                    Text(runner.output.isEmpty ? " " : runner.output)
                        .font(.system(.footnote, design: .monospaced))
                        .textSelection(.enabled)
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .id("end")
                }
                .onChange(of: runner.output) { _ in proxy.scrollTo("end", anchor: .bottom) }
            }
            .frame(minHeight: 180)
            .background(RoundedRectangle(cornerRadius: 6).stroke(Color.secondary.opacity(0.3)))
        }
    }

    private func runMenu(_ option: Int, _ title: String) {
        runner.run(title: title, script: Payload.menuScript, arguments: ["--option", String(option)])
    }

    private func retry(_ title: String) {
        switch title {
        case "Free trial": runMenu(1, title)
        case "Terminal Glass agent": runMenu(3, title)
        case "9-Ball": runMenu(4, title)
        case "Uninstall": confirmUninstall = true
        default: showPaid = true
        }
    }

    private var paidSheet: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text("ColorsChat AI").font(.title2.bold())
            Text("Paste the installer link and SHA-256 from your purchase email. Don't have a license yet? Buy one at colors.chat.")
                .foregroundStyle(.secondary)
            TextField("https://…/ColorsChat-AI.pkg", text: $paidURL).textFieldStyle(.roundedBorder)
            TextField("SHA-256 (64 characters)", text: $paidSHA).textFieldStyle(.roundedBorder)
                .font(.system(.body, design: .monospaced))
            if let paidError { Text(paidError).foregroundStyle(.red).font(.callout) }
            HStack {
                Button("Buy a license") { NSWorkspace.shared.open(URL(string: "https://colors.chat")!) }
                Spacer()
                Button("Cancel") { showPaid = false }
                Button(paidBusy ? "Checking…" : "Verify and open") { startPaid() }
                    .keyboardShortcut(.defaultAction)
                    .disabled(paidBusy || paidURL.isEmpty || paidSHA.isEmpty)
            }
        }
        .padding(20)
        .frame(width: 560)
    }

    private func startPaid() {
        paidError = nil
        let url: URL
        do { url = try PaidHandoff.validate(urlString: paidURL, sha256: paidSHA) } catch {
            paidError = error.localizedDescription; return
        }
        paidBusy = true
        let sha = paidSHA.trimmingCharacters(in: .whitespaces)
        runner.note("▶︎ ColorsChat AI installer")
        Task {
            do {
                let pkg = try await PaidHandoff.fetchAndVerify(url: url, sha256: sha) { msg in
                    DispatchQueue.main.async { runner.note(msg) }
                }
                await MainActor.run {
                    paidBusy = false
                    showPaid = false
                    NSWorkspace.shared.open(pkg)
                }
            } catch {
                await MainActor.run {
                    paidBusy = false
                    paidError = error.localizedDescription
                    runner.note(error.localizedDescription)
                }
            }
        }
    }
}
