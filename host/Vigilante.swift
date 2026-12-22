// Habla con el motor (servidor local) en cuanto cambia Descargas o el Escritorio (y cada 30 s por si acaso):
// ¿hay archivos esperando? ¿a qué carpeta de Documentos irían? ¿pasaron las horas sin decidir?
// Nada se mueve sin que el usuario pulse «Sí, organizar»: esa pulsación es la aprobación.
import Foundation
import AppKit


/// Ajustes que vienen del motor (Ajustes y reglas, fase 1): la app no repite reglas. Los valores por defecto son los
/// recomendados, por si el motor aún no ha respondido.
enum AjustesApp {
    static var jornadaInicioMin = 7 * 60 + 30, jornadaFinMin = 18 * 60
    static var hoyLaborable = true
    static var correoVentanaDias: Int? = nil          // nil = aún sin datos: se usa la regla por defecto
    static var correoDiaPlazos = 2                     // Calendar.weekday (lunes = 2)
    static var correoRecordarDias = 21
    static var avisoReunionMin = 10
    static var resumenLunes = true

    static func actualizar(_ d: [String: Any]) {
        if let v = d["jornada_inicio_min"] as? Int { jornadaInicioMin = v }
        if let v = d["jornada_fin_min"] as? Int { jornadaFinMin = v }
        if let v = d["hoy_laborable"] as? Bool { hoyLaborable = v }
        if let v = d["correo_ventana_dias"] as? Int { correoVentanaDias = v }
        if let v = d["correo_dia_plazos"] as? Int { correoDiaPlazos = v }
        if let v = d["correo_recordar_dias"] as? Int { correoRecordarDias = v }
        if let v = d["aviso_reunion_min"] as? Int { avisoReunionMin = v }
        if let v = d["resumen_lunes"] as? Bool { resumenLunes = v }
    }

    // «No molestar»: el usuario lo pide desde el menú del icono; se recuerda aunque se cierre la app.
    static var silencioHasta: Date? {
        get { UserDefaults.standard.object(forKey: "silencioHasta") as? Date }
        set { if let v = newValue { UserDefaults.standard.set(v, forKey: "silencioHasta") } else { UserDefaults.standard.removeObject(forKey: "silencioHasta") } }
    }
    static var enSilencio: Bool { if let h = silencioHasta { return Date() < h }; return false }

    /// ¿Ahora es hora de avisar? Día de la jornada (sin festivos ni días propios) y dentro del horario.
    static func enJornada(_ ahora: Date = Date()) -> Bool {
        let c = Calendar.current.dateComponents([.hour, .minute], from: ahora)
        let m = (c.hour ?? 0) * 60 + (c.minute ?? 0)
        return hoyLaborable && m >= jornadaInicioMin && m < jornadaFinMin
    }
}

final class Vigilante {
    private var base: URL?
    private var token = ""
    private var tokenApp = ""      // solo la app lo tiene (rutas de la clave de Agentica)
    private let isla: IslaController
    private var temporizador: Timer?
    private var segundos: TimeInterval = 60
    private var silenciarPermisoHasta = Date.distantPast
    private var tareaCierre: DispatchWorkItem?
    private var pruebaHecha = false
    private var saludado = false
    private var fuentes: [DispatchSourceFileSystemObject] = []
    private var tareaCambio: DispatchWorkItem?
    private var tareaMadurez: DispatchWorkItem?
    private var totalAntes = 0
    private(set) var ultimo = ResumenVigilancia()
    var activa = true
    /// Los avisos del notch salen solo si la vigilancia está activa y no hay «No molestar» (menú del icono, 2 h).
    /// «No molestar» no pausa la vigilancia: las cifras y la barra de menús siguen al día, solo se callan los avisos.
    var puedeAvisar: Bool { activa && !AjustesApp.enSilencio }
    /// «Mi día» saluda cada mañana (lo decide el motor): los lunes sustituye al recordatorio del resumen semanal.
    private var miDiaActivo = true

    var abrirVentana: (_ revisar: Bool) -> Void = { _ in }
    var abrirFuncion: (_ nombre: String) -> Void = { _ in }
    var alActualizar: (ResumenVigilancia) -> Void = { _ in }
    /// Se guardó o cambió una nota desde el notch: la ventana actualiza su lista y su recuadro.
    var alCambiarNotas: () -> Void = {}
    /// Se aprobó o devolvió una entrega desde el notch: la ventana actualiza «Equipo» y «Mi día».
    var alCambiarEquipo: () -> Void = {}
    /// «Devolver…» en el notch: la ventana abre «Equipo» y pide el motivo.
    var devolverEnVentana: (_ id: String) -> Void = { _ in }

    init(isla: IslaController) {
        self.isla = isla
        isla.modelo.alAccion = { [weak self] a in self?.manejar(a) }
        isla.vista.alArrastrar = { [weak self] dentro in self?.arrastrando(dentro) }
        isla.vista.alSoltar = { [weak self] urls in self?.soltaron(urls) }
    }

    // MARK: soltar archivos sobre Ranvi
    private func arrastrando(_ dentro: Bool) {
        let m = isla.modelo
        if dentro {
            switch m.fase {
            case .trabajando, .soltado: return
            default: m.fase = .soltando; m.reaccionar(.sorpresa, 0.9)
            }
        } else if case .soltando = m.fase {
            m.fase = faseDescanso()
        }
    }

    private func soltaron(_ urls: [URL]) {
        let m = isla.modelo
        m.fase = .trabajando
        llamar("/api/soltar/proponer", post: ["rutas": urls.map { $0.path }]) { [weak self] d, e in
            guard let self = self else { return }
            let props = (d?["propuestas"] as? [[String: Any]] ?? []).compactMap { p -> Propuesta? in
                guard p["error"] == nil, let r = p["ruta"] as? String else { return nil }
                let conf = p["confianza"] as? String ?? "baja"
                return Propuesta(nombre: p["nombre"] as? String ?? "", destino: p["destino"] as? String ?? "",
                                 seguro: conf != "baja" && (p["marcado"] as? Bool ?? true), ruta: r,
                                 nombreFinal: p["nombre_final"] as? String ?? "")
            }
            Registro.escribir("soltados=\(urls.count) propuestas=\(props.count) error=\(e ?? "-")")
            if props.isEmpty {
                let motivo = ((d?["propuestas"] as? [[String: Any]])?.first?["error"] as? String) ?? e ?? "no se pudo leer"
                m.fase = .error("No puedo guardar eso: \(motivo).")
                m.reaccionar(.molesto, 1.8)
                self.cerrarEn(12)
                return
            }
            m.fase = .soltado(props)
            m.reaccionar(.feliz, 1.4)
        }
    }

    // MARK: agenda: datos del recuadro, aviso N minutos antes de cada reunión (Ajustes) y resumen de la semana los lunes
    private func revisarAgenda() {
        let m = isla.modelo
        llamar("/api/agenda", post: [:]) { d, _ in
            guard let d = d else { return }
            var f = m.funciones
            f.agenda(d)
            if m.funciones != f { m.funciones = f }
        }
        guard AjustesApp.avisoReunionMin > 0 else { return }                 // 0 = no avisar (Ajustes → Agenda)
        llamar("/api/agenda/proximo", post: ["minutos": AjustesApp.avisoReunionMin]) { [weak self] d, _ in
            guard let self = self, let ev = d?["evento"] as? [String: Any], let id = ev["id"] as? String,
                  !m.fase.esTransitoria, self.puedeAvisar else { return }
            switch m.fase { case .pregunta, .sinPermiso: return; default: break }
            let clave = "\(id)|\(ev["inicio"] as? String ?? "")"
            var avisadas = UserDefaults.standard.stringArray(forKey: "reunionesAvisadas") ?? []
            guard !avisadas.contains(clave) else { return }
            avisadas = Array((avisadas + [clave]).suffix(200))
            UserDefaults.standard.set(avisadas, forKey: "reunionesAvisadas")
            let min = ev["minutos"] as? Int ?? 10
            var partes: [String] = []
            if let l = ev["lugar"] as? String, !l.isEmpty { partes.append(l) }
            if let doc = ev["documento"] as? [String: Any], let n = doc["nombre"] as? String { partes.append("Relacionado: \(n)") }
            if partes.isEmpty { partes.append(ev["grupo"] as? String ?? "") }
            m.fase = .aviso(titulo: "En \(min) min: \(ev["titulo"] as? String ?? "")", detalle: partes.joined(separator: " · "), funcion: "agenda")
            m.reaccionar(.sorpresa, 2)
            Registro.escribir("aviso reunion id=\(id)")
            self.cerrarEn(60)
        }
        // lunes desde las 7:00: el resumen de la semana, una vez (si «Mi día» está activo, su saludo lo sustituye)
        guard !miDiaActivo, AjustesApp.resumenLunes else { return }
        let cal = Calendar.current, ahora = Date()
        guard cal.component(.weekday, from: ahora) == 2, AjustesApp.enJornada(ahora) else { return }
        let hoy = ISO8601DateFormatter.string(from: ahora, timeZone: .current, formatOptions: [.withFullDate])
        guard UserDefaults.standard.string(forKey: "resumenLunes") != hoy else { return }
        llamar("/api/resumen", post: ["desplazamiento": 0]) { [weak self] d, _ in
            guard let self = self, let d = d, !m.fase.esTransitoria, self.puedeAvisar else { return }
            switch m.fase { case .pregunta, .sinPermiso: return; default: break }
            UserDefaults.standard.set(hoy, forKey: "resumenLunes")
            let g = d["grupos"] as? [String: [String: Any]] ?? [:]
            let t = g["trabajo"]?["eventos"] as? Int ?? 0, e = g["emprendimiento"]?["eventos"] as? Int ?? 0
            let p = (d["plazos"] as? [String: Any])?["pendientes"] as? Int ?? 0
            m.fase = .aviso(titulo: "¡Buena semana! Esto es lo que viene",
                            detalle: "\(t) reuniones de trabajo, \(e) de emprendimiento y \(p) plazo\(p == 1 ? "" : "s") por cumplir.",
                            funcion: "resumen")
            m.reaccionar(.feliz, 2)
            self.cerrarEn(60)
        }
    }

    // MARK: «Mi día»: un saludo por día hábil desde la hora configurada (7:30), la primera vez que se usa el Mac
    private func revisarMiDia() {
        let m = isla.modelo
        let hoy = ISO8601DateFormatter.string(from: Date(), timeZone: .current, formatOptions: [.withFullDate])
        guard UserDefaults.standard.string(forKey: "miDiaAvisado") != hoy else { return }
        if let desde = UserDefaults.standard.object(forKey: "miDiaDesde") as? Date, desde > Date() { return }   // «Más tarde»
        llamar("/api/hoy/aviso", post: [:]) { [weak self] d, _ in
            guard let self = self, let d = d else { return }
            self.miDiaActivo = d["activo"] as? Bool ?? true
            guard d["mostrar"] as? Bool == true, d["fecha"] as? String == hoy, !m.fase.esTransitoria, self.puedeAvisar else { return }
            switch m.fase { case .pregunta, .sinPermiso: return; default: break }
            UserDefaults.standard.set(hoy, forKey: "miDiaAvisado")
            let lunes = d["lunes"] as? Bool ?? false
            if lunes { UserDefaults.standard.set(hoy, forKey: "resumenLunes") }     // no sale además el del resumen semanal
            m.fase = .aviso(titulo: d["titulo"] as? String ?? "Buenos días", detalle: d["detalle"] as? String ?? "",
                            funcion: lunes ? "inicio|semana" : "inicio")
            m.reaccionar(.feliz, 2)
            Registro.escribir("aviso mi dia lunes=\(lunes)")
            self.cerrarEn(90)
        }
    }

    // MARK: autonomía por regla: las reglas que TÚ autorizaste organizan solas los archivos nuevos (el motor valida y no sobrescribe).
    // Se pregunta al motor cada 2 minutos; sin reglas autorizadas no hace nada. Con «No molestar» o en pausa no se mueve nada.
    private var ultimaAutonomia = Date.distantPast
    private func ejecutarAutonomia() {
        let m = isla.modelo
        guard puedeAvisar, !m.fase.esTransitoria, Date().timeIntervalSince(ultimaAutonomia) > 120 else { return }
        switch m.fase { case .pregunta, .sinPermiso: return; default: break }
        ultimaAutonomia = Date()
        llamar("/api/autonomia/ejecutar", post: ["activa": true], tiempo: 60) { [weak self] d, e in
            guard let self = self, e == nil, let d = d, let n = d["movidos"] as? Int, n > 0, let lote = d["lote"] as? String,
                  !m.fase.esTransitoria else { return }
            let reglas = (d["reglas"] as? [String: Int] ?? [:]).map { "«\($0.key)» (\($0.value))" }.sorted().joined(separator: ", ")
            m.fase = .aviso(titulo: n == 1 ? "Organicé 1 archivo con tus reglas" : "Organicé \(n) archivos con tus reglas",
                            detalle: "Reglas que autorizaste: \(reglas). Si algo no te gusta, puedes deshacerlo.", funcion: "auto|\(lote)")
            m.reaccionar(.orgulloso, 2)
            Registro.escribir("autonomia: movidos=\(n) lote=\(lote) reglas=\(reglas)")
            self.refrescar()
            self.cerrarEn(60)
        }
    }

    // MARK: cierre del día (17:30 por defecto): qué quedó sin hacer y qué viene. Una vez por día hábil; solo informa.
    private func revisarCierre() {
        let m = isla.modelo
        guard !m.fase.esTransitoria, puedeAvisar else { return }
        switch m.fase { case .pregunta, .sinPermiso: return; default: break }
        let hoy = ISO8601DateFormatter.string(from: Date(), timeZone: .current, formatOptions: [.withFullDate])
        guard UserDefaults.standard.string(forKey: "cierreAvisado") != hoy else { return }
        llamar("/api/cierre", post: [:]) { [weak self] d, _ in
            guard let self = self, let d = d, d["mostrar"] as? Bool == true, d["fecha"] as? String == hoy,
                  !m.fase.esTransitoria, self.puedeAvisar else { return }
            switch m.fase { case .pregunta, .sinPermiso: return; default: break }
            UserDefaults.standard.set(hoy, forKey: "cierreAvisado")
            m.fase = .aviso(titulo: d["titulo"] as? String ?? "Cierre del día", detalle: d["detalle"] as? String ?? "",
                            funcion: "cierre|\(d["posponibles"] as? Int ?? 0)")
            m.reaccionar(.pensando, 2)
            Registro.escribir("aviso cierre del dia posponibles=\(d["posponibles"] as? Int ?? 0)")
            self.cerrarEn(90)
        }
    }

    // MARK: «Limpieza de Documentos»: un aviso al mes si se pueden liberar más de «aviso_mensual_gb» (2 GB), en la jornada.
    // Se pregunta al motor una vez al día (días de semana, de 10:00 a 18:00, después del saludo de «Mi día»).
    private func revisarLimpieza() {
        let m = isla.modelo
        guard !m.fase.esTransitoria, puedeAvisar else { return }
        switch m.fase { case .pregunta, .sinPermiso: return; default: break }
        let ahora = Date()
        guard AjustesApp.enJornada(ahora) else { return }                    // dentro de la jornada (Ajustes)
        let hoy = ISO8601DateFormatter.string(from: ahora, timeZone: .current, formatOptions: [.withFullDate])
        guard UserDefaults.standard.string(forKey: "limpiezaRevisada") != hoy else { return }
        UserDefaults.standard.set(hoy, forKey: "limpiezaRevisada")
        llamar("/api/limpieza/aviso", post: [:]) { [weak self] d, _ in
            guard let self = self, let d = d, d["mostrar"] as? Bool == true else { return }
            var ocupada = m.fase.esTransitoria || !self.puedeAvisar
            switch m.fase { case .pregunta, .sinPermiso: ocupada = true; default: break }
            if ocupada { UserDefaults.standard.removeObject(forKey: "limpiezaRevisada"); return }   // se intenta más tarde
            self.llamar("/api/limpieza/aviso", post: ["marcar": true]) { _, _ in }               // ya no sale hasta el mes que viene
            m.fase = .aviso(titulo: d["titulo"] as? String ?? "Puedes liberar espacio en Documentos",
                            detalle: d["detalle"] as? String ?? "", funcion: "limpieza")
            m.reaccionar(.sorpresa, 2)
            Registro.escribir("aviso limpieza mensual")
            self.cerrarEn(45)
        }
    }

    // MARK: correos por responder: datos del recuadro y, una vez al día, aviso si hay correos que llevan días esperando
    func revisarCorreos() {
        // «Esperando respuesta» (fase 4): solo el recuadro; sin aviso propio en el notch
        llamar("/api/esperando/resumen", post: [:]) { [weak self] d, _ in
            guard let self = self, let d = d else { return }
            let m = self.isla.modelo
            var f = m.funciones
            f.esperando(d)
            if m.funciones != f { m.funciones = f }
        }
        llamar("/api/correos/resumen", post: [:]) { [weak self] d, _ in
            guard let self = self, let d = d else { return }
            let m = self.isla.modelo
            var f = m.funciones
            f.correos(d)
            if m.funciones != f { m.funciones = f }
            let atrasados = d["atrasados"] as? Int ?? 0, dias = d["dias_aviso"] as? Int ?? 3
            guard atrasados > 0, !m.fase.esTransitoria, self.puedeAvisar else { return }
            switch m.fase { case .pregunta, .sinPermiso, .aviso: return; default: break }
            let ahora = Date()
            guard AjustesApp.enJornada(ahora) else { return }                  // dentro de la jornada (Ajustes)
            let hoy = ISO8601DateFormatter.string(from: ahora, timeZone: .current, formatOptions: [.withFullDate])
            guard UserDefaults.standard.string(forKey: "correosAvisados") != hoy else { return }
            UserDefaults.standard.set(hoy, forKey: "correosAvisados")
            let viejo = d["mas_antiguo"] as? [String: Any]
            let quien = viejo.map { "El que más espera: \($0["remitente"] as? String ?? "") (\($0["dias"] as? Int ?? 0) días hábiles)." } ?? ""
            m.fase = .aviso(titulo: atrasados == 1 ? "1 correo lleva \(dias)+ días sin respuesta"
                                                   : "\(atrasados) correos llevan \(dias)+ días sin respuesta",
                            detalle: quien, funcion: (viejo?["id"] as? String).map { "correo|\($0)" } ?? "correos")
            m.reaccionar(.pensando, 2)
            Registro.escribir("aviso correos atrasados=\(atrasados)")
            self.cerrarEn(40)
        }
    }

    // MARK: plazos urgentes (vencen hoy o mañana): Ranvi avisa una vez al día por cada uno
    private func revisarPlazos() {
        llamar("/api/plazos/resumen", post: [:]) { [weak self] d, _ in
            guard let self = self, let d = d else { return }
            var f = ResumenFunciones(d)
            let m = self.isla.modelo
            f.conservar(m.funciones)
            if m.funciones != f { m.funciones = f }
            guard !m.fase.esTransitoria, self.puedeAvisar else { return }
            switch m.fase { case .pregunta, .sinPermiso: return; default: break }
            let hoy = ISO8601DateFormatter.string(from: Date(), timeZone: .current, formatOptions: [.withFullDate])
            var avisados = UserDefaults.standard.dictionary(forKey: "plazosAvisados") as? [String: String] ?? [:]
            guard let u = f.urgentes.first(where: { avisados[$0.id] != hoy && $0.habiles >= 0 }) else { return }
            avisados[u.id] = hoy
            UserDefaults.standard.set(avisados.filter { $0.value == hoy }, forKey: "plazosAvisados")
            let cuando = u.habiles == 0 ? "Vence hoy" : "Vence mañana"
            m.fase = .aviso(titulo: "\(cuando): \(u.titulo)", detalle: f.urgentes.count > 1
                ? "Y hay \(f.urgentes.count - 1) plazo\(f.urgentes.count == 2 ? "" : "s") más para hoy o mañana."
                : "Lo encontré en tus documentos, correo o calendario.", funcion: "plazo|\(u.id)")
            m.reaccionar(.sorpresa, 2)
            Registro.escribir("aviso plazo id=\(u.id)")
            self.cerrarEn(40)
        }
    }

    func iniciar(base: URL, token: String, tokenApp: String = "") {
        self.base = base
        self.token = token
        self.tokenApp = tokenApp
        vigilarCarpetas()
        refrescar()
    }

    // MARK: aviso instantáneo del sistema cuando cambia una carpeta (sin leer contenidos)
    private func vigilarCarpetas() {
        guard fuentes.isEmpty else { return }
        for ruta in [NSHomeDirectory() + "/Downloads", NSHomeDirectory() + "/Desktop"] {
            let fd = open(ruta, O_EVTONLY)
            guard fd >= 0 else { continue }      // sin permiso: el resumen lo dirá
            let f = DispatchSource.makeFileSystemObjectSource(fileDescriptor: fd, eventMask: [.write, .rename, .delete],
                                                              queue: .main)
            f.setEventHandler { [weak self] in self?.carpetaCambio() }
            f.setCancelHandler { close(fd) }
            f.resume()
            fuentes.append(f)
        }
        Registro.escribir("vigilando carpetas: \(fuentes.count)")
    }

    /// Algo entró o salió: se mira enseguida (con un respiro de 1 s para que termine de copiarse) y otra vez cuando
    /// el archivo ya tiene la edad mínima (por si seguía descargándose).
    private func carpetaCambio() {
        tareaCambio?.cancel()
        let t = DispatchWorkItem { [weak self] in self?.refrescar() }
        tareaCambio = t
        DispatchQueue.main.asyncAfter(deadline: .now() + 1.0, execute: t)
        tareaMadurez?.cancel()
        let t2 = DispatchWorkItem { [weak self] in
            self?.refrescar()
            DispatchQueue.main.asyncAfter(deadline: .now() + 60) { [weak self] in self?.refrescar() }
        }
        tareaMadurez = t2
        DispatchQueue.main.asyncAfter(deadline: .now() + 6, execute: t2)
    }

    private func programar(cada s: TimeInterval) {
        guard s != segundos || temporizador == nil else { return }
        segundos = s
        temporizador?.invalidate()
        temporizador = Timer.scheduledTimer(withTimeInterval: s, repeats: true) { [weak self] _ in self?.refrescar() }
        RunLoop.main.add(temporizador!, forMode: .common)
    }

    // MARK: red local
    func llamar(_ ruta: String, post cuerpo: [String: Any]? = nil, tiempo: TimeInterval = 20,
                fin: @escaping ([String: Any]?, String?) -> Void) {
        guard let base = base, let url = URL(string: ruta, relativeTo: base)?.absoluteURL else { fin(nil, "El servidor aún no está listo."); return }
        var req = URLRequest(url: url, timeoutInterval: tiempo)
        req.setValue(token, forHTTPHeaderField: "X-Token")
        if !tokenApp.isEmpty { req.setValue(tokenApp, forHTTPHeaderField: "X-Token-App") }
        if let c = cuerpo {
            req.httpMethod = "POST"
            req.setValue("application/json", forHTTPHeaderField: "Content-Type")
            req.httpBody = try? JSONSerialization.data(withJSONObject: c)
        }
        URLSession.shared.dataTask(with: req) { data, _, err in
            DispatchQueue.main.async {
                if let err = err { fin(nil, err.localizedDescription); return }
                let obj = data.flatMap { try? JSONSerialization.jsonObject(with: $0) } as? [String: Any]
                fin(obj, obj?["error"] as? String)
            }
        }.resume()
    }

    // MARK: consulta periódica
    func refrescar() {
        llamar("/api/vigilancia") { [weak self] d, err in
            guard let self = self, let d = d, err == nil else { return }
            if let a = d["ajustes_app"] as? [String: Any] {
                AjustesApp.actualizar(a)
                if let v = (a["personaje_visual"] as? String).flatMap(PersonajeVisual.init(rawValue:)), v != self.isla.modelo.visual { self.isla.modelo.visual = v }
            }
            let r = ResumenVigilancia(d)
            self.ultimo = r
            self.activa = r.nivel != "desactivada"
            self.isla.modelo.resumen = r
            self.programar(cada: r.revisarCadaSegundos)
            self.decidirFase(r)
            self.alActualizar(r)
            self.revisarMiDia()
            self.revisarPlazos()
            self.revisarAgenda()
            self.revisarCorreos()
            self.revisarLimpieza()
            self.revisarCierre()
            self.ejecutarAutonomia()
            self.revisarAprobaciones()
        }
    }

    // MARK: Agentica (fase 6.3): «Lista para aprobar», un aviso por cada entrega que entra en aprobación
    private func revisarAprobaciones() {
        let m = isla.modelo
        guard !m.fase.esTransitoria, puedeAvisar else { return }
        switch m.fase { case .pregunta, .sinPermiso: return; default: break }
        llamar("/api/agentica/aviso", post: [:]) { [weak self] d, _ in
            guard let self = self, let d = d, d["mostrar"] as? Bool == true, let id = d["id"] as? String,
                  !m.fase.esTransitoria, self.puedeAvisar else { return }
            switch m.fase { case .pregunta, .sinPermiso: return; default: break }
            self.llamar("/api/agentica/aviso", post: ["marcar": id]) { _, _ in }          // una sola vez por tarea
            m.tareaAviso = d["tarea"] as? String ?? ""
            m.entregableAviso = d["entregable"] as? String ?? ""
            m.fase = .aviso(titulo: d["titulo"] as? String ?? "Lista para aprobar", detalle: d["detalle"] as? String ?? "",
                            funcion: "aprobar|\(id)")
            m.reaccionar(.sorpresa, 2)
            Registro.escribir("aviso aprobar id=\(id)")
            self.cerrarEn(120)
        }
    }

    /// Fase de descanso: Ranvi siempre visible (si el usuario lo quiere), dormido si la vigilancia está en pausa.
    private func faseDescanso() -> FaseIsla {
        if !ultimo.mostrarSiempre { return .oculta }
        return ultimo.nivel == "desactivada" ? .pausa : .reposo
    }

    private func decidirFase(_ r: ResumenVigilancia) {
        let m = isla.modelo
        if m.fase.esTransitoria { return }          // trabajando / listo / error / saludo: no se pisan
        let descanso = faseDescanso()
        var nueva: FaseIsla = descanso
        if let c = r.sinPermiso.first {
            nueva = Date() < silenciarPermisoHasta ? descanso : .sinPermiso(c)
        } else {
            switch r.nivel {
            case "pregunta": nueva = AjustesApp.enSilencio ? descanso : .pregunta
            case "aviso": nueva = AjustesApp.enSilencio ? descanso : .asoma
            default: nueva = descanso
            }
        }
        // saludo único al abrir la app (solo si todo está tranquilo y el usuario quiere ver a Ranvi)
        if !saludado {
            saludado = true
            if nueva == .reposo {
                Registro.escribir("saludo")
                m.fase = .saluda
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) { m.reaccionar(.guino, 1.2, despues: .feliz) }
                DispatchQueue.main.asyncAfter(deadline: .now() + 6) { [weak self] in
                    guard let self = self, self.isla.modelo.fase == .saluda else { return }
                    self.isla.modelo.fase = self.faseDescanso()
                    self.refrescar()
                }
                return
            }
        }
        if m.fase != nueva { m.fase = nueva; m.expandida = false }
        // llegó algo nuevo: Ranvi se asoma (sorprendido) con la tarjeta abierta unos segundos (como los avisos de Coucou)
        if r.total > totalAntes, nueva == .asoma { m.mostrarBreve(6) }
        totalAntes = r.total
        Registro.escribir("vigilancia nivel=\(r.nivel) total=\(r.total) descargas=\(r.descargas) escritorio=\(r.escritorio) masAntiguoH=\(r.masAntiguoHoras) fase=\(m.fase)")
        if nueva == .pregunta { pruebaAutomatica() }
        if nueva == .reposo || nueva == .pausa { pruebaAutomatica() }
    }

    // Solo para pruebas (variable RANVI_PRUEBA): simula la pulsación de un botón de la isla.
    private func pruebaAutomatica() {
        guard !pruebaHecha, let p = ProcessInfo.processInfo.environment["RANVI_PRUEBA"] else { return }
        let sobrePregunta = ["organizar", "organizar+deshacer", "masTarde", "dejar"].contains(p)
        if sobrePregunta && isla.modelo.fase != .pregunta { return }
        if p == "pausar+reanudar" && isla.modelo.fase != .reposo { return }
        pruebaHecha = true
        DispatchQueue.main.asyncAfter(deadline: .now() + 2) { [weak self] in
            Registro.escribir("PRUEBA pulsa=\(p)")
            switch p {
            case "organizar", "organizar+deshacer": self?.manejar(.organizar)
            case "masTarde": self?.manejar(.masTarde)
            case "dejar": self?.manejar(.dejarAqui)
            case "nota":                       // nota rápida: el panel debe tomar el teclado sin activar la app
                self?.manejar(.notaNueva)
                DispatchQueue.main.asyncAfter(deadline: .now() + 1.5) {
                    guard let self = self else { return }
                    Registro.escribir("PRUEBA nota " + self.isla.estadoTeclado())
                    self.isla.modelo.textoNota = "Revisar el acta del comité el viernes"
                    self.manejar(.notaGuardar)
                    DispatchQueue.main.asyncAfter(deadline: .now() + 2) {
                        Registro.escribir("PRUEBA nota fase=\(self.isla.modelo.fase) " + self.isla.estadoTeclado())
                        if case .nota(.guardada(let id, _)) = self.isla.modelo.fase { self.manejar(.notaAceptar(id)) }
                        DispatchQueue.main.asyncAfter(deadline: .now() + 2) {
                            Registro.escribir("PRUEBA nota fase=\(self.isla.modelo.fase)")
                            self.manejar(.cerrar)
                            DispatchQueue.main.asyncAfter(deadline: .now() + 1) {
                                Registro.escribir("PRUEBA nota cerrada " + self.isla.estadoTeclado())
                            }
                        }
                    }
                }
            case "pausar+reanudar":
                self?.manejar(.pausar)
                DispatchQueue.main.asyncAfter(deadline: .now() + 4) { Registro.escribir("PRUEBA pulsa=reanudar"); self?.manejar(.reanudar) }
            default: break
            }
        }
    }

    // MARK: acciones de los botones
    func manejar(_ a: AccionIsla) {
        let m = isla.modelo
        switch a {
        case .organizar:
            Registro.escribir("accion organizar (aprobado por el usuario)")
            m.fase = .trabajando
            llamar("/api/vigilancia/organizar", post: [:], tiempo: 180) { [weak self] d, e in
                guard let self = self else { return }
                if let e = e {
                    m.fase = .error(e)
                    Registro.escribir("resultado error=\(e)")
                    self.cerrarEn(25)
                    return
                }
                let mov = d?["movidos"] as? Int ?? 0, rev = d?["a_revisar"] as? Int ?? 0
                let lote = d?["lote"] as? String
                Registro.escribir("resultado movidos=\(mov) revisar=\(rev) lote=\(lote ?? "-")")
                m.fase = .listo(movidos: mov, revisar: rev, lote: lote)
                m.reaccionar(mov > 0 ? .orgulloso : .pensando, 2.4)
                self.cerrarEn(20)
                if ProcessInfo.processInfo.environment["RANVI_PRUEBA"] == "organizar+deshacer", let l = lote {   // solo pruebas
                    DispatchQueue.main.asyncAfter(deadline: .now() + 3) { Registro.escribir("PRUEBA pulsa=deshacer"); self.manejar(.deshacer(l)) }
                }
            }
        case .revisar:
            llamar("/api/vigilancia/posponer", post: ["minutos": 30]) { _, _ in }
            m.fase = faseDescanso()
            m.expandida = false
            abrirVentana(true)
        case .abrir:
            m.expandida = false
            abrirVentana(false)
        case .masTarde:
            if case .sinPermiso = m.fase { silenciarPermisoHasta = Date().addingTimeInterval(3600) }
            llamar("/api/vigilancia/posponer", post: ["minutos": ultimo.recordarMinutos]) { [weak self] _, _ in self?.refrescar() }
            m.fase = faseDescanso()
            m.expandida = false
            Registro.escribir("accion masTarde")
        case .dejarAqui:
            llamar("/api/vigilancia/descartar", post: [:]) { [weak self] _, _ in self?.refrescar() }
            m.fase = faseDescanso()
            m.expandida = false
            Registro.escribir("accion dejarAqui")
        case .deshacer(let lote):
            m.reaccionar(.guino, 1.4)
            llamar("/api/deshacer", post: ["lote": lote]) { [weak self] d, e in
                Registro.escribir("deshacer lote=\(lote) devueltos=\(d?["devueltos"] as? Int ?? -1) error=\(e ?? "-")")
                if let self = self { m.fase = self.faseDescanso(); self.refrescar() }
            }
        case .abrirAjustes:
            if let u = URL(string: "x-apple.systempreferences:com.apple.preference.security?Privacy_FilesAndFolders") { NSWorkspace.shared.open(u) }
            silenciarPermisoHasta = Date().addingTimeInterval(300)
            m.fase = faseDescanso()
        case .pausar:
            Registro.escribir("accion pausar")
            m.expandida = false
            fijarActiva(false)
        case .reanudar:
            Registro.escribir("accion reanudar")
            m.expandida = false
            fijarActiva(true)
        case .funcion(let nombre):
            m.expandida = false
            if m.fase.esTransitoria { m.fase = faseDescanso() }
            abrirFuncion(nombre)
        case .guardarSoltados:
            guard case .soltado(let props) = m.fase else { return }
            let items = props.filter { $0.seguro }.map { ["ruta": $0.ruta, "destino": $0.destino, "nombre_final": $0.nombreFinal] }
            m.fase = .trabajando
            llamar("/api/soltar/guardar", post: ["items": items]) { [weak self] d, e in
                guard let self = self else { return }
                if let e = e { m.fase = .error(e); self.cerrarEn(20); return }
                let mov = d?["movidos"] as? Int ?? 0
                m.fase = .listo(movidos: mov, revisar: props.count - mov, lote: d?["lote"] as? String)
                m.reaccionar(mov > 0 ? .orgulloso : .molesto, 2.2)
                Registro.escribir("soltados guardados=\(mov)")
                self.cerrarEn(20)
            }
        case .miDiaLuego:
            UserDefaults.standard.removeObject(forKey: "miDiaAvisado")
            UserDefaults.standard.set(Date().addingTimeInterval(3600), forKey: "miDiaDesde")
            tareaCierre?.cancel()
            m.fase = faseDescanso()
            m.expandida = false
        case .notaNueva:
            if case .trabajando = m.fase { NSSound.beep(); return }          // no interrumpe mientras organiza
            tareaCierre?.cancel()
            switch m.fase {
            case .nota(.escribiendo): isla.enfocarNota(); return
            case .nota(.error): break                                          // «Reintentar»: conserva lo escrito
            default: m.textoNota = ""
            }
            m.fase = .nota(.escribiendo)
            m.reaccionar(.feliz, 0.9)
            Registro.escribir("nota rápida abierta")
        case .notaGuardar:
            let t = m.textoNota.trimmingCharacters(in: .whitespacesAndNewlines)
            guard !t.isEmpty else { NSSound.beep(); return }
            guard case .nota(.escribiendo) = m.fase else { return }
            m.fase = .nota(.guardando)
            llamar("/api/notas/crear", post: ["texto": t]) { [weak self] d, e in
                guard let self = self else { return }
                guard e == nil, let id = (d?["nota"] as? [String: Any])?["id"] as? String else {
                    m.fase = .nota(.error(e ?? "No pude guardar la nota."))
                    return
                }
                m.textoNota = ""
                m.fase = .nota(.guardada(id: id, sugerencia: d?["sugerencia_texto"] as? String ?? ""))
                m.reaccionar(.orgulloso, 1.6)
                Registro.escribir("nota rápida guardada id=\(id)")
                self.alCambiarNotas()
                self.cerrarEn(20)
            }
        case .notaAceptar(let id):
            let s: String = { if case .nota(.guardada(_, let s)) = m.fase { return s }; return "" }()
            tareaCierre?.cancel()
            llamar("/api/notas/aceptar", post: ["id": id]) { [weak self] _, e in
                guard let self = self else { return }
                if let e = e { m.fase = .nota(.error(e)); return }
                m.fase = .nota(.aceptada(s.isEmpty ? "Queda en Notas." : "\(s). Lo verás en Notas y en «Mi día» cuando toque."))
                m.reaccionar(.guino, 1.2)
                self.alCambiarNotas()
                self.cerrarEn(8)
            }
        case .notaVer:
            tareaCierre?.cancel()
            m.fase = faseDescanso()
            m.expandida = false
            abrirFuncion("notas")
        case .notaCancelar:
            m.textoNota = ""
            m.fase = faseDescanso()
            m.expandida = false
            refrescar()
        case .cierrePosponer:
            tareaCierre?.cancel()
            llamar("/api/cierre/posponer", post: [:]) { [weak self] d, e in
                guard let self = self else { return }
                let n = d?["pospuestas"] as? Int ?? 0
                m.fase = .aviso(titulo: e == nil ? "Listo: \(n) recordatorio\(n == 1 ? "" : "s") pasa\(n == 1 ? "" : "n") al siguiente día hábil" : "No pude moverlos",
                                detalle: e ?? "", funcion: "notas")
                m.reaccionar(e == nil ? .orgulloso : .molesto, 2)
                Registro.escribir("cierre del dia: pospuestas=\(n) error=\(e ?? "-")")
                self.refrescar()
                self.cerrarEn(8)
            }
        case .plazoMarcar(let id, let accion), .correoMarcar(let id, let accion):
            // Resolver desde el aviso, con la misma lógica que los botones de la ventana (el motor decide y valida)
            tareaCierre?.cancel()
            let esPlazo: Bool = { if case .plazoMarcar = a { return true }; return false }()
            let cuerpo: [String: Any] = ["id": id, "accion": accion]
            llamar(esPlazo ? "/api/plazos/marcar" : "/api/correos/marcar", post: cuerpo) { [weak self] d, e in
                guard let self = self else { return }
                if let err = e ?? (d?["error"] as? String) {
                    m.fase = .aviso(titulo: "No pude marcarlo", detalle: err, funcion: esPlazo ? "plazos" : "correos")
                    m.reaccionar(.molesto, 1.6)
                } else {
                    let texto = accion == "hecho" ? "Plazo marcado como hecho"
                              : accion == "atendido" ? (esPlazo ? "Plazo marcado como atendido" : "Correo marcado como atendido") : "Listo: ya no te lo recordaré"
                    m.fase = .aviso(titulo: texto, detalle: "", funcion: esPlazo ? "plazos" : "correos")
                    m.reaccionar(.orgulloso, 2)
                }
                Registro.escribir("aviso resuelto desde el notch: \(esPlazo ? "plazo" : "correo") \(accion) error=\(e ?? "-")")
                self.refrescar()
                self.cerrarEn(8)
            }
        case .rapida(let ruta, let cuerpo, let ok, let funcion):
            // Acción rápida de una función, resuelta desde el notch: el motor valida igual que con los botones de la ventana
            tareaCierre?.cancel()
            llamar(ruta, post: cuerpo) { [weak self] d, e in
                guard let self = self else { return }
                if let err = e ?? (d?["error"] as? String) {
                    m.fase = .aviso(titulo: "No pude hacerlo", detalle: err, funcion: funcion)
                    m.reaccionar(.molesto, 1.6)
                } else {
                    m.fase = .aviso(titulo: ok, detalle: "", funcion: funcion)
                    m.reaccionar(.orgulloso, 2)
                }
                Registro.escribir("accion rapida \(ruta) error=\(e ?? "-")")
                self.refrescar()
                self.cerrarEn(8)
            }
        case .abrirUltimoDocumento:
            tareaCierre?.cancel()
            llamar("/api/recientes", post: [:]) { [weak self] d, e in
                guard let self = self else { return }
                let primero = (d?["recientes"] as? [[String: Any]])?.first
                if let ruta = primero?["ruta"] as? String, FileManager.default.fileExists(atPath: ruta) {
                    NSWorkspace.shared.open(URL(fileURLWithPath: ruta))
                    m.fase = .aviso(titulo: "Abriendo «\(primero?["nombre"] as? String ?? "el documento")»", detalle: "", funcion: "buscar")
                    m.reaccionar(.feliz, 1.6)
                } else {
                    m.fase = .aviso(titulo: "No encontré documentos recientes", detalle: e ?? "", funcion: "buscar")
                    m.reaccionar(.molesto, 1.6)
                }
                self.cerrarEn(6)
            }
        case .agenticaAprobar(let id):
            tareaCierre?.cancel()
            let t = m.tareaAviso.isEmpty ? "esta entrega" : "«\(m.tareaAviso)»"
            m.fase = .aviso(titulo: "¿Aprobar \(t)?",
                            detalle: "Pasará a completada en Agentica y se le avisará a quien la entregó. Una tarea aprobada ya no se puede reabrir.",
                            funcion: "aprobarSi|\(id)")
            cerrarEn(60)
        case .agenticaAprobarSi(let id):
            tareaCierre?.cancel()
            m.fase = .aviso(titulo: "Aprobando en Agentica…", detalle: m.tareaAviso, funcion: "equipo")
            llamar("/api/agentica/decidir", post: ["id": id, "accion": "aprobar"], tiempo: 45) { [weak self] d, e in
                guard let self = self else { return }
                if let e = e {
                    m.fase = .aviso(titulo: (d?["cambio"] as? Bool == true) ? "Esa entrega ya cambió" : "No pude aprobar",
                                    detalle: e, funcion: "equipo")
                    m.reaccionar(.molesto, 1.6)
                } else {
                    m.fase = .aviso(titulo: "¡Aprobada!", detalle: d?["mensaje"] as? String ?? "", funcion: "equipo")
                    m.reaccionar(.orgulloso, 2)
                }
                Registro.escribir("aprobar id=\(id) error=\(e ?? "-")")
                self.alCambiarEquipo()
                self.cerrarEn(20)
            }
        case .agenticaDevolver(let id):
            tareaCierre?.cancel()
            m.fase = faseDescanso()
            m.expandida = false
            devolverEnVentana(id)
        case .abrirEnlace(let u):
            if let url = URL(string: u), ["https", "http"].contains(url.scheme?.lowercased() ?? "") { NSWorkspace.shared.open(url) }
        case .cerrar:
            tareaCierre?.cancel()
            m.fase = faseDescanso()
            m.expandida = false
            refrescar()
        }
    }

    private func cerrarEn(_ s: TimeInterval) {
        tareaCierre?.cancel()
        let t = DispatchWorkItem { [weak self] in
            guard let self = self, self.isla.modelo.fase.esTransitoria else { return }
            switch self.isla.modelo.fase {
            case .trabajando, .nota(.escribiendo), .nota(.guardando): return      // no se cierra mientras escribe
            default: break
            }
            self.isla.modelo.fase = self.faseDescanso()
            self.refrescar()
        }
        tareaCierre = t
        DispatchQueue.main.asyncAfter(deadline: .now() + s, execute: t)
    }

    /// Pausar o reanudar la vigilancia (tarjeta de Ranvi y menú de la barra).
    func fijarActiva(_ valor: Bool) {
        llamar("/api/ajustes", post: ["vigilancia_activa": valor]) { [weak self] _, _ in self?.refrescar() }
    }
}
