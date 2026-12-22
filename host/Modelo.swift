// Estados de la isla del notch y lo que sabe del trabajo pendiente. Sin dependencias de la interfaz: se prueba aparte.
import Foundation
import SwiftUI

/// La nota rápida que se escribe desde el notch (⌃⌥N o el botón «Nota» de la tarjeta).
enum EstadoNota: Equatable {
    case escribiendo
    case guardando
    case guardada(id: String, sugerencia: String)     // sugerencia: «Recordatorio para el jueves 3 de diciembre» o ""
    case aceptada(String)
    case error(String)
}

enum FaseIsla: Equatable {
    case oculta                                       // solo si el usuario desactiva «mostrar siempre»
    case reposo                                       // todo en orden: Ranvi vigila en silencio, siempre visible
    case pausa                                        // vigilancia en pausa
    case saluda                                       // saludo al abrir la app
    case asoma                                        // varios archivos: el personaje asoma discretamente
    case pregunta                                     // pasaron las horas sin decidir: pide permiso
    case trabajando                                   // organizando tras la aprobación
    case listo(movidos: Int, revisar: Int, lote: String?)
    case sinPermiso(String)                           // macOS no deja leer una carpeta
    case error(String)
    case soltando                                     // arrastran un archivo sobre Ranvi
    case soltado([Propuesta])                         // archivos soltados: a qué carpeta irían (se guardan con un clic)
    case aviso(titulo: String, detalle: String, funcion: String)   // plazo que vence, reunión que empieza, inicio de semana,
                                                                   // saludo de «Mi día» (funcion "inicio" o "inicio|semana"),
                                                                   // entrega del equipo (funcion "aprobar|<id>", y
                                                                   // "aprobarSi|<id>" al confirmar; "plazo|<id>" y "correo|<id>"
                                                                   // traen botones para resolverlos desde el aviso)
    case nota(EstadoNota)                             // nota rápida escrita desde el notch

    var esTransitoria: Bool {
        switch self {
        case .trabajando, .listo, .error, .saluda, .soltando, .soltado, .aviso, .nota: return true
        default: return false
        }
    }
}

enum Disposicion { case oculta, minima, compacta, tarjeta }

enum AccionIsla {
    case organizar          // el usuario aprueba: organizar lo seguro
    case revisar            // abrir la ventana con la vista previa
    case masTarde
    case dejarAqui
    case deshacer(String)
    case abrirAjustes
    case abrir              // abrir la ventana (sin vista previa)
    case pausar
    case reanudar
    case cerrar
    case funcion(String)    // abrir una función del panel en la ventana (buscar, plazos, soltar)
    case guardarSoltados    // guardar lo soltado en su carpeta (la aprobación del usuario)
    case miDiaLuego         // «Más tarde» en el saludo de «Mi día»: vuelve a saludar en una hora
    case notaNueva          // abrir la nota rápida en el notch
    case notaGuardar        // guardar lo escrito (Intro)
    case notaAceptar(String)   // convertirla en lo que Ranvi sugiere
    case notaVer            // abrir Notas en la ventana
    case notaCancelar       // Esc: descartar lo escrito
    case agenticaAprobar(String)     // «Aprobar» en el aviso del notch: primero pide confirmación
    case agenticaAprobarSi(String)   // confirmado: Ranvi aprueba en Agentica
    case agenticaDevolver(String)    // «Devolver…»: abre Equipo en la ventana para escribir el motivo
    case abrirEnlace(String)         // «Ver entregable»: se abre en el navegador (solo http/https)
    case cierrePosponer                 // cierre del día: pasar a mañana los recordatorios que quedaron para hoy
    case plazoMarcar(String, String)    // aviso de plazo: «Hecho» o «Posponer» (id del plazo, acción) sin abrir la ventana
    case correoMarcar(String, String)   // aviso de correo atrasado: «Atendida» o «No requiere respuesta» (id, acción)
    case rapida(ruta: String, cuerpo: [String: Any], ok: String, funcion: String)   // acción rápida de una función: el motor la
                                                                                  // valida y se avisa sin abrir la ventana
    case abrirUltimoDocumento           // acción rápida de Buscar: abre el último documento que cambió
}

/// A qué carpeta de Documentos iría un archivo (lo calcula el motor con las mismas reglas que la ventana).
struct Propuesta: Equatable {
    var nombre: String
    var destino: String
    var seguro: Bool
    var ruta: String = ""
    var nombreFinal: String = ""
    /// Solo las dos últimas partes de la ruta: «Comunicaciones/Oficios».
    var destinoCorto: String {
        let p = destino.split(separator: "/")
        return p.suffix(2).joined(separator: "/")
    }
}

struct ResumenVigilancia {
    var nivel = "tranquilo"
    var total = 0
    var descargas = 0
    var escritorio = 0
    var masAntiguoHoras = 0.0
    var horasAviso = 4.0
    var minArchivos = 3
    var recordarMinutos = 60
    var revisarCadaSegundos = 60.0
    var personaje = "Ranvi"
    var mostrarSiempre = true
    var sinPermiso: [String] = []
    var propuestas: [Propuesta] = []

    init() {}
    init(_ d: [String: Any]) {
        nivel = d["nivel"] as? String ?? "tranquilo"
        total = d["total"] as? Int ?? 0
        let por = d["por_origen"] as? [String: Any] ?? [:]
        descargas = por["descargas"] as? Int ?? 0
        escritorio = por["escritorio"] as? Int ?? 0
        masAntiguoHoras = (d["mas_antiguo_h"] as? NSNumber)?.doubleValue ?? 0
        horasAviso = (d["horas_aviso"] as? NSNumber)?.doubleValue ?? 4
        minArchivos = d["min_archivos"] as? Int ?? 3
        recordarMinutos = d["recordar_minutos"] as? Int ?? 60
        revisarCadaSegundos = max(10, (d["revisar_cada_segundos"] as? NSNumber)?.doubleValue ?? 60)
        personaje = d["personaje"] as? String ?? "Ranvi"
        mostrarSiempre = d["mostrar_siempre"] as? Bool ?? true
        sinPermiso = d["sin_permiso"] as? [String] ?? []
        propuestas = (d["propuestas"] as? [[String: Any]] ?? []).compactMap { p in
            guard let n = p["nombre"] as? String, let dst = p["destino"] as? String else { return nil }
            return Propuesta(nombre: n, destino: dst, seguro: p["seguro"] as? Bool ?? false)
        }
    }
}

/// Lo que muestran los recuadros del panel (plazos). Lo calcula el motor con documentos, correo y calendario.
struct ResumenFunciones: Equatable {
    var pendientes = 0
    var vencidos = 0
    var hoy = 0
    var semana = 0
    var proximoTitulo = ""
    var proximoHabiles = 0
    var hayProximo = false
    var revisando = false
    var urgentes: [(id: String, titulo: String, habiles: Int)] = []
    // agenda de hoy (fase 2)
    var agendaPendientes = 0
    var agendaTotal = 0
    var proximaReunion = ""
    var agendaProximoId = ""        // para «Atendida» desde el notch (id + inicio identifican la reunión)
    var agendaProximoInicio = ""
    // correos por responder (fase 3)
    var correosPendientes = 0
    var correosAtrasados = 0
    var correoMasAntiguo = ""
    var correoMasAntiguoId = ""
    var correoMasAntiguoAsunto = ""
    // esperando respuesta de otros (fase 4)
    var esperandoPendientes = 0
    var esperandoLargos = 0
    var esperandoDiasLargo = 5
    var esperandoMasAntiguoId = ""
    var esperandoMasAntiguoAsunto = ""

    static func == (a: ResumenFunciones, b: ResumenFunciones) -> Bool {
        a.pendientes == b.pendientes && a.vencidos == b.vencidos && a.semana == b.semana && a.proximoTitulo == b.proximoTitulo
            && a.proximoHabiles == b.proximoHabiles && a.revisando == b.revisando
            && a.agendaPendientes == b.agendaPendientes && a.agendaTotal == b.agendaTotal && a.proximaReunion == b.proximaReunion
            && a.correosPendientes == b.correosPendientes && a.correosAtrasados == b.correosAtrasados
            && a.correoMasAntiguo == b.correoMasAntiguo && a.correoMasAntiguoId == b.correoMasAntiguoId
            && a.agendaProximoId == b.agendaProximoId && a.esperandoMasAntiguoId == b.esperandoMasAntiguoId
            && a.urgentes.map { $0.id } == b.urgentes.map { $0.id }
            && a.esperandoPendientes == b.esperandoPendientes && a.esperandoLargos == b.esperandoLargos
    }

    init() {}
    init(_ d: [String: Any]) {
        pendientes = d["pendientes"] as? Int ?? 0
        vencidos = d["vencidos"] as? Int ?? 0
        hoy = d["hoy"] as? Int ?? 0
        semana = d["semana"] as? Int ?? 0
        revisando = d["revisando"] as? Bool ?? false
        if let p = d["proximo"] as? [String: Any] {
            hayProximo = true
            proximoTitulo = p["titulo"] as? String ?? ""
            proximoHabiles = p["habiles"] as? Int ?? 0
        }
        urgentes = (d["urgentes"] as? [[String: Any]] ?? []).compactMap { u in
            guard let id = u["id"] as? String else { return nil }
            return (id, u["titulo"] as? String ?? "", u["habiles"] as? Int ?? 0)
        }
    }

    mutating func agenda(_ d: [String: Any]) {
        agendaPendientes = d["pendientes"] as? Int ?? 0
        agendaTotal = d["total"] as? Int ?? 0
        if let p = d["proximo"] as? [String: Any] {
            let hora = (p["estado"] as? String) == "ahora" ? "ahora" : (p["hora"] as? String ?? "")
            proximaReunion = "\(hora) \(p["titulo"] as? String ?? "")"
            agendaProximoId = p["id"] as? String ?? ""
            agendaProximoInicio = p["inicio"] as? String ?? ""
        } else { proximaReunion = ""; agendaProximoId = ""; agendaProximoInicio = "" }
    }

    mutating func correos(_ d: [String: Any]) {
        correosPendientes = d["pendientes"] as? Int ?? 0
        correosAtrasados = d["atrasados"] as? Int ?? 0
        if let p = d["mas_antiguo"] as? [String: Any] {
            let dias = p["dias"] as? Int ?? 0
            correoMasAntiguo = "\(p["remitente"] as? String ?? ""), \(dias == 0 ? "hoy" : "\(dias) d")"
            correoMasAntiguoId = p["id"] as? String ?? ""
            correoMasAntiguoAsunto = p["asunto"] as? String ?? ""
        } else { correoMasAntiguo = ""; correoMasAntiguoId = ""; correoMasAntiguoAsunto = "" }
    }

    mutating func esperando(_ d: [String: Any]) {
        esperandoPendientes = d["pendientes"] as? Int ?? 0
        esperandoLargos = d["largos"] as? Int ?? 0
        esperandoDiasLargo = d["dias_largo"] as? Int ?? 5
        let p = d["mas_antiguo"] as? [String: Any]
        esperandoMasAntiguoId = p?["id"] as? String ?? ""
        esperandoMasAntiguoAsunto = p?["asunto"] as? String ?? ""
    }

    /// Copia lo que no viene en el resumen de plazos (agenda, correos y esperando) desde el estado anterior.
    mutating func conservar(_ o: ResumenFunciones) {
        agendaPendientes = o.agendaPendientes; agendaTotal = o.agendaTotal; proximaReunion = o.proximaReunion
        agendaProximoId = o.agendaProximoId; agendaProximoInicio = o.agendaProximoInicio
        correoMasAntiguoId = o.correoMasAntiguoId; correoMasAntiguoAsunto = o.correoMasAntiguoAsunto
        esperandoMasAntiguoId = o.esperandoMasAntiguoId; esperandoMasAntiguoAsunto = o.esperandoMasAntiguoAsunto
        correosPendientes = o.correosPendientes; correosAtrasados = o.correosAtrasados; correoMasAntiguo = o.correoMasAntiguo
        esperandoPendientes = o.esperandoPendientes; esperandoLargos = o.esperandoLargos; esperandoDiasLargo = o.esperandoDiasLargo
    }

    /// «hoy», «mañana», «en 3 días hábiles», «vencido».
    static func cuando(_ habiles: Int) -> String {
        switch habiles {
        case ..<0: return "vencido"
        case 0: return "hoy"
        case 1: return "mañana"
        default: return "en \(habiles) días hábiles"
        }
    }
}

final class ModeloIsla: ObservableObject {
    @Published var funciones = ResumenFunciones()
    @Published var fase: FaseIsla = .oculta
    @Published var resumen = ResumenVigilancia()
    @Published var expandida = false { didSet { if !expandida { funcionElegida = nil } } }
    /// Recuadro elegido en el panel del notch: la tarjeta muestra solo su resumen y «Ver detalle» abre la ventana en esa
    /// función. Al plegarse la tarjeta vuelve a los recuadros.
    @Published var funcionElegida: String?
    /// Lo que se está escribiendo en la nota rápida del notch.
    @Published var textoNota = ""
    /// La entrega del aviso «Lista para aprobar» (fase 6.3): su título y el enlace del entregable, si lo hay.
    @Published var tareaAviso = ""
    @Published var entregableAviso = ""
    /// La tarjeta se abrió sola por un aviso (archivo nuevo): muestra las propuestas en lugar de los recuadros.
    @Published var vistaAviso = false
    /// El ratón está sobre la isla (lo decide el controlador consultando la posición del ratón, como Coucou).
    private(set) var ratonDentro = false
    var alAccion: (AccionIsla) -> Void = { _ in }
    private var tareaColapso: DispatchWorkItem?

    /// Retardo de cierre al salir el ratón (el mismo de Coucou: 0,6 s).
    static let retardoCierre: TimeInterval = 0.6

    private var plegable: Bool {
        switch fase { case .asoma, .reposo, .pausa: return true; default: return false }
    }

    /// El ratón entra/sale de la isla: se abre al instante y se pliega con un pequeño retardo (evita parpadeos).
    func hover(_ dentro: Bool) {
        ratonDentro = dentro
        guard plegable else { return }
        tareaColapso?.cancel()
        if dentro { if !expandida { vistaAviso = false; expandida = true }; return }
        programarCierre(en: ModeloIsla.retardoCierre)
    }

    /// Clic sobre la isla plegada: la abre (por si el ratón ya estaba encima cuando apareció).
    func clic() {
        guard plegable, !expandida else { return }
        tareaColapso?.cancel()
        vistaAviso = false
        expandida = true
    }

    /// Llegó algo nuevo: la tarjeta se abre sola unos segundos y se pliega si el usuario no la está mirando.
    func mostrarBreve(_ segundos: TimeInterval) {
        guard plegable else { return }
        vistaAviso = true
        expandida = true
        reaccionar(.sorpresa, 1.6)
        programarCierre(en: segundos)
    }

    private func programarCierre(en s: TimeInterval) {
        tareaColapso?.cancel()
        let t = DispatchWorkItem { [weak self] in
            guard let self = self, !self.ratonDentro else { return }
            self.expandida = false
        }
        tareaColapso = t
        DispatchQueue.main.asyncAfter(deadline: .now() + s, execute: t)
    }

    // MARK: Ranvi: reacciones (como el personaje de Coucou)
    /// Gesto pasajero que se superpone al de la fase (feliz, sorpresa, amor…).
    @Published var reaccion: GestoRanvi?
    /// Qué cara usa Ranvi (Ajustes → Personalizar a Ranvi). El motor es la fuente; aquí se recuerda para el arranque.
    @Published var visual: PersonajeVisual = PersonajeVisual(rawValue: UserDefaults.standard.string(forKey: "personajeVisual") ?? "") ?? .clasico {
        didSet { UserDefaults.standard.set(visual.rawValue, forKey: "personajeVisual") }
    }
    /// Hacia dónde mira Ranvi (-1…1). La calcula el controlador con la posición del ratón.
    @Published var mirada: CGPoint = .zero
    /// Cambia en cada reacción: Ranvi da un saltito.
    @Published var bote = 0
    private var tareaReaccion: DispatchWorkItem?
    private var toques: [Date] = []
    private var tareaCarino: DispatchWorkItem?
    private var mareadoHasta = Date.distantPast

    /// Muestra un gesto durante unos segundos y vuelve al de la fase.
    func reaccionar(_ g: GestoRanvi, _ segundos: TimeInterval = 1.6, despues: GestoRanvi? = nil) {
        if Date() < mareadoHasta && g != .mareado { return }     // mareado no se interrumpe
        tareaReaccion?.cancel()
        reaccion = g
        bote &+= 1
        let t = DispatchWorkItem { [weak self] in
            guard let self = self else { return }
            if let d = despues { self.reaccion = nil; self.reaccionar(d, 1.6) } else { self.reaccion = nil }
        }
        tareaReaccion = t
        DispatchQueue.main.asyncAfter(deadline: .now() + segundos, execute: t)
    }

    /// Clic sobre Ranvi. Plegada: abre la tarjeta y guiña. Abierta: 1.º feliz, 2.º sorpresa, 3.º seguido se marea.
    func tocarPersonaje() {
        if plegable && !expandida {
            clic()
            reaccionar(.guino, 1.1)
            return
        }
        let ahora = Date()
        toques = toques.filter { ahora.timeIntervalSince($0) < 1.6 } + [ahora]
        switch toques.count {
        case 1: reaccionar(.feliz, 1.4)
        case 2: reaccionar(.sorpresa, 1.2)
        default:
            toques = []
            mareadoHasta = Date().addingTimeInterval(3.3)
            reaccionar(.mareado, 3.3, despues: .feliz)
        }
    }

    /// El ratón se queda sobre Ranvi: a los 1,6 s se pone cariñoso (una vez cada tanto, como en Coucou).
    private var ultimoCarino = Date.distantPast
    func ratonSobrePersonaje(_ dentro: Bool) {
        tareaCarino?.cancel()
        guard dentro, Date().timeIntervalSince(ultimoCarino) > 6 else { return }
        let t = DispatchWorkItem { [weak self] in
            guard let self = self else { return }
            self.ultimoCarino = Date()
            self.reaccionar(.amor, 2.4)
        }
        tareaCarino = t
        DispatchQueue.main.asyncAfter(deadline: .now() + 1.6, execute: t)
    }

    /// Gesto que se dibuja: la reacción pasajera o, si no hay, el de la fase.
    var gesto: GestoRanvi {
        if let r = reaccion { return r }
        switch fase {
        case .pregunta, .sinPermiso: return .sorpresa
        case .error: return .molesto
        case .trabajando: return .pensando
        case .listo: return .orgulloso
        case .saluda: return .feliz
        case .asoma, .reposo: return .normal
        case .pausa, .oculta: return .durmiendo
        case .soltando: return .feliz
        case .soltado: return .normal
        case .aviso: return .sorpresa
        case .nota(let e):
            switch e {
            case .escribiendo, .guardando: return .pensando
            case .guardada, .aceptada: return .feliz
            case .error: return .molesto
            }
        }
    }

    /// Panel de funciones: los recuadros (en reposo o pausa, con la tarjeta abierta).
    var muestraPanel: Bool {
        switch fase {
        case .reposo, .pausa: return disposicion == .tarjeta
        case .asoma: return disposicion == .tarjeta && !vistaAviso
        default: return false
        }
    }

    /// Cuántas líneas «archivo → carpeta» muestra la tarjeta en esta fase.
    var lineas: Int {
        guard disposicion == .tarjeta else { return 0 }
        switch fase {
        case .asoma where muestraPanel: return funcionElegida == nil ? 4 : 3   // recuadros (3 filas) o el resumen de uno
        case .asoma, .pregunta: return min(GeometriaPantalla.maxLineas, resumen.propuestas.count)
        case .reposo, .pausa: return funcionElegida == nil ? 4 : 3   // panel de funciones (9 recuadros) o el resumen de uno
        case .soltado(let p): return min(GeometriaPantalla.maxLineas, p.count)
        default: return 0
        }
    }

    var disposicion: Disposicion {
        switch fase {
        case .oculta: return .oculta
        case .reposo, .pausa: return expandida ? .tarjeta : .minima
        case .asoma: return expandida ? .tarjeta : .compacta
        default: return .tarjeta
        }
    }
}

/// Texto de horas sin «.0»: 4 → «4», 0.5 → «0,5».
func horasTexto(_ h: Double) -> String {
    if h == h.rounded() { return String(Int(h)) }
    return String(format: "%.1f", h).replacingOccurrences(of: ".", with: ",")
}

func nombreCarpeta(_ clave: String) -> String { clave == "escritorio" ? "el Escritorio" : "Descargas" }
