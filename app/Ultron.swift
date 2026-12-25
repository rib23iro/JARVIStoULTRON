// De Mac-app van Ultron: een eigen venster rond dezelfde webpagina.
// Start server.py als die nog niet draait en stopt hem weer bij Quit (Command + Q).
// Het venster sluiten verbergt het alleen, zodat herinneringen en "Hey Ultron" blijven werken.
// Bouwen: dubbelklik app/build-app.command.

import AppKit
import WebKit

let map = Bundle.main.object(forInfoDictionaryKey: "UltronMap") as? String ?? ""

func leesPoort() -> Int {
    let tekst = (try? String(contentsOfFile: map + "/config/instellingen.ini", encoding: .utf8)) ?? ""
    for regel in tekst.split(separator: "\n") {
        let delen = regel.split(separator: "=", maxSplits: 1).map { $0.trimmingCharacters(in: .whitespaces) }
        if delen.count == 2, delen[0] == "poort", let poort = Int(delen[1]) { return poort }
    }
    return 8000
}

final class App: NSObject, NSApplicationDelegate, NSWindowDelegate, WKNavigationDelegate, WKUIDelegate {
    let poort = leesPoort()
    lazy var adres = URL(string: "http://localhost:\(poort)/")!
    let logboek = map + "/data/app.log"
    var venster: NSWindow!
    var web: WKWebView!
    var server: Process?      // alleen gezet als de app hem zelf gestart heeft
    var lijn: Pipe?           // gaat deze dicht (ook bij een crash van de app), dan stopt de server
    var stopt = false
    var sluitNaVolledig = false
    let nacht = NSColor(red: 0.043, green: 0.043, blue: 0.051, alpha: 1)

    // ---------- Starten ----------
    func applicationDidFinishLaunching(_ melding: Notification) {
        maakMenu()
        maakVenster()
        toon("Starting Ultron…")
        begin()
    }

    func maakVenster() {
        let inst = WKWebViewConfiguration()
        inst.mediaTypesRequiringUserActionForPlayback = []            // zijn stem mag zonder klik
        inst.preferences.inactiveSchedulingPolicy = .none             // blijft luisteren als het venster dicht is
        inst.preferences.isElementFullscreenEnabled = true
        web = WKWebView(frame: .zero, configuration: inst)
        web.navigationDelegate = self
        web.uiDelegate = self
        web.underPageBackgroundColor = nacht

        venster = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1280, height: 820),
                           styleMask: [.titled, .closable, .miniaturizable, .resizable], backing: .buffered, defer: false)
        venster.title = "Ultron"
        venster.titleVisibility = .hidden
        venster.titlebarAppearsTransparent = true
        venster.backgroundColor = nacht
        venster.appearance = NSAppearance(named: .darkAqua)
        venster.collectionBehavior = [.fullScreenPrimary]
        venster.minSize = NSSize(width: 420, height: 520)
        venster.isReleasedWhenClosed = false
        venster.delegate = self
        venster.contentView = web
        venster.center()
        venster.setFrameAutosaveName("Ultron")
        venster.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
        if UserDefaults.standard.bool(forKey: "volledig") { venster.toggleFullScreen(nil) }
    }

    /// Draait Ultron al (bijvoorbeeld via start.command), dan gebruiken we die.
    func begin() {
        kijk { staat in
            switch staat {
            case .ultron: self.web.load(URLRequest(url: self.adres))
            case .anders: self.toon("Another program is using port \(self.poort).",
                                    "Close that program, then choose View > Reload.")
            case .niets: self.startServer()
            }
        }
    }

    enum Staat { case ultron, anders, niets }

    func kijk(_ klaar: @escaping (Staat) -> Void) {
        var vraag = URLRequest(url: adres, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: 3)
        vraag.httpShouldHandleCookies = false
        URLSession.shared.dataTask(with: vraag) { data, _, fout in
            let tekst = data.flatMap { String(data: $0, encoding: .utf8) } ?? ""
            let staat: Staat = tekst.contains("<title>Ultron</title>") ? .ultron
                : (fout as? URLError)?.code == .cannotConnectToHost ? .niets : .anders
            DispatchQueue.main.async { klaar(staat) }
        }.resume()
    }

    func startServer() {
        if server?.isRunning == true { return }
        let bestanden = FileManager.default
        let nodig = try? Data(contentsOf: URL(fileURLWithPath: map + "/requirements.txt"))
        let staatEr = try? Data(contentsOf: URL(fileURLWithPath: map + "/.venv/geinstalleerd.txt"))
        guard bestanden.isExecutableFile(atPath: map + "/.venv/bin/python"), nodig != nil, nodig == staatEr else {
            return toon("Ultron needs its setup first.",
                        "Double-click start.command in \(map) once. Then choose View > Reload.")
        }
        try? bestanden.createDirectory(atPath: map + "/data", withIntermediateDirectories: true)
        bestanden.createFile(atPath: logboek, contents: nil, attributes: [.posixPermissions: 0o600])

        let p = Process(), pijp = Pipe()
        p.executableURL = URL(fileURLWithPath: "/bin/zsh")
        // caffeinate houdt je Mac wakker zolang Ultron draait en de oplader erin zit.
        p.arguments = ["-f", "-c", """
            exec 3<&0
            .venv/bin/python -u server.py </dev/null 3<&- & s=$!
            caffeinate -s -w $s 3<&- &
            ( cat <&3 >/dev/null; kill -TERM $s 2>/dev/null ) &
            wait $s
            """]
        p.currentDirectoryURL = URL(fileURLWithPath: map)
        p.standardInput = pijp
        if let schrijf = FileHandle(forWritingAtPath: logboek) { p.standardOutput = schrijf; p.standardError = schrijf }
        p.terminationHandler = { _ in DispatchQueue.main.async { self.gestopt() } }
        do { try p.run() } catch { return toon("Ultron could not start.", error.localizedDescription) }
        server = p
        lijn = pijp
        wacht(tot: Date().addingTimeInterval(90))
    }

    func wacht(tot einde: Date) {
        guard server?.isRunning == true else { return }  // gestopt() vertelt wat er mis is
        kijk { staat in
            if staat == .ultron { self.web.load(URLRequest(url: self.adres)); return }
            if Date() > einde { self.toon("Starting takes too long.", "Choose Ultron > Show Log to see why."); return }
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.4) { self.wacht(tot: einde) }
        }
    }

    func gestopt() {
        server = nil
        lijn = nil
        if stopt { NSApp.reply(toApplicationShouldTerminate: true); return }
        let laatste = ((try? String(contentsOfFile: logboek, encoding: .utf8)) ?? "")
            .split(separator: "\n").suffix(3).joined(separator: "\n")
        toon("Ultron stopped.", laatste + "\n\nChoose View > Reload to start it again.")
    }

    /// Een eigen bericht in het venster, als de echte pagina er (nog) niet is.
    func toon(_ kop: String, _ uitleg: String = "") {
        func veilig(_ t: String) -> String {
            t.replacingOccurrences(of: "&", with: "&amp;").replacingOccurrences(of: "<", with: "&lt;")
        }
        web.loadHTMLString("""
            <meta charset="utf-8"><style>body{background:#0b0b0d;color:#ececee;font:18px "Avenir Next",system-ui;height:90vh;
            display:grid;place-content:center;text-align:center}p{color:#9b9ca3;font-size:14px;white-space:pre-wrap;max-width:640px}</style>
            <h2>\(veilig(kop))</h2><p>\(veilig(uitleg))</p>
            """, baseURL: nil)
    }

    // ---------- Sluiten en stoppen ----------
    func windowShouldClose(_ v: NSWindow) -> Bool {
        if v.styleMask.contains(.fullScreen) { sluitNaVolledig = true; v.toggleFullScreen(nil) } else { v.orderOut(nil) }
        return false
    }
    func windowDidEnterFullScreen(_ m: Notification) { UserDefaults.standard.set(true, forKey: "volledig") }
    func windowDidExitFullScreen(_ m: Notification) {
        if sluitNaVolledig { sluitNaVolledig = false; venster.orderOut(nil) }  // de keuze blijft: volledig
        else if !stopt { UserDefaults.standard.set(false, forKey: "volledig") }
    }

    func applicationShouldHandleReopen(_ app: NSApplication, hasVisibleWindows zichtbaar: Bool) -> Bool {
        if !zichtbaar { toonVenster() }
        return true
    }
    @objc func toonVenster() {
        let was = venster.isVisible
        venster.makeKeyAndOrderFront(nil)
        if !was, UserDefaults.standard.bool(forKey: "volledig"), !venster.styleMask.contains(.fullScreen) {
            venster.toggleFullScreen(nil)
        }
    }

    func applicationShouldTerminate(_ app: NSApplication) -> NSApplication.TerminateReply {
        guard let p = server, p.isRunning else { return .terminateNow }
        stopt = true
        try? lijn?.fileHandleForWriting.close()
        DispatchQueue.main.asyncAfter(deadline: .now() + 8) { NSApp.reply(toApplicationShouldTerminate: true) }
        return .terminateLater
    }

    // ---------- Webpagina ----------
    func vanOns(_ url: URL?) -> Bool { url?.scheme == "http" && url?.host == "localhost" && url?.port == poort }

    // Alles buiten Ultron (Wikipedia, inloggen bij WHOOP) opent in je gewone browser.
    func webView(_ w: WKWebView, decidePolicyFor actie: WKNavigationAction,
                 decisionHandler besluit: @escaping (WKNavigationActionPolicy) -> Void) {
        let url = actie.request.url
        if vanOns(url) || url?.scheme == "about" { return besluit(.allow) }
        if let url, url.scheme == "https" { NSWorkspace.shared.open(url) }
        besluit(.cancel)
    }
    func webView(_ w: WKWebView, createWebViewWith c: WKWebViewConfiguration, for actie: WKNavigationAction,
                 windowFeatures: WKWindowFeatures) -> WKWebView? {
        if let url = actie.request.url, url.scheme == "https" { NSWorkspace.shared.open(url) }
        return nil
    }
    func webViewWebContentProcessDidTerminate(_ w: WKWebView) { herlaad() }

    // Alleen Ultrons eigen pagina mag de microfoon; je Mac vraagt het je zelf ook één keer.
    func webView(_ w: WKWebView, requestMediaCapturePermissionFor bron: WKSecurityOrigin, initiatedByFrame f: WKFrameInfo,
                 type: WKMediaCaptureType, decisionHandler besluit: @escaping (WKPermissionDecision) -> Void) {
        besluit(type == .microphone && bron.host == "localhost" && bron.port == poort ? .grant : .deny)
    }

    func vraag(_ tekst: String, metNee: Bool, _ klaar: @escaping (Bool) -> Void) {
        let a = NSAlert()
        a.messageText = tekst
        a.addButton(withTitle: "OK")
        if metNee { a.addButton(withTitle: "Cancel") }
        a.beginSheetModal(for: venster) { klaar($0 == .alertFirstButtonReturn) }
    }
    func webView(_ w: WKWebView, runJavaScriptConfirmPanelWithMessage t: String, initiatedByFrame f: WKFrameInfo,
                 completionHandler klaar: @escaping (Bool) -> Void) { vraag(t, metNee: true, klaar) }
    func webView(_ w: WKWebView, runJavaScriptAlertPanelWithMessage t: String, initiatedByFrame f: WKFrameInfo,
                 completionHandler klaar: @escaping () -> Void) { vraag(t, metNee: false) { _ in klaar() } }

    // ---------- Menu ----------
    @objc func herlaad() { begin() }
    @objc func toonLog() {
        NSWorkspace.shared.open([URL(fileURLWithPath: logboek)],
                                withApplicationAt: URL(fileURLWithPath: "/System/Applications/TextEdit.app"),
                                configuration: NSWorkspace.OpenConfiguration())
    }

    func maakMenu() {
        let balk = NSMenu()
        func menu(_ naam: String, _ regels: [NSMenuItem]) {
            let kop = NSMenuItem(), m = NSMenu(title: naam)
            regels.forEach(m.addItem)
            kop.submenu = m
            balk.addItem(kop)
        }
        func regel(_ naam: String, _ actie: Selector, _ toets: String = "", _ extra: NSEvent.ModifierFlags = .command,
                   doel: AnyObject? = nil) -> NSMenuItem {
            let r = NSMenuItem(title: naam, action: actie, keyEquivalent: toets)
            r.keyEquivalentModifierMask = extra
            r.target = doel
            return r
        }
        menu("Ultron", [
            regel("About Ultron", #selector(NSApplication.orderFrontStandardAboutPanel(_:))),
            regel("Show Log", #selector(toonLog), doel: self), .separator(),
            regel("Hide Ultron", #selector(NSApplication.hide(_:)), "h"), .separator(),
            regel("Quit Ultron", #selector(NSApplication.terminate(_:)), "q"),
        ])
        menu("Edit", [
            regel("Undo", Selector(("undo:")), "z"), regel("Redo", Selector(("redo:")), "z", [.command, .shift]), .separator(),
            regel("Cut", #selector(NSText.cut(_:)), "x"), regel("Copy", #selector(NSText.copy(_:)), "c"),
            regel("Paste", #selector(NSText.paste(_:)), "v"), regel("Select All", #selector(NSText.selectAll(_:)), "a"),
        ])
        menu("View", [
            regel("Reload", #selector(herlaad), "r", doel: self),
            regel("Enter Full Screen", #selector(NSWindow.toggleFullScreen(_:)), "f", [.command, .control]),
        ])
        menu("Window", [
            regel("Show Ultron", #selector(toonVenster), "0", doel: self),
            regel("Minimize", #selector(NSWindow.performMiniaturize(_:)), "m"),
            regel("Close Window", #selector(NSWindow.performClose(_:)), "w"),
        ])
        NSApp.mainMenu = balk
    }
}

let app = NSApplication.shared
let baas = App()
app.delegate = baas
app.setActivationPolicy(.regular)
app.run()
