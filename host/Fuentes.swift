// Lo que Ranvi lee del Mac para encontrar plazos: el Calendario (EventKit) y Mail (AppleScript, solo si Mail está abierto).
// Nada sale del Mac: se le pasa al motor local, que decide qué es un plazo. También «Llevar a Claude» y abrir un correo.
import Foundation
import AppKit
import EventKit

final class Fuentes {
    private let almacen = EKEventStore()
    private var temporizadorCal: Timer?
    private var temporizadorCorreo: Timer?
    private var leyendoCorreo = false
    /// Envía al motor: (tipo, elementos).
    var enviar: (_ tipo: String, _ items: [[String: Any]]) -> Void = { _, _ in }
    /// Envía al motor la bandeja para «Correos por responder»: recibidos recientes, enviados y tus direcciones.
    var enviarBandeja: (_ datos: [String: Any]) -> Void = { _ in }

    private var iniciadas = false

    /// Idempotente: si el motor se reinicia, no se duplican temporizadores ni observadores.
    func iniciar() {
        guard !iniciadas else { return }
        iniciadas = true
        pedirCalendario()
        NotificationCenter.default.addObserver(forName: .EKEventStoreChanged, object: almacen, queue: .main) { [weak self] _ in
            self?.leerCalendario()
        }
        temporizadorCal = Timer.scheduledTimer(withTimeInterval: 15 * 60, repeats: true) { [weak self] _ in self?.leerCalendario() }
        // correo: automáticamente los lunes (una vez ese día, con Mail abierto) o cuando el usuario lo pida
        temporizadorCorreo = Timer.scheduledTimer(withTimeInterval: 20 * 60, repeats: true) { [weak self] _ in
            self?.revisarCorreoSiToca(); self?.marcarLeidosPendientes()
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 20) { [weak self] in self?.revisarCorreoSiToca() }
        NSWorkspace.shared.notificationCenter.addObserver(forName: NSWorkspace.didLaunchApplicationNotification, object: nil,
                                                          queue: .main) { [weak self] n in
            if (n.userInfo?[NSWorkspace.applicationUserInfoKey] as? NSRunningApplication)?.bundleIdentifier == "com.apple.mail" {
                DispatchQueue.main.asyncAfter(deadline: .now() + 15) { self?.revisarCorreoSiToca() }
                DispatchQueue.main.asyncAfter(deadline: .now() + 120) { self?.marcarLeidosPendientes() }
            }
        }
    }

    /// Días que Plazos recuerda lo ya leído del correo (Ajustes → Correo). Igual para todas las cuentas.
    static func diasVentana(_ cuenta: String) -> Int { AjustesApp.correoRecordarDias }

    private static let claveUltima = "correoUltimaRevision"
    static var ultimaRevision: Date? { UserDefaults.standard.object(forKey: claveUltima) as? Date }

    private static let claveBandeja = "bandejaUltimaRevision"
    static var ultimaBandeja: Date? { UserDefaults.standard.object(forKey: claveBandeja) as? Date }

    /// Revisión automática. Plazos (lee el contenido): los lunes, una vez ese día.
    /// Correos por responder (solo fecha, asunto, remitente y si está respondido; es rápido): una vez al día.
    func revisarCorreoSiToca() {
        let cal = Calendar.current
        if cal.component(.weekday, from: Date()) == AjustesApp.correoDiaPlazos,                // lunes, salvo Ajustes
           !(Fuentes.ultimaRevision.map { cal.isDateInToday($0) } ?? false) {
            leerCorreo(); return
        }
        if let u = Fuentes.ultimaBandeja, cal.isDateInToday(u) { return }
        leerCorreo(soloBandeja: true)
    }

    /// «Revisar correo ahora» (lo pide el usuario): si Mail está cerrado, lo abre en segundo plano y espera a que arranque.
    func revisarCorreoAhora() {
        if NSWorkspace.shared.runningApplications.contains(where: { $0.bundleIdentifier == "com.apple.mail" }) { leerCorreo(); return }
        if let u = NSWorkspace.shared.urlForApplication(withBundleIdentifier: "com.apple.mail") {
            let conf = NSWorkspace.OpenConfiguration()
            conf.activates = false
            NSWorkspace.shared.openApplication(at: u, configuration: conf)
            DispatchQueue.main.asyncAfter(deadline: .now() + 15) { [weak self] in self?.leerCorreo() }
        }
    }

    // MARK: marcar como leídos en Mail («Atendida» y «No requiere respuesta» en Correos)
    /// Lo pide la ventana con los mensajes de esa conversación que siguen sin leer. Si Mail está cerrado, quedan
    /// pendientes (también si se cierra Ranvi) y se marcan la próxima vez que Mail esté abierto. Solo cambia «leído».
    private static let clavePorLeer = "correosPorMarcarLeidos"
    private var marcandoLeidos = false

    func marcarLeidos(_ mensajes: [[String: Any]]) {
        let nuevos: [[String]] = mensajes.prefix(40).compactMap { m in
            let v = ["cuenta", "buzon", "id", "pos"].map { String(describing: m[$0] ?? "").prefix(500) }.map(String.init)
            return (v[0].isEmpty || v[1].isEmpty || v[2].isEmpty) ? nil : [v[0], v[1], v[2], Int(v[3]) != nil ? v[3] : "0"]
        }
        guard !nuevos.isEmpty else { return }
        var cola = (UserDefaults.standard.array(forKey: Fuentes.clavePorLeer) as? [[String]]) ?? []
        cola += nuevos.filter { n in !cola.contains(where: { $0[2] == n[2] }) }
        UserDefaults.standard.set(Array(cola.suffix(200)), forKey: Fuentes.clavePorLeer)
        marcarLeidosPendientes()
    }

    func marcarLeidosPendientes() {
        guard !marcandoLeidos,
              NSWorkspace.shared.runningApplications.contains(where: { $0.bundleIdentifier == "com.apple.mail" }),
              let cola = UserDefaults.standard.array(forKey: Fuentes.clavePorLeer) as? [[String]], !cola.isEmpty else { return }
        marcandoLeidos = true
        let lote = Array(cola.prefix(20))
        DispatchQueue.global(qos: .utility).async { [weak self] in
            let (sal, err, cod) = Fuentes.ejecutar(Fuentes.guionLeido, [Fuentes.segundosVentana] + lote.flatMap { Array($0.prefix(4)) }, limite: 140)
            DispatchQueue.main.async {
                self?.marcandoLeidos = false
                let hechos = Set(sal.split(whereSeparator: \.isNewline).map { $0.trimmingCharacters(in: .whitespaces) })
                let intentados = Set(lote.map { $0[2] })
                Registro.escribir("correo marcar leidos pedidos=\(lote.count) marcados=\(hechos.count) estado=\(cod) \(err.prefix(160))")
                // Lo marcado sale de la cola. Lo que no aparece entre los recientes (o si Mail no respondió) se intenta
                // una vez más en la próxima pasada y después se deja: nunca se insiste sobre Mail.
                let resto: [[String]] = ((UserDefaults.standard.array(forKey: Fuentes.clavePorLeer) as? [[String]]) ?? []).compactMap { x in
                    guard x.count >= 4, intentados.contains(x[2]) else { return x }
                    if hechos.contains(x[2]) { return nil }
                    let intentos = (x.count > 4 ? Int(x[4]) ?? 0 : 0) + 1
                    return intentos >= Fuentes.intentosLeido ? nil : Array(x.prefix(4)) + [String(intentos)]
                }
                UserDefaults.standard.set(resto, forKey: Fuentes.clavePorLeer)
            }
        }
    }

    private static let intentosLeido = 2

    /// Marca como leídos los mensajes pedidos buscándolos solo entre los de la ventana (hoy; los lunes, 3 días) de su buzón, con una sola
    /// consulta en bloque por buzón (como al leer la bandeja). Nunca recorre el buzón entero: en cuentas grandes
    /// (Exchange) eso deja a Mail sin responder durante minutos. Argumentos de 4 en 4: cuenta, buzón, id, posición.
    /// Devuelve los ids marcados, uno por línea.
    private static let guionLeido = """
    \(manejadorVentana)
    on run argv
      set corte to (current date) - ((item 1 of argv) as integer)
      set hechos to {}
      set claves to {}
      set listas to {}
      set refsx to {}
      with timeout of 30 seconds
      tell application "Mail"
        repeat with i from 2 to (count of argv) by 4
          try
            set mb to mailbox (item (i + 1) of argv) of account (item i of argv)
            set buscado to item (i + 2) of argv
            set clave to (item i of argv) & "/" & (item (i + 1) of argv)
            set k to 0
            repeat with c from 1 to count of claves
              if item c of claves is clave then set k to c
            end repeat
            if k = 0 then
              set ids to {}
              set refs to {}
              try
                set refs to item 1 of my recientes(mb, corte, false, 100)
                repeat with m in refs
                  set end of ids to (message id of m)
                end repeat
              end try
              set end of claves to clave
              set end of listas to ids
              set end of refsx to refs
              set k to count of claves
            end if
            set ids to item k of listas
            repeat with j from 1 to count of ids
              if item j of ids is buscado then
                set read status of (item j of (item k of refsx)) to true
                set end of hechos to buscado
                exit repeat
              end if
            end repeat
          end try
        end repeat
      end tell
      end timeout
      set AppleScript's text item delimiters to linefeed
      set r to hechos as text
      set AppleScript's text item delimiters to ""
      return r
    end run
    """

    // MARK: Calendario
    func pedirCalendario() {
        let listo: (Bool, Error?) -> Void = { [weak self] ok, _ in
            DispatchQueue.main.async { if ok { self?.leerCalendario() } else { Registro.escribir("calendario sin permiso") } }
        }
        if #available(macOS 14.0, *) { almacen.requestFullAccessToEvents(completion: listo) }
        else { almacen.requestAccess(to: .event, completion: listo) }
    }

    /// Marca al inicio de las notas de los eventos creados por Ranvi (se reconocen para no leerlos de vuelta).
    static let marcaPropia = "[Ranvi]"

    /// Crea un evento de día completo para un plazo: sin invitados, con aviso a las 15:00 del día anterior y una sola vez
    /// por plazo. Necesita el permiso de Calendario que ya se usa para leer.
    func crearEventoPlazo(id: String, titulo: String, fecha: String, detalle: String, fin: @escaping (Bool, String) -> Void) {
        let permitido: Bool
        if #available(macOS 14.0, *) { permitido = EKEventStore.authorizationStatus(for: .event) == .fullAccess }
        else { permitido = EKEventStore.authorizationStatus(for: .event) == .authorized }
        guard permitido else { fin(false, "Ranvi no tiene permiso de Calendario. Dalo en «Salud de Ranvi»."); return }
        guard let cal = almacen.defaultCalendarForNewEvents, cal.allowsContentModifications else {
            fin(false, "No hay un calendario donde guardar eventos."); return
        }
        var hechos = UserDefaults.standard.dictionary(forKey: "plazosEnCalendario") as? [String: String] ?? [:]
        if let ev = hechos[id], almacen.event(withIdentifier: ev) != nil { fin(true, "Ese plazo ya está en tu Calendario."); return }
        let f = DateFormatter()
        f.calendar = Calendar.current; f.timeZone = .current; f.dateFormat = "yyyy-MM-dd"
        guard let dia = f.date(from: fecha) else { fin(false, "La fecha del plazo no es válida."); return }
        let e = EKEvent(eventStore: almacen)
        e.calendar = cal
        e.title = "Plazo: " + String(titulo.prefix(200))
        e.isAllDay = true
        e.startDate = dia; e.endDate = dia
        e.availability = .free
        e.notes = Fuentes.marcaPropia + " " + String(detalle.prefix(1500))
        e.addAlarm(EKAlarm(relativeOffset: -9 * 3600))
        do {
            try almacen.save(e, span: .thisEvent)
            if let ident = e.eventIdentifier { hechos[id] = ident; UserDefaults.standard.set(hechos, forKey: "plazosEnCalendario") }
            Registro.escribir("plazo a calendario: \(fecha) en «\(cal.title)»")
            fin(true, "Añadido a tu calendario «\(cal.title)» el \(fecha), con aviso la tarde anterior.")
        } catch { fin(false, "No pude guardarlo: \(error.localizedDescription)") }
    }

    func leerCalendario() {
        let ok: Bool
        if #available(macOS 14.0, *) { ok = EKEventStore.authorizationStatus(for: .event) == .fullAccess }
        else { ok = EKEventStore.authorizationStatus(for: .event) == .authorized }
        guard ok else { return }
        let hoy = Calendar.current.startOfDay(for: Date())
        let desde = hoy.addingTimeInterval(-7 * 86400), hasta = hoy.addingTimeInterval(90 * 86400)
        let pred = almacen.predicateForEvents(withStart: desde, end: hasta, calendars: nil)
        let iso = ISO8601DateFormatter()
        // los eventos que Ranvi mismo creó para un plazo no se vuelven a leer (no serían plazos nuevos ni reuniones)
        let items: [[String: Any]] = almacen.events(matching: pred).filter { !($0.notes ?? "").hasPrefix(Fuentes.marcaPropia) }.prefix(600).map { e in
            ["id": e.eventIdentifier ?? "", "titulo": e.title ?? "", "calendario": e.calendar?.title ?? "",
             "cuenta": e.calendar?.source?.title ?? "", "fin": iso.string(from: e.endDate), "lugar": e.location ?? "",
             "inicio": iso.string(from: e.startDate), "todo_el_dia": e.isAllDay ? "1" : "", "notas": String((e.notes ?? "").prefix(3000))]
        }
        Registro.escribir("calendario eventos=\(items.count) calendarios=" + almacen.calendars(for: .event)
            .map { "\($0.source?.title ?? "?")/\($0.title)" }.joined(separator: ", "))
        enviar("calendario", items)
    }

    // MARK: Mail (Gmail e institucional, si están en la app Mail)
    // 1) Pasada rápida: por cada cuenta, de golpe, id + fecha + asunto + remitente de la bandeja de entrada (21 días).
    // 2) Solo los correos nuevos (máx. 40 por vuelta) se leen completos; el resto sale de la caché. Así es rápido siempre.
    private static let separadorM = "<<<M>>>", separadorF = "<<<F>>>"
    private var cacheCorreo: [String: [String: String]] = Fuentes.leerCacheCorreo()
    /// Desde qué posición se listan los correos: 0 = lo más reciente; sube de 150 en 150 mientras se pone al día.
    private var profundidad = 0

    /// Hasta dónde mira Ranvi en Mail: los correos de hoy; los lunes, los de los últimos 3 días (desde el viernes).
    /// Lo decide el motor (Ajustes → Correo) y llega en AjustesApp. Nunca recorre más atrás: en buzones grandes
    /// (Exchange) eso deja a Mail sin responder.
    static func inicioVentana(_ ahora: Date = Date()) -> Date {
        let cal = Calendar.current
        let hoy = cal.startOfDay(for: ahora)
        var dias = AjustesApp.correoVentanaDias ?? (cal.component(.weekday, from: ahora) == 2 ? 3 : 0)
        // Si Ranvi o el Mac estuvieron apagados, la ventana llega hasta la última revisión exitosa (tope: 3 días, o lo que
        // pida Ajustes si es más): el correo de un día sin revisar ya no se pierde. La lectura sigue siendo de uno en uno.
        if let u = ultimaBandeja {
            let sinRevisar = cal.dateComponents([.day], from: cal.startOfDay(for: u), to: hoy).day ?? 0
            dias = max(dias, min(sinRevisar, max(3, dias)))
        }
        return cal.date(byAdding: .day, value: -dias, to: hoy) ?? hoy
    }
    /// Segundos desde el inicio de la ventana (lo que reciben los guiones de Mail).
    static var segundosVentana: String { String(Int(Date().timeIntervalSince(inicioVentana())) + 60) }

    /// Los mensajes del buzón posteriores a «corte», desde el más reciente, pedidos de uno en uno con una pausa y un
    /// tope de tiempo (en buzones grandes Mail tarda ~1 s en ubicar cada uno). Devuelve {refs, posiciones}.
    private static let manejadorVentana = """
    on recientes(mb, corte, enviado, presupuesto)
      -- Los mensajes del buzón posteriores a «corte», del más reciente hacia atrás (máx. 300 o «presupuesto» segundos).
      -- De uno en uno y con una pausa: en buzones grandes Mail tarda ~1 s en ubicar cada mensaje y, mientras tanto, no
      -- atiende nada más; así nunca queda ocupado más de un segundo seguido. Devuelve {refs, posiciones}.
      tell application "Mail"
        set refs to {}
        set poss to {}
        set total to count of messages of mb
        if total = 0 then return {refs, poss}
        set rec to true
        try
          if total > 1 then
            if enviado then
              set rec to ((date sent of message 1 of mb) ≥ (date sent of message total of mb))
            else
              set rec to ((date received of message 1 of mb) ≥ (date received of message total of mb))
            end if
          end if
        end try
        set t0 to current date
        set n to 0
        repeat while n < total and n < 300
          if ((current date) - t0) > presupuesto then exit repeat
          if rec then
            set q to n + 1
          else
            set q to total - n
          end if
          set m to message q of mb
          set fuera to true
          try
            if enviado then
              set fuera to ((date sent of m) < corte)
            else
              set fuera to ((date received of m) < corte)
            end if
          end try
          if fuera then exit repeat
          set end of refs to m
          set end of poss to q
          set n to n + 1
          delay 0.15
        end repeat
        return {refs, poss}
      end tell
    end recientes
    """

    private static var rutaCacheCorreo: URL {
        Datos.carpeta.appendingPathComponent("correo_cache.json")
    }
    private static func leerCacheCorreo() -> [String: [String: String]] {
        guard let d = try? Data(contentsOf: rutaCacheCorreo),
              let o = try? JSONSerialization.jsonObject(with: d) as? [String: [String: String]] else { return [:] }
        return o
    }
    private func guardarCacheCorreo() {
        if let d = try? JSONSerialization.data(withJSONObject: cacheCorreo) {
            try? FileManager.default.createDirectory(at: Fuentes.rutaCacheCorreo.deletingLastPathComponent(), withIntermediateDirectories: true)
            try? d.write(to: Fuentes.rutaCacheCorreo, options: .atomic)
        }
    }

    private static let guionLista = """
    \(manejadorVentana)
    on registrar(t)
      try
        set ruta to system attribute "RANVI_LOG"
        if ruta is not "" then do shell script "echo " & quoted form of ("correo-paso " & t) & " >> " & quoted form of ruta
      end try
    end registrar
    on run argv
    set desde to 0
    if (count of argv) > 0 then set desde to (item 1 of argv) as integer
    set segs to 86400
    if (count of argv) > 1 then set segs to (item 2 of argv) as integer
    set corte to (current date) - segs
    set salida to ""
    set nombresEntrada to {"INBOX", "Inbox", "Bandeja de entrada", "Recibidos", "Entrada"}
    with timeout of 200 seconds
    tell application "Mail"
      repeat with cta in accounts
        try
          set nc to name of cta
          try
            set dirs to email addresses of cta
            set AppleScript's text item delimiters to ","
            set salida to salida & "<<<M>>>__CUENTA__<<<F>>>" & nc & "<<<F>>>" & (dirs as text)
            set AppleScript's text item delimiters to ""
          end try
          repeat with mb in (mailboxes of cta)
            set nm to name of mb
            if desde = 0 and (nm contains "Sent" or nm contains "Enviad" or nm contains "enviad") then
              -- lo que enviaste: sirve para saber qué ya respondiste y para «Esperando respuesta»
              try
                set rr to my recientes(mb, corte, true, 90)
                set refs to item 1 of rr
                set poss to item 2 of rr
                set lineas to {}
                repeat with i from 1 to count of refs
                  set m to item i of refs
                  try
                    set epara to ""
                    try
                      set AppleScript's text item delimiters to ","
                      set epara to (address of to recipients of m) as text
                      set AppleScript's text item delimiters to ""
                    end try
                    set end of lineas to "__ENVIADO__<<<F>>>" & nc & "<<<F>>>" & ((date sent of m) as «class isot» as string) & "<<<F>>>" & (subject of m) & "<<<F>>>" & (message id of m) & "<<<F>>>" & nm & "<<<F>>>" & (item i of poss) & "<<<F>>>" & epara
                  end try
                end repeat
                my registrar(nc & " " & nm & ": enviados en la ventana " & (count of lineas))
                if (count of lineas) > 0 then
                  set AppleScript's text item delimiters to "<<<M>>>"
                  set salida to salida & "<<<M>>>" & (lineas as text)
                  set AppleScript's text item delimiters to ""
                end if
              end try
            end if
            if nombresEntrada contains nm then
              set rr to my recientes(mb, corte, false, 150)
              set refs to item 1 of rr
              set poss to item 2 of rr
              set lineas to {}
              repeat with i from 1 to count of refs
                set m to item i of refs
                try
                  set l to nc & "<<<F>>>" & nm & "<<<F>>>" & (message id of m) & "<<<F>>>" & (item i of poss) & "<<<F>>>" & "true"
                  set l to l & "<<<F>>>" & ((date received of m) as «class isot» as string) & "<<<F>>>" & (subject of m) & "<<<F>>>" & (sender of m) & "<<<F>>>" & (was replied to of m) & "<<<F>>>" & (read status of m)
                  -- destinatarios directos («Para»): si solo estás en copia o va a una lista, no cuenta como por responder
                  set para to ""
                  try
                    set AppleScript's text item delimiters to ","
                    set para to (address of to recipients of m) as text
                    set AppleScript's text item delimiters to ""
                  end try
                  set end of lineas to l & "<<<F>>>" & para
                end try
              end repeat
              my registrar(nc & " " & nm & ": en la ventana " & (count of lineas))
              if (count of lineas) > 0 then
                set AppleScript's text item delimiters to "<<<M>>>"
                set salida to salida & "<<<M>>>" & (lineas as text)
                set AppleScript's text item delimiters to ""
              end if
            end if
          end repeat
        end try
      end repeat
    end tell
    end timeout
    return salida
    end run
    """

    private static let guionDetalle = """
    on run argv
      set salida to ""
      with timeout of 260 seconds
      tell application "Mail"
        repeat with i from 1 to (count of argv) by 4
          try
            set mb to mailbox (item (i + 1) of argv) of account (item i of argv)
            set buscado to item (i + 2) of argv
            set p to (item (i + 3) of argv) as integer
            set total to count of messages of mb
            repeat with d in {0, 1, -1, 2, -2, 3, 4, 5}
              set q to p + d
              if q ≥ 1 and q ≤ total then
                set m to message q of mb
                if (message id of m) is buscado then
                  set c to content of m
                  if (length of c) > 4000 then set c to text 1 thru 4000 of c
                  set fr to ""
                  try
                    set fr to (date received of m) as «class isot» as string
                  on error
                    try
                      set fr to (date sent of m) as «class isot» as string
                    end try
                  end try
                  set salida to salida & "<<<M>>>" & buscado & "<<<F>>>" & fr & "<<<F>>>" & (subject of m) & "<<<F>>>" & (sender of m) & "<<<F>>>" & c
                  exit repeat
                end if
              end if
            end repeat
          end try
        end repeat
      end tell
      end timeout
      return salida
    end run
    """

    /// Ejecuta un AppleScript con osascript (fuera del hilo principal). Devuelve (salida, error, código).
    private static func ejecutar(_ guion: String, _ args: [String], limite: TimeInterval) -> (String, String, Int32) {
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "/usr/bin/osascript")
        p.arguments = ["-e", guion] + args
        let salida = Pipe(), errores = Pipe()
        p.standardOutput = salida
        p.standardError = errores
        do { try p.run() } catch { return ("", "\(error)", -1) }
        DispatchQueue.global().asyncAfter(deadline: .now() + limite) { if p.isRunning { p.terminate() } }
        let d = salida.fileHandleForReading.readDataToEndOfFile()
        let e = errores.fileHandleForReading.readDataToEndOfFile()
        p.waitUntilExit()
        return (String(data: d, encoding: .utf8) ?? "", String(data: e, encoding: .utf8) ?? "", p.terminationStatus)
    }

    /// Lee Mail por tandas: lista de ids (rápida) y el detalle de hasta 25 correos nuevos por buzón, del más reciente al
    /// más antiguo, hasta llegar a los de hace más de 21 días. Lo leído queda en caché: después solo se lee lo nuevo.
    func leerCorreo(soloBandeja: Bool = false) {
        guard !leyendoCorreo,
              NSWorkspace.shared.runningApplications.contains(where: { $0.bundleIdentifier == "com.apple.mail" }) else { return }
        leyendoCorreo = true
        var cache = cacheCorreo
        let desde = profundidad
        DispatchQueue.global(qos: .utility).async { [weak self] in
            let t0 = Date()
            func limite(_ cuenta: String) -> Date { Date().addingTimeInterval(-Double(Fuentes.diasVentana(cuenta)) * 86400) }
            let iso = ISO8601DateFormatter()
            iso.formatOptions = [.withFullDate, .withTime, .withColonSeparatorInTime, .withDashSeparatorInDate]
            iso.timeZone = .current
            let (lista, e1, c1) = Fuentes.ejecutar(Fuentes.guionLista, [String(desde), Fuentes.segundosVentana], limite: 330)
            // por buzón, en orden del más reciente al más antiguo
            var buzones: [String: [(cuenta: String, buzon: String, id: String, pos: Int)]] = [:]
            var orden: [String] = []
            var bandeja: [[String: Any]] = [], enviados: [[String: Any]] = [], direcciones: [String] = []
            let limpiar = { (t: String) in t.trimmingCharacters(in: .whitespacesAndNewlines) }
            for bloque in lista.components(separatedBy: Fuentes.separadorM).dropFirst() {
                let c = bloque.components(separatedBy: Fuentes.separadorF)
                if c.first == "__CUENTA__" {
                    if c.count >= 3 { direcciones += c[2].split(separator: ",").map { limpiar(String($0)) } }
                    continue
                }
                if c.first == "__ENVIADO__" {
                    guard c.count >= 4 else { continue }
                    var e: [String: Any] = ["cuenta": c[1], "fecha": limpiar(c[2]), "asunto": limpiar(c[3])]
                    if c.count >= 8 {             // id, buzón, posición y destinatarios: para «Esperando respuesta»
                        e["id"] = limpiar(c[4]); e["buzon"] = c[5]; e["pos"] = limpiar(c[6]); e["para"] = limpiar(c[7...].joined(separator: ","))
                    }
                    enviados.append(e)
                    continue
                }
                guard c.count >= 5, let pos = Int(c[3]) else { continue }
                if c.count >= 10 {
                    bandeja.append(["id": c[2], "cuenta": c[0], "buzon": c[1], "pos": c[3], "fecha": limpiar(c[5]), "asunto": limpiar(c[6]),
                                    "de": limpiar(c[7]), "respondido": limpiar(c[8]), "leido": limpiar(c[9]),
                                    "para": c.count >= 11 ? limpiar(c[10]) : ""])
                }
                let clave = c[0] + "/" + c[1]
                if buzones[clave] == nil { orden.append(clave) }
                buzones[clave, default: []].append((c[0], c[1], c[2], pos))
                if c[4].trimmingCharacters(in: .whitespacesAndNewlines) == "false" { buzones[clave]?.sort { $0.pos > $1.pos } }
            }
            if desde == 0 && c1 == 0 && !bandeja.isEmpty {
                let datos: [String: Any] = ["bandeja": bandeja, "enviados": enviados, "direcciones": direcciones,
                                            "desde": iso.string(from: Fuentes.inicioVentana(t0))]
                DispatchQueue.main.async {
                    self?.enviarBandeja(datos)
                    UserDefaults.standard.set(Date(), forKey: Fuentes.claveBandeja)
                    Registro.escribir("bandeja recibidos=\(bandeja.count) enviados=\(enviados.count) direcciones=\(direcciones.count)")
                }
            }
            if soloBandeja {
                DispatchQueue.main.async {
                    self?.leyendoCorreo = false
                    Registro.escribir("bandeja seg=\(Int(Date().timeIntervalSince(t0))) estado=\(c1) \(e1.prefix(200))")
                }
                return
            }
            var pedir: [(cuenta: String, buzon: String, id: String, pos: Int)] = []
            for clave in orden {
                pedir += (buzones[clave] ?? []).filter { cache[$0.id] == nil }.prefix(25)
            }
            var c2: Int32 = 0, e2 = ""
            if !pedir.isEmpty {
                let args = pedir.flatMap { [$0.cuenta, $0.buzon, $0.id, String($0.pos)] }
                let (det, e, c) = Fuentes.ejecutar(Fuentes.guionDetalle, args, limite: 280)
                c2 = c; e2 = e
                var leidos: [String: [String]] = [:]
                for bloque in det.components(separatedBy: Fuentes.separadorM).dropFirst() {
                    let x = bloque.components(separatedBy: Fuentes.separadorF)
                    if x.count >= 5 { leidos[x[0]] = Array(x[1...]) }
                }
                for clave in orden {
                    let lista = buzones[clave] ?? []
                    for (i, m) in lista.enumerated() {
                        guard let x = leidos[m.id] else { continue }
                        let fecha = iso.date(from: x[0]) ?? Date()
                        if fecha < limite(m.cuenta) {
                            // ya es antiguo: este y todos los siguientes de este buzón quedan fuera
                            for r in lista[i...] where cache[r.id] == nil { cache[r.id] = ["viejo": "1"] }
                            break
                        }
                        cache[m.id] = ["id": m.id, "cuenta": m.cuenta, "buzon": m.buzon, "fecha": x[0], "asunto": x[1], "de": x[2],
                                       "texto": x[3...].joined(separator: " ").trimmingCharacters(in: .whitespacesAndNewlines)]
                    }
                }
            }
            // la caché olvida lo que ya salió de la ventana de 21 días (los «viejos» solo se recuerdan si siguen a la vista)
            let vistos = Set(buzones.values.flatMap { $0.map { $0.id } })
            cache = cache.filter { k, v in
                if v["viejo"] != nil { return vistos.contains(k) || desde > 0 }
                return (v["fecha"].flatMap { iso.date(from: $0) } ?? .distantPast) >= limite(v["cuenta"] ?? "")
            }
            let items: [[String: Any]] = cache.values.filter {
                $0["viejo"] == nil && ($0["fecha"].flatMap { iso.date(from: $0) } ?? .distantPast) >= limite($0["cuenta"] ?? "")
            }
            let pendientes = orden.reduce(0) { n, clave in n + (buzones[clave] ?? []).filter { cache[$0.id] == nil }.count }
            DispatchQueue.main.async {
                guard let self = self else { return }
                self.leyendoCorreo = false
                Registro.escribir("correo desde=\(desde) lista=\(buzones.values.map { $0.count }.reduce(0, +)) pedidos=\(pedir.count) correos=\(items.count) pendientes=\(pendientes) seg=\(Int(Date().timeIntervalSince(t0))) estado=\(c1)/\(c2) \((e1 + e2).prefix(200))")
                guard c1 == 0 else { return }
                self.cacheCorreo = cache
                self.guardarCacheCorreo()
                self.enviar("correo", items)
                if pendientes > 0 && !pedir.isEmpty {        // sigue poniéndose al día por tandas
                    DispatchQueue.main.asyncAfter(deadline: .now() + 30) { [weak self] in self?.leerCorreo() }
                } else {
                    self.profundidad = 0                           // al día: las próximas vueltas solo miran lo nuevo
                    UserDefaults.standard.set(Date(), forKey: Fuentes.claveUltima)
                    Registro.escribir("correo revision completa")
                }
            }
        }
    }

    /// «Esperando respuesta»: lee el texto de unos pocos correos enviados (máx. 25, los que el motor pide) para saber si
    /// pediste algo. Solo esos y en segundo plano; el texto se queda en el Mac.
    func leerTextosEnviados(_ pedidos: [[String: Any]], intento: Int = 0, fin: @escaping ([String: String]) -> Void) {
        let lista = pedidos.prefix(25).compactMap { p -> [String]? in
            guard let c = p["cuenta"] as? String, let b = p["buzon"] as? String, let i = p["id"] as? String,
                  !c.isEmpty, !b.isEmpty, !i.isEmpty, Int("\(p["pos"] ?? "")") != nil else { return nil }
            return [c, b, i, "\(p["pos"] ?? "")"]
        }
        guard !lista.isEmpty,
              NSWorkspace.shared.runningApplications.contains(where: { $0.bundleIdentifier == "com.apple.mail" }) else { return }
        if leyendoCorreo {                                  // Mail está ocupado con otra lectura: lo intenta más tarde
            if intento < 6 {
                DispatchQueue.main.asyncAfter(deadline: .now() + 120) { [weak self] in
                    self?.leerTextosEnviados(pedidos, intento: intento + 1, fin: fin)
                }
            }
            return
        }
        leyendoCorreo = true
        DispatchQueue.global(qos: .utility).async { [weak self] in
            let (det, e, c) = Fuentes.ejecutar(Fuentes.guionDetalle, lista.flatMap { $0 }, limite: 200)
            var textos: [String: String] = [:]
            for bloque in det.components(separatedBy: Fuentes.separadorM).dropFirst() {
                let x = bloque.components(separatedBy: Fuentes.separadorF)
                if x.count >= 5 { textos[x[0]] = String(x[4...].joined(separator: " ").trimmingCharacters(in: .whitespacesAndNewlines).prefix(3000)) }
            }
            DispatchQueue.main.async {
                self?.leyendoCorreo = false
                Registro.escribir("enviados textos pedidos=\(lista.count) leidos=\(textos.count) estado=\(c) \(e.prefix(200))")
                if !textos.isEmpty { fin(textos) }
            }
        }
    }

    // MARK: abrir y llevar a Claude
    static func abrirCorreo(_ id: String) {
        let limpio = id.trimmingCharacters(in: CharacterSet(charactersIn: "<> "))
        let cod = limpio.addingPercentEncoding(withAllowedCharacters: .urlPathAllowed.subtracting(CharacterSet(charactersIn: "/?#"))) ?? limpio
        if let u = URL(string: "message://%3C\(cod)%3E") { NSWorkspace.shared.open(u) }
    }

    static func abrirCalendario() {
        if let u = NSWorkspace.shared.urlForApplication(withBundleIdentifier: "com.apple.iCal") {
            NSWorkspace.shared.openApplication(at: u, configuration: NSWorkspace.OpenConfiguration())
        }
    }

    /// «Responder con Claude»: lee de Mail el texto de ese correo (solo ese, en segundo plano) y abre Claude con la petición
    /// y el correo ya escritos. Si Mail no responde, abre Claude igual con lo que se sabe (asunto, remitente, fecha).
    static func llevarCorreoAClaude(cuenta: String, buzon: String, id: String, pos: String, peticion: String,
                                    enviado: Bool = false) {
        let abierto = NSWorkspace.shared.runningApplications.contains { $0.bundleIdentifier == "com.apple.mail" }
        guard abierto, !cuenta.isEmpty, !buzon.isEmpty, Int(pos) != nil else {
            llevarAClaude(texto: peticion, archivo: nil); return
        }
        DispatchQueue.global(qos: .userInitiated).async {
            let (det, _, cod) = ejecutar(guionDetalle, [cuenta, buzon, id, pos], limite: 40)
            var texto = peticion
            if cod == 0, let bloque = det.components(separatedBy: separadorM).dropFirst().first {
                let x = bloque.components(separatedBy: separadorF)
                if x.count >= 5 {
                    let cuerpo = x[4...].joined(separator: " ").trimmingCharacters(in: .whitespacesAndNewlines)
                    texto += "\n\n--- \(enviado ? "Correo que enviaste" : "Correo recibido") ---\nDe: \(x[3])\nFecha: \(x[1])\nAsunto: \(x[2])\n\n\(cuerpo.prefix(5000))"
                }
            }
            Registro.escribir("claude correo leido=\(texto.count > peticion.count) estado=\(cod)")
            DispatchQueue.main.async { llevarAClaude(texto: texto, archivo: nil) }
        }
    }

    /// Abre Claude con la petición escrita y deja el documento en el portapapeles (⌘V lo adjunta).
    static func llevarAClaude(texto: String, archivo: String?) {
        let pb = NSPasteboard.general
        pb.clearContents()
        if let a = archivo, FileManager.default.fileExists(atPath: a) {
            pb.writeObjects([URL(fileURLWithPath: a) as NSURL])
        } else {
            pb.setString(texto, forType: .string)
        }
        var comp = URLComponents()
        comp.scheme = "claude"; comp.host = "claude.ai"; comp.path = "/new"
        comp.queryItems = [URLQueryItem(name: "q", value: texto)]
        if let u = comp.url, NSWorkspace.shared.open(u) { return }
        if let app = NSWorkspace.shared.urlForApplication(withBundleIdentifier: "com.anthropic.claudefordesktop") {
            NSWorkspace.shared.openApplication(at: app, configuration: NSWorkspace.OpenConfiguration())
        }
    }
}
