// Ranvi_Asistente_IA: ventana nativa + isla del notch + vigilancia de Descargas y Escritorio.
// Arranca el servidor local (Python), muestra la interfaz y vigila en segundo plano. No usa Internet.
// Cerrar la ventana NO cierra la app: sigue vigilando desde el notch. Para salir: ⌘Q o el icono de la barra de menús.
import Cocoa
import WebKit
import ServiceManagement
import EventKit

final class AppDelegate: NSObject, NSApplicationDelegate, WKNavigationDelegate, WKUIDelegate, NSWindowDelegate, NSMenuDelegate,
                         WKScriptMessageHandler {
    var window: NSWindow!
    var web: WKWebView!
    var servidor: Process?
    var cerrando = false
    var salidaError = ""
    var caidasSeguidas = 0
    var tokenServidor = ""
    var tokenApp = ""
    var paginaLista = false
    var pendienteRevisar = false
    var actividad: NSObjectProtocol?
    var itemBarra: NSStatusItem!
    let isla = IslaController()
    var vigilante: Vigilante!
    let fuentes = Fuentes()
    var funcionPendiente: String?
    /// JavaScript para cuando la página termine de cargar («Devolver…» desde el notch con la ventana cerrada).
    var jsPendiente: String?
    var atajoNota: AtajoGlobal?
    /// Dirección de la página local; sirve para recargarla si no termina de cargar.
    var urlPagina: URL?
    var intentosCarga = 0

    // MARK: arranque
    func applicationDidFinishLaunching(_ notification: Notification) {
        reubicarInicioDeSesion()
        construirMenu()
        vigilante = Vigilante(isla: isla)
        vigilante.abrirVentana = { [weak self] revisar in self?.mostrarVentana(revisar: revisar) }
        vigilante.alActualizar = { [weak self] r in self?.actualizarBarra(r) }
        vigilante.abrirFuncion = { [weak self] nombre in self?.mostrarFuncion(nombre) }
        vigilante.alCambiarNotas = { [weak self] in
            guard let self = self, self.paginaLista else { return }
            self.web.evaluateJavaScript("if(typeof cargarNotas==='function'){cargarNotas()}", completionHandler: nil)
        }
        vigilante.alCambiarEquipo = { [weak self] in
            guard let self = self, self.paginaLista else { return }
            self.web.evaluateJavaScript("if(typeof cargarEquipo==='function'){cargarEquipo();if(contexto()==='inicio')cargarMiDia()}", completionHandler: nil)
        }
        vigilante.devolverEnVentana = { [weak self] id in self?.devolverEnVentana(id) }
        atajoNota = AtajoGlobal { [weak self] in self?.vigilante.manejar(.notaNueva) }      // ⌃⌥N: nota rápida en el notch
        fuentes.enviar = { [weak self] tipo, items in
            self?.vigilante.llamar("/api/plazos/fuentes", post: ["tipo": tipo, "items": items], tiempo: 60) { _, e in
                if let e = e { Registro.escribir("fuentes \(tipo) error=\(e)") }
            }
        }
        fuentes.enviarBandeja = { [weak self] datos in
            self?.vigilante.llamar("/api/correos/bandeja", post: datos, tiempo: 60) { d, e in
                if let e = e { Registro.escribir("bandeja error=\(e)") }
                self?.vigilante.revisarCorreos()
                // «Esperando respuesta»: el motor pide el texto de los enviados nuevos que siguen sin respuesta
                guard let pedidos = d?["leer_enviados"] as? [[String: Any]], !pedidos.isEmpty else { return }
                self?.fuentes.leerTextosEnviados(pedidos) { textos in
                    self?.vigilante.llamar("/api/esperando/textos", post: ["textos": textos], tiempo: 60) { _, e in
                        if let e = e { Registro.escribir("esperando textos error=\(e)") }
                        self?.vigilante.revisarCorreos()
                    }
                }
            }
        }
        crearItemBarra()
        // Agentica: al despertar el Mac se pone al día (la red tarda un poco en volver)
        NSWorkspace.shared.notificationCenter.addObserver(forName: NSWorkspace.didWakeNotification, object: nil, queue: .main) { [weak self] _ in
            DispatchQueue.main.asyncAfter(deadline: .now() + 20) {
                self?.vigilante.llamar("/api/agentica/consultar", post: [:], tiempo: 90) { _, _ in }
            }
        }

        let conf = WKWebViewConfiguration()
        conf.userContentController.add(self, name: "ranvi")     // la ventana le pide cosas a la app (Claude, correo…)
        web = WKWebView(frame: .zero, configuration: conf)
        web.navigationDelegate = self
        web.uiDelegate = self
        web.underPageBackgroundColor = .black
        web.setValue(false, forKey: "drawsBackground")        // sin destello blanco mientras carga
        window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1220, height: 800),
                          styleMask: [.titled, .closable, .miniaturizable, .resizable], backing: .buffered, defer: false)
        window.title = "Ranvi_Asistente_IA"
        // Modo oscuro siempre, como Coucou: ventana negra con la barra de título integrada
        window.appearance = NSAppearance(named: .darkAqua)
        window.backgroundColor = .black
        window.titlebarAppearsTransparent = true
        window.minSize = NSSize(width: 640, height: 460)         // por debajo de 900 pt el panel de funciones pasa a ser un cajón (CSS)
        window.contentView = web
        window.delegate = self
        window.isReleasedWhenClosed = false
        window.center()
        window.setFrameAutosaveName("RanviAsistenteIAVentana")
        if let vis = (window.screen ?? NSScreen.main)?.visibleFrame, window.frame.width > vis.width || window.frame.height > vis.height {   // una ventana guardada en una pantalla mayor
            var f = window.frame
            f.size.width = min(f.width, vis.width); f.size.height = min(f.height, vis.height)
            f.origin.x = max(vis.minX, min(f.origin.x, vis.maxX - f.width)); f.origin.y = max(vis.minY, min(f.origin.y, vis.maxY - f.height))
            window.setFrame(f, display: false)
        }
        mostrar(titulo: "Iniciando…", detalle: "Preparando a Ranvi.")

        // Si macOS me abrió al iniciar sesión, me quedo en el notch sin abrir la ventana.
        let sinVentana = abiertoAlIniciarSesion() || ProcessInfo.processInfo.environment["RANVI_SIN_VENTANA"] == "1"
        if !sinVentana { window.makeKeyAndOrderFront(nil); NSApp.activate(ignoringOtherApps: true) }

        // La vigilancia no debe dormirse (App Nap) cuando la ventana está oculta; el Mac sí puede dormir.
        actividad = ProcessInfo.processInfo.beginActivity(options: [.userInitiatedAllowingIdleSystemSleep],
                                                          reason: "Vigilancia de Descargas y Escritorio")
        iniciarServidor()
    }

    /// ¿Lo lanzó el sistema como elemento de inicio de sesión? (evento «oapp» con la propiedad 'lgit')
    func abiertoAlIniciarSesion() -> Bool {
        guard let ev = NSAppleEventManager.shared().currentAppleEvent else { return false }
        return ev.paramDescriptor(forKeyword: AEKeyword(0x70726474))?.enumCodeValue == OSType(0x6c676974)   // 'prdt' == 'lgit'
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { false }

    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool {
        mostrarVentana(revisar: false)
        return true
    }

    func windowShouldClose(_ sender: NSWindow) -> Bool {      // cerrar = esconder; la app sigue vigilando
        sender.orderOut(nil)
        return false
    }

    func applicationWillTerminate(_ notification: Notification) {
        cerrando = true
        if let p = servidor, p.isRunning {
            (p.standardInput as? Pipe)?.fileHandleForWriting.closeFile()    // el servidor se apaga al cerrarse su entrada
            p.terminate()
        }
    }

    func mostrarVentana(revisar: Bool) {
        NSApp.activate(ignoringOtherApps: true)
        window.makeKeyAndOrderFront(nil)
        if !paginaLista { intentosCarga = 0; cargarPagina() }        // ventana en negro: se intenta de nuevo al abrirla
        if revisar {
            if paginaLista { web.evaluateJavaScript("escanear('ambos')", completionHandler: nil) }
            else { pendienteRevisar = true }
        }
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        guard webView.url?.host == "127.0.0.1" else { return }
        paginaLista = true
        intentosCarga = 0
        if pendienteRevisar { pendienteRevisar = false; web.evaluateJavaScript("escanear('ambos')", completionHandler: nil) }
        if let f = funcionPendiente { funcionPendiente = nil; abrirFuncionEnPagina(f) }
        if let js = jsPendiente { jsPendiente = nil; web.evaluateJavaScript(js, completionHandler: nil) }
    }

    /// Si el proceso de la página se cae, se vuelve a cargar (en vez de dejar la ventana en negro).
    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
        Registro.escribir("proceso web terminado: recargando")
        paginaLista = false
        cargarPagina()
    }

    /// Si la carga falla, se reintenta (con un límite) en vez de dejar la ventana en negro.
    func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) {
        Registro.escribir("la página falló: \(error.localizedDescription)")
        reintentarCarga()
    }

    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        Registro.escribir("la página no cargó: \(error.localizedDescription)")
        reintentarCarga()
    }

    /// Carga la página local y vigila que termine: si a los 6 s no está lista, vuelve a intentarlo (hasta 10 veces).
    func cargarPagina() {
        guard let url = urlPagina else { return }
        paginaLista = false
        web.load(URLRequest(url: url))
        let intento = intentosCarga
        DispatchQueue.main.asyncAfter(deadline: .now() + 6) { [weak self] in
            guard let self = self, !self.paginaLista, self.intentosCarga == intento else { return }
            Registro.escribir("la página no terminó de cargar: recargando")
            self.reintentarCarga()
        }
    }

    private func reintentarCarga() {
        guard !paginaLista, intentosCarga < 10 else { return }
        intentosCarga += 1
        DispatchQueue.main.asyncAfter(deadline: .now() + 1) { [weak self] in
            guard let self = self, !self.paginaLista else { return }
            self.cargarPagina()
        }
    }

    /// ⌘R: recarga la ventana a mano.
    @objc func recargarVentana() {
        intentosCarga = 0
        cargarPagina()
    }

    /// Abre la ventana en una función del panel lateral (buscar, plazos, soltar, organizar).
    func mostrarFuncion(_ nombre: String) {
        NSApp.activate(ignoringOtherApps: true)
        window.makeKeyAndOrderFront(nil)
        if paginaLista { abrirFuncionEnPagina(nombre) } else { funcionPendiente = nombre }
    }

    /// «Devolver…» desde el notch: abre «Equipo» y pide el motivo en la ventana. El id solo lleva letras, números, - y _.
    func devolverEnVentana(_ id: String) {
        let seguro = String(id.unicodeScalars.filter { CharacterSet.alphanumerics.contains($0) && $0.isASCII || $0 == "-" || $0 == "_" }.prefix(80))
        guard !seguro.isEmpty else { return }
        mostrarFuncion("equipo")
        let js = "if(typeof devolverTarea==='function'){devolverTarea('\(seguro)')}"
        if paginaLista {
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.3) { [weak self] in self?.web.evaluateJavaScript(js, completionHandler: nil) }
        } else { jsPendiente = js }
    }

    private func abrirFuncionEnPagina(_ nombre: String) {
        let seguro = nombre.filter { $0.isLetter }
        web.evaluateJavaScript("abrirFuncion('\(seguro)')", completionHandler: nil)
    }

    /// Mensajes de la ventana: llevar a Claude, abrir un correo o el calendario. Solo acepta la página local.
    func userContentController(_ uc: WKUserContentController, didReceive message: WKScriptMessage) {
        guard message.frameInfo.securityOrigin.host == "127.0.0.1", let d = message.body as? [String: Any],
              let accion = d["accion"] as? String else { return }
        switch accion {
        case "tema":
            // Modo claro u oscuro de la ventana (barra de título, fondo y menús). La isla del notch siempre es oscura: se funde con el notch.
            let claro = (d["valor"] as? String) == "claro"
            let fondo = claro ? NSColor(red: 0.957, green: 0.961, blue: 0.969, alpha: 1) : NSColor.black
            window.appearance = NSAppearance(named: claro ? .aqua : .darkAqua)
            window.backgroundColor = fondo
            web.underPageBackgroundColor = fondo
            NSApp.appearance = NSAppearance(named: claro ? .aqua : .darkAqua)
        case "personaje":                        // «Personalizar a Ranvi»: el notch cambia de cara al momento
            if let v = (d["valor"] as? String).flatMap(PersonajeVisual.init(rawValue:)) { isla.modelo.visual = v }
        case "claude":
            var archivo: String? = nil
            if let a = d["archivo"] as? String, !a.isEmpty {
                let docs = (NSHomeDirectory() as NSString).appendingPathComponent("Documents")
                let ruta = a.hasPrefix("/") ? a : (docs as NSString).appendingPathComponent(a)
                let real = (ruta as NSString).resolvingSymlinksInPath
                if real.hasPrefix(docs + "/") { archivo = real }
            }
            Fuentes.llevarAClaude(texto: String((d["texto"] as? String ?? "").prefix(10000)), archivo: archivo)    // 10 000: la lista de correos elegidos lleva contexto
        case "correo":
            if let id = d["id"] as? String { Fuentes.abrirCorreo(id) }
        case "claudeCorreo":                     // «Responder con Claude» desde Correos por responder
            Fuentes.llevarCorreoAClaude(cuenta: d["cuenta"] as? String ?? "", buzon: d["buzon"] as? String ?? "",
                                        id: d["id"] as? String ?? "", pos: d["pos"] as? String ?? "",
                                        peticion: String((d["texto"] as? String ?? "").prefix(6000)),
                                        enviado: d["enviado"] as? Bool ?? false)
        case "salud":                            // permisos y estado que solo conoce la app: se devuelven a la página
            enviarSaludNativa()
        case "plazoCalendario":                  // «Añadir a Calendario» en Plazos
            fuentes.crearEventoPlazo(id: String((d["id"] as? String ?? "").prefix(40)), titulo: d["titulo"] as? String ?? "",
                                     fecha: d["fecha"] as? String ?? "", detalle: d["detalle"] as? String ?? "") { [weak self] ok, mensaje in
                let r: [String: Any] = ["id": String((d["id"] as? String ?? "").prefix(40)), "ok": ok, "mensaje": mensaje]
                guard let j = try? JSONSerialization.data(withJSONObject: r), let t = String(data: j, encoding: .utf8) else { return }
                DispatchQueue.main.async { self?.web.evaluateJavaScript("if(typeof plazoEnCalendario==='function'){plazoEnCalendario(\(t))}", completionHandler: nil) }
            }
        case "permiso":                          // «Salud de Ranvi»: un botón por permiso (primer uso)
            darPermiso(d["cual"] as? String ?? "")
        case "calendario":
            Fuentes.abrirCalendario()
        case "actualizarFuentes":
            fuentes.leerCalendario()
        case "revisarCorreo":
            fuentes.revisarCorreoAhora()
        case "leerCorreos":                      // «Atendida» / «No requiere respuesta»: marcarlos como leídos en Mail
            fuentes.marcarLeidos(d["mensajes"] as? [[String: Any]] ?? [])
        case "agenticaConectar":
            conectarAgentica(String((d["texto"] as? String ?? "").prefix(600)))
        case "agenticaDesconectar":
            desconectarAgentica()
        default: break
        }
    }

    // MARK: Agentica (fase 6): la clave vive en el Llavero; el motor la recibe solo en memoria
    /// El Llavero se lee fuera del hilo principal: si macOS pide permiso, la ventana no se congela mientras tanto.
    func pasarClaveAgentica() {
        DispatchQueue.global(qos: .userInitiated).async { [weak self] in
            guard let k = Llavero.leer() else { return }
            DispatchQueue.main.async {
                self?.vigilante.llamar("/api/agentica/clave", post: ["origen": k.origen, "clave": k.clave, "consultar": true], tiempo: 90) { _, e in
                    if let e = e { Registro.escribir("agentica clave error=\(e)") }
                }
            }
        }
    }

    /// Avisa a la ventana del resultado (sin la clave).
    private func avisarVentanaAgentica(_ datos: [String: Any]) {
        guard paginaLista, let j = try? JSONSerialization.data(withJSONObject: datos),
              let texto = String(data: j, encoding: .utf8) else { return }
        web.evaluateJavaScript("if(typeof agenticaResultado==='function'){agenticaResultado(\(texto))}", completionHandler: nil)
    }

    func conectarAgentica(_ texto: String) {
        let equipo = Host.current().localizedName ?? "Mac"
        vigilante.llamar("/api/agentica/conectar", post: ["texto": texto, "equipo": equipo], tiempo: 90) { [weak self] d, e in
            guard let self = self else { return }
            guard e == nil, let d = d, let origen = d["origen"] as? String, let clave = d["clave"] as? String else {
                self.avisarVentanaAgentica(["ok": false, "error": e ?? "No se pudo conectar."])
                return
            }
            guard Llavero.guardar(origen: origen, clave: clave) else {
                // sin Llavero no se conserva la conexión: se deshace para no dejarla a medias
                self.vigilante.llamar("/api/agentica/desconectar", post: [:]) { _, _ in }
                self.avisarVentanaAgentica(["ok": false, "error": "No pude guardar la clave en el Llavero del Mac."])
                return
            }
            Registro.escribir("agentica conectado a \(origen)")
            self.avisarVentanaAgentica(["ok": true, "cuenta": d["cuenta"] ?? "", "organizacion": d["organizacion"] ?? [:]])
        }
    }

    /// Pide un permiso o lleva al panel de Ajustes del Sistema donde se concede. macOS solo pregunta una vez: si ya se negó,
    /// la única vía es ese panel. No toca nada más.
    func darPermiso(_ cual: String) {
        func ajustes(_ panel: String) {
            if let u = URL(string: "x-apple.systempreferences:com.apple.preference.security?" + panel) { NSWorkspace.shared.open(u) }
        }
        switch cual {
        case "calendario":
            if EKEventStore.authorizationStatus(for: .event) == .notDetermined { fuentes.pedirCalendario() } else { ajustes("Privacy_Calendars") }
        case "carpetas":
            for r in ["Documents", "Downloads", "Desktop"] { _ = try? FileManager.default.contentsOfDirectory(atPath: NSHomeDirectory() + "/" + r) }   // dispara la pregunta de macOS si falta
            ajustes("Privacy_FilesAndFolders")
        case "mail":
            fuentes.revisarCorreoAhora()                       // la primera lectura hace que macOS pregunte por Mail (si se negó: Ajustes → Privacidad → Automatización)
        case "inicio":
            alternarInicio()
        default: return
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 3) { [weak self] in self?.enviarSaludNativa() }
    }

    /// Lo que solo la app sabe (permisos y procesos) para el panel «Salud de Ranvi». No contiene datos personales.
    func enviarSaludNativa() {
        DispatchQueue.global(qos: .userInitiated).async { [weak self] in
            let fm = FileManager.default, casa = NSHomeDirectory()
            func puede(_ r: String) -> Bool { (try? fm.contentsOfDirectory(atPath: casa + "/" + r)) != nil }
            let cal: String
            switch EKEventStore.authorizationStatus(for: .event) {
            case .fullAccess, .authorized: cal = "autorizado"
            case .denied: cal = "denegado"
            case .restricted: cal = "restringido"
            default: cal = "sin_decidir"
            }
            let datos: [String: Any] = [
                "calendario": cal, "documentos": puede("Documents"), "descargas": puede("Downloads"), "escritorio": puede("Desktop"),
                "mail_abierto": NSWorkspace.shared.runningApplications.contains { $0.bundleIdentifier == "com.apple.mail" },
                "inicio_sesion": SMAppService.mainApp.status == .enabled,
                "no_molestar": AjustesApp.enSilencio,
            ]
            guard let j = try? JSONSerialization.data(withJSONObject: datos), let t = String(data: j, encoding: .utf8) else { return }
            DispatchQueue.main.async { self?.web.evaluateJavaScript("if(typeof saludNativa==='function'){saludNativa(\(t))}", completionHandler: nil) }
        }
    }

    func desconectarAgentica() {
        let a = NSAlert()
        a.messageText = "¿Desconectar Ranvi de Agentica?"
        a.informativeText = "Ranvi dejará de ver las tareas del equipo. La clave se anula en Agentica y se borra del Llavero de este Mac. Puedes volver a conectar con un código nuevo."
        a.addButton(withTitle: "Desconectar")
        a.addButton(withTitle: "Cancelar")
        guard a.runModal() == .alertFirstButtonReturn else { return }
        vigilante.llamar("/api/agentica/desconectar", post: [:], tiempo: 30) { [weak self] d, _ in
            Llavero.borrar()
            Registro.escribir("agentica desconectado")
            self?.avisarVentanaAgentica(["ok": true, "desconectado": true, "anulada": d?["anulada"] as? Bool ?? false])
        }
    }

    // MARK: servidor Python
    func buscarPython() -> String? {
        let fm = FileManager.default
        var candidatos: [String] = []
        let uv = NSHomeDirectory() + "/.local/share/uv/python"
        if let items = try? fm.contentsOfDirectory(atPath: uv) {
            for i in items.sorted().reversed() where i.hasPrefix("cpython-3.1") { candidatos.append("\(uv)/\(i)/bin/python3") }
        }
        candidatos += ["/opt/homebrew/bin/python3", "/usr/local/bin/python3", "/usr/bin/python3"]
        return candidatos.first { fm.isExecutableFile(atPath: $0) }
    }

    func iniciarServidor() {
        let fm = FileManager.default
        let env = ProcessInfo.processInfo.environment
        // La carpeta del proyecto la fija la compilación en Info.plist (solo si existe). Sirve para el modo desarrollo y para
        // copiar UNA vez un reglas.json de una versión anterior; la configuración de cada persona vive en su carpeta de datos.
        let casa = env["RANVI_HOME"] ?? (Bundle.main.object(forInfoDictionaryKey: "RanviCasa") as? String) ?? ""
        let recursos = Bundle.main.resourcePath ?? ""
        // SEGURIDAD: el motor que se ejecuta es el que va DENTRO de la app (firmado con ella). Una carpeta editable con
        // permiso de escritura para otros procesos permitiría ejecutar código con los permisos de Mail, Calendario y
        // Documentos. La carpeta del proyecto solo se usa en modo desarrollo explícito: RANVI_DEV=1.
        let desarrollo = env["RANVI_DEV"] == "1" && !casa.isEmpty && fm.fileExists(atPath: casa + "/engine/servidor.py")
        let script = desarrollo ? casa + "/engine/servidor.py" : recursos + "/engine/servidor.py"
        if desarrollo { Registro.escribir("MODO DESARROLLO: motor de \(casa)") }
        let reglasAntiguas = casa.isEmpty ? "" : casa + "/reglas.json"      // solo se copia si aún no hay configuración propia
        guard let py = buscarPython() else {
            mostrar(titulo: "No encuentro Python", detalle: "Instala las herramientas de línea de comandos de Apple (xcode-select --install) y vuelve a abrir la app.")
            return
        }
        guard fm.fileExists(atPath: script) else {
            mostrar(titulo: "No encuentro el motor", detalle: "Falta el archivo: \(script)")
            return
        }
        salidaError = ""
        let arranque = Date()
        let p = Process()
        p.executableURL = URL(fileURLWithPath: py)
        p.arguments = ["-B", script]
        var e = env
        if fm.fileExists(atPath: reglasAntiguas) { e["RANVI_REGLAS_ANTIGUAS"] = reglasAntiguas }
        e["RANVI_VIGILAR"] = "1"
        e["RANVI_BUILD"] = (Bundle.main.object(forInfoDictionaryKey: "CFBundleVersion") as? String) ?? "desarrollo"
        let extractor = recursos + "/extraer_texto"          // lee el texto de los PDF (PDFKit) para encontrar plazos
        if fm.isExecutableFile(atPath: extractor) { e["RANVI_EXTRACTOR"] = extractor }
        e["PYTHONDONTWRITEBYTECODE"] = "1"
        e["PYTHONUTF8"] = "1"
        p.environment = e
        let salida = Pipe(), entrada = Pipe(), error = Pipe()
        p.standardOutput = salida
        p.standardInput = entrada
        p.standardError = error
        salida.fileHandleForReading.readabilityHandler = { [weak self] h in
            let d = h.availableData
            guard !d.isEmpty, let s = String(data: d, encoding: .utf8) else { return }
            for linea in s.split(separator: "\n") {
                if linea.hasPrefix("TOKEN=") { DispatchQueue.main.async { self?.tokenServidor = String(linea.dropFirst(6)) } }
                if linea.hasPrefix("TOKEN_APP=") { DispatchQueue.main.async { self?.tokenApp = String(linea.dropFirst(10)) } }
                if linea.hasPrefix("URL="), let url = URL(string: String(linea.dropFirst(4))) {
                    DispatchQueue.main.async {
                        guard let self = self else { return }
                        self.urlPagina = url
                        self.cargarPagina()      // con reintentos si no termina de cargar
                        self.vigilante.iniciar(base: url, token: self.tokenServidor, tokenApp: self.tokenApp)
                        self.fuentes.iniciar()
                        self.pasarClaveAgentica()
                    }
                }
            }
        }
        error.fileHandleForReading.readabilityHandler = { [weak self] h in
            if let s = String(data: h.availableData, encoding: .utf8), !s.isEmpty { self?.salidaError += s }
        }
        p.terminationHandler = { [weak self] pr in
            DispatchQueue.main.async {
                guard let self = self, !self.cerrando else { return }
                // Reinicio automático con espera creciente (2, 5, 15, 30, 60 s). Si el motor vivió más de 2 minutos, el
                // contador vuelve a cero. Tras 5 caídas seguidas se muestra el error: algo no se arregla solo.
                if Date().timeIntervalSince(arranque) > 120 { self.caidasSeguidas = 0 }
                self.caidasSeguidas += 1
                Registro.escribir("el motor se detuvo (código \(pr.terminationStatus)); caída \(self.caidasSeguidas)")
                let esperas: [Double] = [2, 5, 15, 30, 60]
                if self.caidasSeguidas <= esperas.count {
                    let espera = esperas[self.caidasSeguidas - 1]
                    DispatchQueue.main.asyncAfter(deadline: .now() + espera) { [weak self] in
                        guard let self = self, !self.cerrando else { return }
                        Registro.escribir("reiniciando el motor")
                        self.iniciarServidor()
                    }
                } else {
                    self.mostrar(titulo: "El servidor se detuvo", detalle: "Código \(pr.terminationStatus). Se intentó reiniciar \(esperas.count) veces sin éxito. \(String(self.salidaError.suffix(600)))")
                }
            }
        }
        do { try p.run(); servidor = p }
        catch { mostrar(titulo: "No se pudo iniciar", detalle: "\(error.localizedDescription)") }
    }

    func mostrar(titulo: String, detalle: String) {
        func esc(_ s: String) -> String { s.replacingOccurrences(of: "&", with: "&amp;").replacingOccurrences(of: "<", with: "&lt;") }
        let html = """
        <html><meta charset="utf-8"><body style="font:15px -apple-system;display:flex;align-items:center;justify-content:center;height:100vh;margin:0;color:#8E939C;background:#000">
        <div style="text-align:center;max-width:520px"><h2 style="color:#F5F6F8;margin:0 0 8px">\(esc(titulo))</h2><p style="white-space:pre-wrap">\(esc(detalle))</p></div></body></html>
        """
        web.loadHTMLString(html, baseURL: nil)
    }

    // MARK: icono de la barra de menús
    func crearItemBarra() {
        itemBarra = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
        if let b = itemBarra.button {
            let img = NSImage(systemSymbolName: "tray.and.arrow.down.fill", accessibilityDescription: "Ranvi_Asistente_IA")
            img?.isTemplate = true
            b.image = img
            b.imagePosition = .imageLeading
        }
        let menu = NSMenu()
        menu.delegate = self
        itemBarra.menu = menu
    }

    func actualizarBarra(_ r: ResumenVigilancia) {
        itemBarra.button?.title = (r.total > 0 && r.nivel != "desactivada") ? " \(r.total)" : ""
    }

    func menuNeedsUpdate(_ menu: NSMenu) {
        menu.removeAllItems()
        let r = vigilante.ultimo
        let estado = r.nivel == "desactivada" ? "vigilancia en pausa" : (r.total == 0 ? "todo en orden" : "\(r.total) archivo\(r.total == 1 ? "" : "s") esperando")
        let cab = NSMenuItem(title: "\(r.personaje): \(estado)", action: nil, keyEquivalent: "")
        cab.isEnabled = false
        menu.addItem(cab)
        menu.addItem(.separator())
        menu.addItem(elemento("Abrir Ranvi_Asistente_IA", #selector(abrirVentana)))
        menu.addItem(elemento("Revisar ahora", #selector(revisarAhora)))
        menu.addItem(elemento(atajoNota == nil ? "Nota rápida" : "Nota rápida (⌃⌥N)", #selector(notaRapida)))
        menu.addItem(elemento("Personalizar a Ranvi…", #selector(personalizarRanvi)))
        menu.addItem(.separator())
        if AjustesApp.enSilencio, let h = AjustesApp.silencioHasta {
            let hora = DateFormatter(); hora.dateFormat = "HH:mm"
            menu.addItem(elemento("No molestar hasta las \(hora.string(from: h)): volver a recibir avisos", #selector(quitarNoMolestar)))
        } else {
            menu.addItem(elemento("No molestar 2 horas (sin avisos en el notch)", #selector(noMolestar)))
        }
        menu.addItem(elemento(vigilante.activa ? "Pausar la vigilancia" : "Reanudar la vigilancia", #selector(alternarVigilancia)))
        let inicio = elemento("Abrir al iniciar sesión", #selector(alternarInicio))
        inicio.state = SMAppService.mainApp.status == .enabled ? .on : .off
        menu.addItem(inicio)
        menu.addItem(.separator())
        menu.addItem(elemento("Salir de Ranvi_Asistente_IA", #selector(salir), "q"))
    }

    func elemento(_ titulo: String, _ accion: Selector, _ tecla: String = "") -> NSMenuItem {
        let i = NSMenuItem(title: titulo, action: accion, keyEquivalent: tecla)
        i.target = self
        return i
    }

    @objc func abrirVentana() { mostrarVentana(revisar: false) }
    @objc func revisarAhora() { mostrarVentana(revisar: true) }
    @objc func notaRapida() { vigilante.manejar(.notaNueva) }
    @objc func personalizarRanvi() { mostrarFuncion("personalizar") }
    @objc func noMolestar() { AjustesApp.silencioHasta = Date().addingTimeInterval(2 * 3600); Registro.escribir("no molestar 2 h") }
    @objc func quitarNoMolestar() { AjustesApp.silencioHasta = nil; Registro.escribir("no molestar: terminado") }
    @objc func alternarVigilancia() { vigilante.fijarActiva(!vigilante.activa) }
    @objc func salir() { NSApp.terminate(nil) }

    /// Si «Abrir al iniciar sesión» estaba activo y la app cambió de sitio o de nombre (p. ej. al pasar de
    /// «Ranvi Asistente» a «Ranvi_Asistente_IA»), se vuelve a registrar para que arranque esta copia y no la anterior.
    func reubicarInicioDeSesion() {
        let s = SMAppService.mainApp, clave = "inicioRegistradoEn", aqui = Bundle.main.bundlePath
        guard s.status == .enabled, UserDefaults.standard.string(forKey: clave) != aqui else { return }
        try? s.unregister()
        do { try s.register(); UserDefaults.standard.set(aqui, forKey: clave) }
        catch { Registro.escribir("inicio de sesion: no se pudo volver a registrar: \(error.localizedDescription)") }
    }

    /// El interruptor lo activa el usuario; macOS puede mostrar un aviso de «elemento de inicio de sesión añadido».
    @objc func alternarInicio() {
        let s = SMAppService.mainApp
        do {
            if s.status == .enabled { try s.unregister() } else { try s.register() }
        } catch {
            let a = NSAlert()
            a.messageText = "No se pudo cambiar el inicio automático"
            a.informativeText = "\(error.localizedDescription)\nPuedes hacerlo en Ajustes del Sistema → General → Elementos de inicio de sesión."
            a.runModal()
        }
        if s.status == .requiresApproval {
            let a = NSAlert()
            a.messageText = "Falta un último paso"
            a.informativeText = "Activa «Ranvi_Asistente_IA» en Ajustes del Sistema → General → Elementos de inicio de sesión."
            a.runModal()
        }
    }

    // MARK: enlaces externos y diálogos de JavaScript
    func webView(_ webView: WKWebView, decidePolicyFor navigationAction: WKNavigationAction,
                 decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        if let u = navigationAction.request.url, let host = u.host, host != "127.0.0.1", u.scheme == "http" || u.scheme == "https" {
            NSWorkspace.shared.open(u)
            decisionHandler(.cancel)
        } else { decisionHandler(.allow) }
    }
    func webView(_ webView: WKWebView, runJavaScriptAlertPanelWithMessage message: String, initiatedByFrame frame: WKFrameInfo,
                 completionHandler: @escaping () -> Void) {
        let a = NSAlert(); a.messageText = message; a.runModal(); completionHandler()
    }
    func webView(_ webView: WKWebView, runJavaScriptConfirmPanelWithMessage message: String, initiatedByFrame frame: WKFrameInfo,
                 completionHandler: @escaping (Bool) -> Void) {
        let a = NSAlert(); a.messageText = message; a.addButton(withTitle: "Aceptar"); a.addButton(withTitle: "Cancelar")
        completionHandler(a.runModal() == .alertFirstButtonReturn)
    }

    // «Elegir archivo» de la ventana (archivo de apoyo al asignar en Agentica). Sin este método el WebView no abre el
    // selector. Solo se lee lo que el usuario elige aquí: la página recibe ese archivo y nada más del disco.
    func webView(_ webView: WKWebView, runOpenPanelWith parameters: WKOpenPanelParameters, initiatedByFrame frame: WKFrameInfo,
                 completionHandler: @escaping ([URL]?) -> Void) {
        let p = NSOpenPanel()
        p.canChooseFiles = true
        p.canChooseDirectories = false
        p.allowsMultipleSelection = parameters.allowsMultipleSelection
        p.message = "Elige el archivo de apoyo para la tarea (hasta 4 MB)."
        p.prompt = "Elegir"
        if let w = webView.window {
            p.beginSheetModal(for: w) { r in completionHandler(r == .OK ? p.urls : nil) }
        } else {
            completionHandler(p.runModal() == .OK ? p.urls : nil)
        }
    }

    // MARK: menú de la app (necesario para copiar/pegar con ⌘C/⌘V en los campos)
    func construirMenu() {
        let barra = NSMenu()
        let itemApp = NSMenuItem(); barra.addItem(itemApp)
        let app = NSMenu(); itemApp.submenu = app
        app.addItem(withTitle: "Acerca de Ranvi_Asistente_IA", action: #selector(NSApplication.orderFrontStandardAboutPanel(_:)), keyEquivalent: "")
        app.addItem(.separator())
        app.addItem(withTitle: "Ocultar Ranvi_Asistente_IA", action: #selector(NSApplication.hide(_:)), keyEquivalent: "h")
        app.addItem(.separator())
        app.addItem(withTitle: "Salir de Ranvi_Asistente_IA", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        let itemEd = NSMenuItem(); barra.addItem(itemEd)
        let ed = NSMenu(title: "Edición"); itemEd.submenu = ed
        ed.addItem(withTitle: "Deshacer", action: Selector(("undo:")), keyEquivalent: "z")
        ed.addItem(withTitle: "Rehacer", action: Selector(("redo:")), keyEquivalent: "Z")
        ed.addItem(.separator())
        ed.addItem(withTitle: "Cortar", action: #selector(NSText.cut(_:)), keyEquivalent: "x")
        ed.addItem(withTitle: "Copiar", action: #selector(NSText.copy(_:)), keyEquivalent: "c")
        ed.addItem(withTitle: "Pegar", action: #selector(NSText.paste(_:)), keyEquivalent: "v")
        ed.addItem(withTitle: "Seleccionar todo", action: #selector(NSText.selectAll(_:)), keyEquivalent: "a")
        let itemVen = NSMenuItem(); barra.addItem(itemVen)
        let ven = NSMenu(title: "Ventana"); itemVen.submenu = ven
        ven.addItem(withTitle: "Minimizar", action: #selector(NSWindow.performMiniaturize(_:)), keyEquivalent: "m")
        ven.addItem(elemento("Recargar la ventana", #selector(recargarVentana), "r"))
        ven.addItem(withTitle: "Cerrar (sigue vigilando)", action: #selector(NSWindow.performClose(_:)), keyEquivalent: "w")
        NSApp.mainMenu = barra
        NSApp.windowsMenu = ven
    }
}

let aplicacion = NSApplication.shared
let delegado = AppDelegate()
aplicacion.delegate = delegado
aplicacion.setActivationPolicy(.regular)
aplicacion.appearance = NSAppearance(named: .darkAqua)
aplicacion.run()
