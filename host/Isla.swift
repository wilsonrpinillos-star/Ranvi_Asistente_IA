// El panel que se pega al notch (o al borde superior de la pantalla). Flota por encima de todo sin quitarle el foco a nadie.
import Cocoa
import SwiftUI
import Combine
import Carbon

/// Registro opcional para pruebas: solo escribe si existe la variable de entorno RANVI_LOG.
/// Carpeta de datos de la persona (la misma que calcula el motor en plataforma.py): la histórica si ya existe, si no la nueva.
enum Datos {
    static var carpeta: URL {
        if let fija = ProcessInfo.processInfo.environment["RANVI_DATOS"], !fija.isEmpty { return URL(fileURLWithPath: fija) }
        let base = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/Application Support")
        let historica = base.appendingPathComponent("OrganizadorDocumentos")
        var esCarpeta: ObjCBool = false
        if FileManager.default.fileExists(atPath: historica.path, isDirectory: &esCarpeta), esCarpeta.boolValue { return historica }
        return base.appendingPathComponent("Ranvi_Asistente_IA")
    }
}

enum Registro {
    static func escribir(_ s: String) {
        guard let ruta = ProcessInfo.processInfo.environment["RANVI_LOG"] else { return }
        let linea = "\(ISO8601DateFormatter().string(from: Date())) \(s)\n"
        if let h = FileHandle(forWritingAtPath: ruta) {
            h.seekToEndOfFile(); h.write(Data(linea.utf8)); h.closeFile()
        } else {
            try? linea.write(toFile: ruta, atomically: true, encoding: .utf8)
        }
    }
}

/// Vista que acepta el primer clic aunque el panel no esté activo (un panel «no activante» no roba el foco)
/// y que recibe los archivos que se sueltan sobre Ranvi.
final class VistaIsla: NSHostingView<IslaVista> {
    var alArrastrar: (Bool) -> Void = { _ in }
    var alSoltar: ([URL]) -> Void = { _ in }

    override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }

    private func archivos(_ s: NSDraggingInfo) -> [URL] {
        (s.draggingPasteboard.readObjects(forClasses: [NSURL.self], options: [.urlReadingFileURLsOnly: true]) as? [URL]) ?? []
    }
    override func draggingEntered(_ sender: NSDraggingInfo) -> NSDragOperation {
        guard !archivos(sender).isEmpty else { return [] }
        alArrastrar(true)
        return .generic
    }
    override func draggingUpdated(_ sender: NSDraggingInfo) -> NSDragOperation { archivos(sender).isEmpty ? [] : .generic }
    override func draggingExited(_ sender: NSDraggingInfo?) { alArrastrar(false) }
    override func prepareForDragOperation(_ sender: NSDraggingInfo) -> Bool { !archivos(sender).isEmpty }
    override func performDragOperation(_ sender: NSDraggingInfo) -> Bool {
        let u = archivos(sender)
        guard !u.isEmpty else { return false }
        alSoltar(u)
        return true
    }
}

/// macOS empuja por defecto cualquier ventana por debajo de la barra de menús; la isla debe quedar pegada al borde superior.
/// Solo recibe el teclado mientras se escribe una nota rápida; sin activar la app (lo de detrás sigue al frente).
final class PanelIsla: NSPanel {
    var permitirTeclado = false
    override func constrainFrameRect(_ frameRect: NSRect, to screen: NSScreen?) -> NSRect { frameRect }
    override var canBecomeKey: Bool { permitirTeclado }
    override var canBecomeMain: Bool { false }
}

/// Nivel de la isla: por encima de la barra de menús (24) y de los iconos de estado (25), por debajo de los menús abiertos.
/// Se fija DESPUÉS de isFloatingPanel, que lo devolvería al nivel «flotante» (3) y dejaría ver la barra de menús encima.
let nivelIsla = NSWindow.Level(rawValue: Int(CGWindowLevelForKey(.statusWindow)) + 2)

/// Atajo de teclado global (⌃⌥N) para la nota rápida. Usa RegisterEventHotKey: no pide permisos de Accesibilidad.
final class AtajoGlobal {
    private var ref: EventHotKeyRef?
    private var manejador: EventHandlerRef?
    private let accion: () -> Void

    init?(tecla: Int = kVK_ANSI_N, modificadores: Int = controlKey | optionKey, accion: @escaping () -> Void) {
        self.accion = accion
        var tipo = EventTypeSpec(eventClass: OSType(kEventClassKeyboard), eventKind: UInt32(kEventHotKeyPressed))
        let yo = Unmanaged.passUnretained(self).toOpaque()
        let st = InstallEventHandler(GetApplicationEventTarget(), { _, _, datos in
            guard let datos = datos else { return noErr }
            let a = Unmanaged<AtajoGlobal>.fromOpaque(datos).takeUnretainedValue()
            DispatchQueue.main.async { a.accion() }
            return noErr
        }, 1, &tipo, yo, &manejador)
        guard st == noErr else { return nil }
        let id = EventHotKeyID(signature: OSType(0x524E5649), id: 1)          // 'RNVI'
        guard RegisterEventHotKey(UInt32(tecla), UInt32(modificadores), id, GetApplicationEventTarget(), 0, &ref) == noErr else {
            RemoveEventHandler(manejador); manejador = nil
            Registro.escribir("atajo ⌃⌥N ocupado por otra app")
            return nil
        }
    }
    deinit {
        if let r = ref { UnregisterEventHotKey(r) }
        if let h = manejador { RemoveEventHandler(h) }
    }
}

/// Como en Coucou: un panel FIJO (no cambia de tamaño al abrirse) que deja pasar los clics fuera de la isla.
/// La posición del ratón se consulta continuamente (8 Hz lejos, 30 Hz cerca, 60 Hz encima) en lugar de depender de onHover,
/// que en un panel «no activante» llega tarde o no llega. Así la isla responde al instante.
final class IslaController {
    let modelo = ModeloIsla()
    private(set) var geo: GeometriaPantalla
    private var panel: PanelIsla!
    private(set) var vista: VistaIsla!
    private var suscripciones = Set<AnyCancellable>()
    private var reloj: Timer?
    private var ritmo: TimeInterval = 0
    private var dentroAntes = false
    private var sobrePersonajeAntes = false
    private var pantallaApagada = false

    private static let ritmoEncima: TimeInterval = 1.0 / 60.0
    private static let ritmoCerca: TimeInterval = 1.0 / 30.0
    private static let ritmoLejos: TimeInterval = 1.0 / 8.0

    init() {
        geo = IslaController.leerGeometria()
        vista = VistaIsla(rootView: IslaVista(m: modelo, geo: geo))
        let p = PanelIsla(contentRect: NSRect(x: 0, y: 0, width: 10, height: 10),
                          styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: false)
        p.isFloatingPanel = true
        p.level = nivelIsla                        // después de isFloatingPanel: por encima de la barra de menús
        p.backgroundColor = .clear
        p.isOpaque = false
        p.hasShadow = false
        p.hidesOnDeactivate = false
        p.isMovable = false
        p.ignoresMouseEvents = true                // fuera de la isla los clics pasan a lo que haya debajo
        p.animationBehavior = .none
        p.appearance = NSAppearance(named: .darkAqua)
        p.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .stationary, .ignoresCycle]
        p.contentView = vista
        vista.registerForDraggedTypes([.fileURL])
        panel = p
        colocarPanel()

        modelo.$fase.combineLatest(modelo.$expandida)
            .receive(on: DispatchQueue.main)
            .sink { [weak self] _, _ in self?.actualizar() }
            .store(in: &suscripciones)
        NotificationCenter.default.addObserver(forName: NSApplication.didChangeScreenParametersNotification, object: nil,
                                               queue: .main) { [weak self] _ in self?.pantallaCambio() }
        let ws = NSWorkspace.shared.notificationCenter
        ws.addObserver(forName: NSWorkspace.screensDidSleepNotification, object: nil, queue: .main) { [weak self] _ in
            self?.pantallaApagada = true; self?.reloj?.invalidate(); self?.reloj = nil; self?.ritmo = 0
        }
        ws.addObserver(forName: NSWorkspace.screensDidWakeNotification, object: nil, queue: .main) { [weak self] _ in
            self?.pantallaApagada = false; self?.programarReloj(IslaController.ritmoLejos)
        }
        programarReloj(IslaController.ritmoLejos)

        // de vez en cuando Ranvi hace algo por su cuenta (guiña, bosteza, piensa), como los gestos espontáneos de Coucou
        let espontaneo = Timer(timeInterval: 47, repeats: true) { [weak self] _ in
            guard let m = self?.modelo, m.reaccion == nil, !m.expandida else { return }
            switch m.fase {
            case .reposo, .asoma:
                let opciones: [(GestoRanvi, TimeInterval)] = [(.guino, 1.0), (.durmiendo, 2.2), (.pensando, 1.8), (.feliz, 1.4)]
                let o = opciones.randomElement()!
                m.reaccionar(o.0, o.1)
            default: break
            }
        }
        RunLoop.main.add(espontaneo, forMode: .common)
    }

    /// Prefiere la pantalla con notch; si no hay, la principal.
    static func leerGeometria() -> GeometriaPantalla {
        let pantallas = NSScreen.screens
        guard let p = pantallas.first(where: { $0.safeAreaInsets.top > 0 }) ?? NSScreen.main ?? pantallas.first else {
            return GeometriaPantalla(marco: CGRect(x: 0, y: 0, width: 1440, height: 900), altoNotch: 0, anchoNotch: 0)
        }
        return GeometriaPantalla.calcular(marco: p.frame, safeTop: p.safeAreaInsets.top,
                                          izq: p.auxiliaryTopLeftArea, der: p.auxiliaryTopRightArea)
    }

    private func colocarPanel() {
        let tam = geo.tamanoPanel
        panel.setFrame(NSRect(origin: geo.origen(para: tam), size: tam), display: true)
    }

    private func pantallaCambio() {
        let nueva = IslaController.leerGeometria()
        guard nueva != geo else { return }
        geo = nueva
        vista.rootView = IslaVista(m: modelo, geo: geo)
        colocarPanel()
        actualizar()
    }

    /// Solo muestra u oculta el panel: el tamaño de la isla lo anima SwiftUI dentro del panel fijo.
    func actualizar() {
        if modelo.disposicion == .oculta {
            if panel.isVisible { panel.orderOut(nil); Registro.escribir("isla oculta fase=\(modelo.fase)") }
            return
        }
        if panel.level != nivelIsla { panel.level = nivelIsla }
        if !panel.isVisible {
            colocarPanel()
            panel.orderFrontRegardless()
            Registro.escribir("isla visible fase=\(modelo.fase) notch=\(geo.tieneNotch) pantalla=\(Int(geo.marco.width))x\(Int(geo.marco.height)) nivel=\(panel.level.rawValue)")
        }
        // nota rápida: el panel recibe el teclado sin activar la app; al terminar, el teclado vuelve a donde estaba
        let escribiendo: Bool = { if case .nota(.escribiendo) = modelo.fase { return true }; return false }()
        if escribiendo { enfocarNota() }
        else if panel.permitirTeclado {
            panel.permitirTeclado = false
            if panel.isKeyWindow { panel.orderOut(nil); panel.orderFrontRegardless() }
        }
    }

    /// Solo para pruebas: ¿quién tiene el teclado?
    func estadoTeclado() -> String {
        let fr = panel.firstResponder.map { String(describing: type(of: $0)) } ?? "-"
        return "key=\(panel.isKeyWindow) appActiva=\(NSApp.isActive) primerResponder=\(fr) nivel=\(panel.level.rawValue)"
    }

    /// Da el teclado al panel para escribir la nota (también si se vuelve a pulsar ⌃⌥N).
    func enfocarNota() {
        panel.permitirTeclado = true
        panel.ignoresMouseEvents = false
        if !panel.isKeyWindow { panel.makeKeyAndOrderFront(nil) }
    }

    // MARK: seguimiento del ratón (al estilo de Coucou)
    private func programarReloj(_ s: TimeInterval) {
        guard !pantallaApagada, s != ritmo else { return }
        ritmo = s
        reloj?.invalidate()
        let t = Timer(timeInterval: s, repeats: true) { [weak self] _ in self?.mirarRaton() }
        RunLoop.main.add(t, forMode: .common)
        reloj = t
    }

    private func mirarRaton() {
        let disp = modelo.disposicion
        guard disp != .oculta, panel.isVisible else {
            if dentroAntes { dentroAntes = false; modelo.hover(false) }
            programarReloj(IslaController.ritmoLejos)
            return
        }
        let raton = NSEvent.mouseLocation
        let isla = geo.rectIsla(disp, lineas: modelo.lineas)
        // con notch se da un margen de 6 pt; sin notch la pastilla no debe robar clics a la ventana de debajo
        var zona = geo.tieneNotch || disp == .tarjeta ? isla.insetBy(dx: -6, dy: -6) : isla
        if NSEvent.pressedMouseButtons & 1 != 0 { zona = isla.insetBy(dx: -40, dy: -30) }     // arrastrando: más fácil acertar
        let dentro = zona.contains(raton)
        if panel.ignoresMouseEvents == dentro {
            panel.ignoresMouseEvents = !dentro
            if dentro, let cv = panel.contentView { panel.invalidateCursorRects(for: cv) }
        }
        if dentro != dentroAntes {
            dentroAntes = dentro
            modelo.hover(dentro)
        }
        // Ranvi sigue el ratón con la mirada y se pone cariñoso si lo dejas encima de él
        let cp = geo.centroPersonaje(disp, isla: isla)
        let tp = GeometriaPantalla.tamPersonaje(disp)
        let sobre = dentro && hypot(raton.x - cp.x, raton.y - cp.y) < tp * 0.6
        if sobre != sobrePersonajeAntes { sobrePersonajeAntes = sobre; modelo.ratonSobrePersonaje(sobre) }
        func limitar(_ v: CGFloat) -> CGFloat { max(-1, min(1, v)) }
        let objetivo = CGPoint(x: limitar((raton.x - cp.x) / 260), y: limitar(-(raton.y - cp.y) / 160))
        if abs(objetivo.x - modelo.mirada.x) > 0.08 || abs(objetivo.y - modelo.mirada.y) > 0.08 { modelo.mirada = objetivo }

        let cerca = isla.insetBy(dx: -120, dy: -90).contains(raton)
        programarReloj(dentro ? IslaController.ritmoEncima : cerca ? IslaController.ritmoCerca : IslaController.ritmoLejos)
    }
}
