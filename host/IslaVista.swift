// La isla: una forma negra que se funde con el notch (o cuelga del borde superior si la pantalla no tiene notch).
import SwiftUI

struct FormaIsla: Shape {
    var radio: CGFloat = 22
    func path(in r: CGRect) -> Path {
        var p = Path()
        p.move(to: CGPoint(x: r.minX, y: r.minY))
        p.addLine(to: CGPoint(x: r.maxX, y: r.minY))
        p.addLine(to: CGPoint(x: r.maxX, y: r.maxY - radio))
        p.addArc(tangent1End: CGPoint(x: r.maxX, y: r.maxY), tangent2End: CGPoint(x: r.maxX - radio, y: r.maxY), radius: radio)
        p.addLine(to: CGPoint(x: r.minX + radio, y: r.maxY))
        p.addArc(tangent1End: CGPoint(x: r.minX, y: r.maxY), tangent2End: CGPoint(x: r.minX, y: r.maxY - radio), radius: radio)
        p.closeSubpath()
        return p
    }
}

struct BotonIsla: View {
    enum Estilo { case principal, suave }
    var texto: String
    var estilo: Estilo = .suave
    var accion: () -> Void
    var body: some View {
        Button(action: accion) {
            Text(texto)
                .font(.system(size: 12, weight: .semibold, design: .rounded))
                .lineLimit(1).fixedSize()
                .foregroundColor(estilo == .principal ? .black : .white)
                .padding(.horizontal, 12).padding(.vertical, 6)
                .background(Capsule().fill(estilo == .principal ? Color(hex: 0xFFC25C) : Color.white.opacity(0.16)))
        }
        .buttonStyle(.plain)
    }
}

struct IslaVista: View {
    @ObservedObject var m: ModeloIsla
    var geo: GeometriaPantalla
    var tiempoFijo: Double? = nil

    private var tam: CGSize { geo.tamano(para: m.disposicion, lineas: m.lineas) }
    /// El resorte de apertura de Coucou (rápido y con un pequeño rebote).
    private let resorte = Animation.spring(response: 0.42, dampingFraction: 0.74)

    var body: some View {
        // El panel es fijo; la isla se dibuja arriba y al centro y es lo único que cambia de tamaño.
        VStack(spacing: 0) {
            if m.disposicion != .oculta {
                ZStack(alignment: .top) {
                    FormaIsla(radio: m.disposicion == .tarjeta ? 24 : 16).fill(Color.black)
                        .shadow(color: .black.opacity(m.disposicion == .tarjeta ? 0.45 : 0), radius: 14, y: 6)
                    contenido
                        .transition(.opacity.combined(with: .scale(scale: 0.96, anchor: .top)))
                        .id(m.disposicion)
                }
                .frame(width: tam.width, height: tam.height, alignment: .top)
                .clipShape(FormaIsla(radio: m.disposicion == .tarjeta ? 24 : 16))
                .contentShape(FormaIsla(radio: 16))
                .onTapGesture { m.clic() }
            }
            Spacer(minLength: 0)
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .top)
        .animation(resorte, value: m.fase)
        .animation(resorte, value: m.expandida)
        .animation(resorte, value: m.lineas)
        .animation(resorte, value: m.vistaAviso)
        .animation(resorte, value: m.funcionElegida)
        .preferredColorScheme(.dark)
    }

    // MARK: contenido
    @ViewBuilder private var contenido: some View {
        switch m.disposicion {
        case .oculta: EmptyView()
        case .minima: minima
        case .compacta: compacta
        case .tarjeta: tarjeta
        }
    }

    /// Ranvi con su gesto, su mirada y sus saltitos. Un clic sobre él provoca una reacción (como en Coucou).
    private func ranvi(_ d: Disposicion) -> some View {
        RanviVista(gesto: m.gesto, tam: GeometriaPantalla.tamPersonaje(d), mirada: m.mirada, bote: m.bote, tiempoFijo: tiempoFijo, visual: m.visual)
            .contentShape(Rectangle())
            .onTapGesture { m.tocarPersonaje() }
            .accessibilityLabel("Ranvi")
            .accessibilityAddTraits(.isButton)
            .accessibilityAction { m.tocarPersonaje() }      // VoiceOver y acceso por teclado
    }

    private var minima: some View {
        HStack(spacing: 0) {
            if geo.tieneNotch {
                ranvi(.minima).padding(.leading, GeometriaPantalla.margenPersonaje(.minima))
                Spacer(minLength: 0)
            } else {
                Spacer(minLength: 0)
                ranvi(.minima)
                Spacer(minLength: 0)
            }
        }
        .frame(height: geo.tieneNotch ? geo.altoNotch : tam.height)
    }

    private var compacta: some View {
        HStack(spacing: 0) {
            ranvi(.compacta).padding(.leading, GeometriaPantalla.margenPersonaje(.compacta))
            Spacer(minLength: 0)
            Text("\(m.resumen.total)")
                .font(.system(size: 13, weight: .bold, design: .rounded))
                .foregroundColor(Color(hex: 0xFFC25C))
                .padding(.trailing, 16)
        }
        .frame(height: geo.tieneNotch ? geo.altoNotch : tam.height)
    }

    @ViewBuilder private var tarjeta: some View {
        if m.muestraPanel { panelFunciones }
        else if case .nota(let e) = m.fase { tarjetaNota(e) }
        else if case .soltando = m.fase { zonaSoltar }
        else { tarjetaMensaje }
    }

    // MARK: panel de funciones (recuadros, como en Coucou)
    private var panelFunciones: some View {
        let r = m.resumen, f = m.funciones
        let pausa: Bool = { if case .pausa = m.fase { return true }; return false }()
        return VStack(spacing: 0) {
            HStack(spacing: 8) {
                ranvi(.tarjeta).padding(.leading, GeometriaPantalla.margenPersonaje(.tarjeta))
                Text(pausa ? "Vigilancia en pausa" : (r.total == 0 && f.vencidos == 0 ? "Todo en orden" : "Esto es lo que hay"))
                    .font(.system(size: 13, weight: .semibold, design: .rounded)).foregroundColor(.white.opacity(0.85))
                Spacer(minLength: 0)
                BotonIsla(texto: "＋ Nota") { m.alAccion(.notaNueva) }
                    .help("Nota rápida (⌃⌥N)")
                BotonIsla(texto: pausa ? "Reanudar" : "Pausar") { m.alAccion(pausa ? .reanudar : .pausar) }.padding(.trailing, 14)
            }
            .frame(height: geo.banda)
            if let k = m.funcionElegida, let fx = funcionesIsla.first(where: { $0.id == k }) {
                resumenFuncion(fx)
            } else {
                let columnas = Array(repeating: GridItem(.flexible(), spacing: 7), count: 3)
                LazyVGrid(columns: columnas, spacing: 7) {
                    ForEach(funcionesIsla) { fx in
                        Recuadro(titulo: fx.titulo, icono: fx.icono, color: fx.color, valor: fx.cifra.flatMap { $0 > 0 ? "\($0)" : nil },
                                 detalle: fx.detalle) {
                            if fx.id == "organizar", case .asoma = m.fase { m.vistaAviso = true }   // ver a qué carpeta va cada archivo
                            else { m.funcionElegida = fx.id }                                     // primero, su resumen
                        }
                    }
                }
                .padding(.horizontal, 14).padding(.top, 2)
                Spacer(minLength: 8)
            }
        }
    }

    /// Resumen de una función en el notch: solo su nombre y su cifra. «Ver detalle» (o el icono) abre la ventana.
    private func resumenFuncion(_ fx: FuncionIsla) -> some View {
        VStack(spacing: 0) {
            HStack(spacing: 14) {
                Button(action: fx.abrir) {
                    ZStack {
                        RoundedRectangle(cornerRadius: 14, style: .continuous).fill(fx.color.opacity(0.18)).frame(width: 56, height: 56)
                        Image(systemName: fx.icono).font(.system(size: 24, weight: .semibold)).foregroundColor(fx.color)
                    }
                }
                .buttonStyle(.plain)
                .help("Ver detalle en Ranvi")
                .accessibilityLabel("Ver detalle de \(fx.titulo)")
                VStack(alignment: .leading, spacing: 2) {
                    Text(fx.titulo).font(.system(size: 13, weight: .semibold, design: .rounded)).foregroundColor(.white.opacity(0.8))
                    if let c = fx.cifra {
                        HStack(alignment: .firstTextBaseline, spacing: 6) {
                            Text("\(c)").font(.system(size: 30, weight: .bold, design: .rounded)).foregroundColor(fx.color)
                            Text(fx.unidad(c)).font(.system(size: 13, weight: .medium, design: .rounded)).foregroundColor(.white.opacity(0.75))
                                .lineLimit(1)
                        }
                    } else {
                        Text(fx.detalle).font(.system(size: 15, weight: .semibold, design: .rounded)).foregroundColor(fx.color).lineLimit(1)
                    }
                }
                Spacer(minLength: 8)
                BotonIsla(texto: "Ver detalle", estilo: fx.rapidas.isEmpty ? .principal : .suave, accion: fx.abrir)
            }
            .padding(.horizontal, 20)
            .frame(maxHeight: .infinity)
            if !fx.rapidas.isEmpty {
                // Acciones rápidas: se resuelven aquí, sin abrir la ventana (el motor las valida igual que los botones de la ventana)
                VStack(alignment: .leading, spacing: 5) {
                    if !fx.contexto.isEmpty {
                        Text(fx.contexto).font(.system(size: 11.5, weight: .medium, design: .rounded))
                            .foregroundColor(.white.opacity(0.6)).lineLimit(1)
                    }
                    HStack(spacing: 8) {
                        ForEach(fx.rapidas) { r in BotonIsla(texto: r.texto, estilo: r.principal ? .principal : .suave, accion: r.accion) }
                        Spacer(minLength: 0)
                    }
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(.horizontal, 20).padding(.bottom, 4)
                .transition(.opacity.combined(with: .move(edge: .bottom)))
            }
            HStack {
                Button { m.funcionElegida = nil } label: {
                    Label("Funciones", systemImage: "chevron.left")
                        .font(.system(size: 11, weight: .medium, design: .rounded)).foregroundColor(.white.opacity(0.5))
                }
                .buttonStyle(.plain)
                Spacer()
            }
            .padding(.horizontal, 20).padding(.bottom, 12)
        }
    }

    /// Las funciones del panel del notch, con su cifra general y a dónde lleva «Ver detalle».
    private var funcionesIsla: [FuncionIsla] {
        let r = m.resumen, f = m.funciones
        let ir: (String) -> () -> Void = { k in { m.alAccion(.funcion(k)) } }
        let urg = f.urgentes.first
        return [
            FuncionIsla(id: "organizar", titulo: "Organizar", icono: "tray.full.fill", color: Color(hex: 0xFFC25C), cifra: r.total,
                        unidad: { $0 == 1 ? "archivo esperando" : "archivos esperando" },
                        detalle: r.total == 0 ? "todo en orden" : "esperando",
                        abrir: { m.alAccion(r.total > 0 ? .revisar : .funcion("organizar")) },
                        contexto: r.total > 0 ? "Mueve solo lo seguro; se puede deshacer" : "",
                        rapidas: r.total > 0 ? [AccionRapida(texto: "Organizar lo seguro", principal: true) { m.alAccion(.organizar) }] : []),
            FuncionIsla(id: "plazos", titulo: "Plazos", icono: "calendar.badge.clock",
                        color: f.vencidos > 0 ? Color(hex: 0xFF453A) : (f.semana > 0 ? Color(hex: 0xFB923C) : Color(hex: 0x34D399)),
                        cifra: f.vencidos > 0 ? f.vencidos : f.semana,
                        unidad: { c in f.vencidos > 0 ? (c == 1 ? "vencido" : "vencidos") : "para esta semana" },
                        detalle: textoPlazos, abrir: ir("plazos"),
                        contexto: urg.map { "«\($0.titulo)» · \(ResumenFunciones.cuando($0.habiles))" } ?? "",
                        rapidas: urg.map { u in [
                            AccionRapida(texto: "Hecho", principal: true) { m.alAccion(.plazoMarcar(u.id, "hecho")) },
                            AccionRapida(texto: "Ya lo atendí") { m.alAccion(.plazoMarcar(u.id, "atendido")) }] } ?? []),
            FuncionIsla(id: "agenda", titulo: "Agenda", icono: "calendar", color: Color(hex: 0x34D399), cifra: f.agendaPendientes,
                        unidad: { $0 == 1 ? "reunión pendiente hoy" : "reuniones pendientes hoy" },
                        detalle: f.proximaReunion.isEmpty ? (f.agendaTotal > 0 ? "nada más hoy" : "sin reuniones") : f.proximaReunion,
                        abrir: ir("agenda"),
                        contexto: f.agendaProximoId.isEmpty ? "" : f.proximaReunion,
                        rapidas: f.agendaProximoId.isEmpty ? [] : [
                            AccionRapida(texto: "Atendida", principal: true) {
                                m.alAccion(.rapida(ruta: "/api/agenda/marcar",
                                                   cuerpo: ["id": f.agendaProximoId, "inicio": f.agendaProximoInicio, "accion": "atendido"],
                                                   ok: "Reunión marcada como atendida", funcion: "agenda")) },
                            AccionRapida(texto: "＋ Nota") { m.alAccion(.notaNueva) }]),
            FuncionIsla(id: "correos", titulo: "Correos", icono: "envelope.badge.fill",
                        color: f.correosAtrasados > 0 ? Color(hex: 0xFF6B6B) : Color(hex: 0x60A5FA), cifra: f.correosPendientes,
                        unidad: { _ in "por responder" },
                        detalle: f.correosPendientes == 0 ? "al día" : f.correoMasAntiguo, abrir: ir("correos"),
                        contexto: f.correoMasAntiguoId.isEmpty ? "" : "El que más espera: \(f.correoMasAntiguoAsunto)",
                        rapidas: f.correoMasAntiguoId.isEmpty ? [] : [
                            AccionRapida(texto: "Atendida", principal: true) { m.alAccion(.correoMarcar(f.correoMasAntiguoId, "atendido")) },
                            AccionRapida(texto: "No requiere respuesta") { m.alAccion(.correoMarcar(f.correoMasAntiguoId, "no_requiere")) }]),
            FuncionIsla(id: "esperando", titulo: "Esperando", icono: "hourglass",
                        color: f.esperandoLargos > 0 ? Color(hex: 0xFBBF24) : Color(hex: 0x2DD4BF), cifra: f.esperandoPendientes,
                        unidad: { _ in "esperando respuesta" },
                        detalle: f.esperandoPendientes == 0 ? "nadie te debe" : (f.esperandoLargos > 0
                            ? "\(f.esperandoLargos) con \(f.esperandoDiasLargo)+ días" : "respuesta de otros"),
                        abrir: ir("esperando"),
                        contexto: f.esperandoMasAntiguoId.isEmpty ? "" : "Lleva más tiempo: \(f.esperandoMasAntiguoAsunto)",
                        rapidas: f.esperandoMasAntiguoId.isEmpty ? [] : [
                            AccionRapida(texto: "Ya respondió", principal: true) {
                                m.alAccion(.rapida(ruta: "/api/esperando/marcar", cuerpo: ["id": f.esperandoMasAntiguoId, "accion": "respondido"],
                                                   ok: "Marcado como respondido", funcion: "esperando")) },
                            AccionRapida(texto: "Ya no espero") {
                                m.alAccion(.rapida(ruta: "/api/esperando/marcar", cuerpo: ["id": f.esperandoMasAntiguoId, "accion": "no_espero"],
                                                   ok: "Listo: ya no lo esperas", funcion: "esperando")) }]),
            FuncionIsla(id: "buscar", titulo: "Buscar", icono: "magnifyingglass", color: Color(hex: 0x3B9EFF), cifra: nil,
                        detalle: "en Documentos", abrir: ir("buscar"),
                        contexto: "Para buscar por nombre o contenido, abre el detalle",
                        rapidas: [AccionRapida(texto: "Abrir el último documento", principal: true) { m.alAccion(.abrirUltimoDocumento) }]),
            FuncionIsla(id: "recientes", titulo: "Recientes", icono: "clock.arrow.circlepath", color: Color(hex: 0x22D3EE), cifra: nil,
                        detalle: "lo último", abrir: ir("recientes"),
                        rapidas: [AccionRapida(texto: "Abrir el último documento", principal: true) { m.alAccion(.abrirUltimoDocumento) }]),
            FuncionIsla(id: "resumen", titulo: "Resumen", icono: "chart.bar.fill", color: Color(hex: 0xF472B6), cifra: nil,
                        detalle: "tu semana", abrir: ir("resumen"),
                        contexto: "Lo guarda como borrador en Documentos",
                        rapidas: [AccionRapida(texto: "Guardar borrador del informe", principal: true) {
                            m.alAccion(.rapida(ruta: "/api/informe/guardar", cuerpo: ["desplazamiento": 0],
                                               ok: "Borrador del informe guardado", funcion: "resumen")) }]),
            FuncionIsla(id: "soltar", titulo: "Soltar", icono: "arrow.down.doc.fill", color: Color(hex: 0xA78BFA), cifra: nil,
                        detalle: "arrastra aquí", abrir: ir("soltar"),
                        contexto: "Arrastra archivos sobre Ranvi para guardarlos con un clic",
                        rapidas: [AccionRapida(texto: "＋ Nota") { m.alAccion(.notaNueva) }]),
        ]
    }

    private var textoPlazos: String {
        let f = m.funciones
        if f.vencidos > 0 { return f.vencidos == 1 ? "1 vencido" : "\(f.vencidos) vencidos" }
        if f.hayProximo { return "próximo: " + ResumenFunciones.cuando(f.proximoHabiles) }
        return f.revisando ? "revisando documentos…" : "nada pendiente"
    }

    // MARK: nota rápida
    private func tarjetaNota(_ e: EstadoNota) -> some View {
        VStack(spacing: 0) {
            HStack(spacing: 8) {
                ranvi(.tarjeta).padding(.leading, GeometriaPantalla.margenPersonaje(.tarjeta))
                Text("Nota rápida").font(.system(size: 13, weight: .semibold, design: .rounded)).foregroundColor(.white.opacity(0.85))
                Spacer(minLength: 0)
                Text("⌃⌥N").font(.system(size: 11, weight: .medium, design: .rounded)).foregroundColor(.white.opacity(0.35))
                    .padding(.trailing, 16)
            }
            .frame(height: geo.banda)
            VStack(alignment: .leading, spacing: 6) {
                switch e {
                case .escribiendo, .guardando:
                    Group {
                        if tiempoFijo != nil {          // en el programa de prueba no hay campo de texto real
                            Text(m.textoNota.isEmpty ? "Escribe lo que no quieres olvidar…" : m.textoNota)
                                .foregroundColor(.white.opacity(m.textoNota.isEmpty ? 0.4 : 1))
                                .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
                        } else {
                            CampoNota(texto: $m.textoNota, activo: e == .escribiendo,
                                      alGuardar: { m.alAccion(.notaGuardar) }, alCancelar: { m.alAccion(.notaCancelar) })
                        }
                    }
                    .font(.system(size: 13, design: .rounded))
                    .padding(.horizontal, 10).padding(.vertical, 7)
                    .frame(height: 48)
                    .background(RoundedRectangle(cornerRadius: 10, style: .continuous).fill(Color.white.opacity(0.08)))
                    .overlay(RoundedRectangle(cornerRadius: 10, style: .continuous).stroke(Color(hex: 0xFDE047, alpha: 0.45), lineWidth: 1))
                    Text(e == .guardando ? "Guardando…" : "Intro guarda · Esc cancela. Después te digo si es recordatorio, tarea, reunión o correo.")
                        .font(.system(size: 10.5, design: .rounded)).foregroundColor(.white.opacity(0.55)).lineLimit(1)
                    Spacer(minLength: 2)
                    HStack(spacing: 7) {
                        BotonIsla(texto: "Guardar", estilo: .principal) { m.alAccion(.notaGuardar) }
                        BotonIsla(texto: "Cancelar") { m.alAccion(.notaCancelar) }
                    }
                case .guardada(let id, let s):
                    Text("Nota guardada").font(.system(size: 14, weight: .semibold, design: .rounded)).foregroundColor(.white)
                    Text(s.isEmpty ? "Queda en Notas como nota suelta. Desde la ventana puedes convertirla cuando quieras."
                                   : "Ranvi sugiere: \(s). ¿La dejo así?")
                        .font(.system(size: 11.5, design: .rounded)).foregroundColor(.white.opacity(0.75))
                        .lineLimit(3).fixedSize(horizontal: false, vertical: true)
                    Spacer(minLength: 2)
                    HStack(spacing: 7) {
                        if !s.isEmpty { BotonIsla(texto: "Sí, aceptar", estilo: .principal) { m.alAccion(.notaAceptar(id)) } }
                        BotonIsla(texto: "Ver en Notas", estilo: s.isEmpty ? .principal : .suave) { m.alAccion(.notaVer) }
                        BotonIsla(texto: "Otra nota") { m.alAccion(.notaNueva) }
                        BotonIsla(texto: "Listo") { m.alAccion(.cerrar) }
                    }
                case .aceptada(let t):
                    Text("Listo").font(.system(size: 14, weight: .semibold, design: .rounded)).foregroundColor(.white)
                    Text(t).font(.system(size: 11.5, design: .rounded)).foregroundColor(.white.opacity(0.75))
                        .lineLimit(3).fixedSize(horizontal: false, vertical: true)
                    Spacer(minLength: 2)
                    HStack(spacing: 7) {
                        BotonIsla(texto: "Ver en Notas", estilo: .principal) { m.alAccion(.notaVer) }
                        BotonIsla(texto: "Otra nota") { m.alAccion(.notaNueva) }
                        BotonIsla(texto: "Cerrar") { m.alAccion(.cerrar) }
                    }
                case .error(let t):
                    Text("No pude guardar la nota").font(.system(size: 14, weight: .semibold, design: .rounded)).foregroundColor(.white)
                    Text(t).font(.system(size: 11.5, design: .rounded)).foregroundColor(.white.opacity(0.75)).lineLimit(3)
                    Spacer(minLength: 2)
                    HStack(spacing: 7) {
                        BotonIsla(texto: "Reintentar", estilo: .principal) { m.alAccion(.notaNueva) }
                        BotonIsla(texto: "Cerrar") { m.alAccion(.cerrar) }
                    }
                }
            }
            .padding(.horizontal, 20).padding(.top, 2).padding(.bottom, 14)
            .frame(maxWidth: .infinity, alignment: .leading)
        }
    }

    // MARK: zona para soltar
    private var zonaSoltar: some View {
        VStack(spacing: 0) {
            HStack { ranvi(.tarjeta).padding(.leading, GeometriaPantalla.margenPersonaje(.tarjeta)); Spacer() }.frame(height: geo.banda)
            ZStack {
                RoundedRectangle(cornerRadius: 16, style: .continuous)
                    .strokeBorder(Color(hex: 0xA78BFA), style: StrokeStyle(lineWidth: 2, dash: [7, 5]))
                    .background(RoundedRectangle(cornerRadius: 16, style: .continuous).fill(Color(hex: 0xA78BFA, alpha: 0.10)))
                VStack(spacing: 4) {
                    Image(systemName: "arrow.down.doc.fill").font(.system(size: 22)).foregroundColor(Color(hex: 0xA78BFA))
                    Text("Suéltalo aquí").font(.system(size: 14, weight: .semibold, design: .rounded)).foregroundColor(.white)
                    Text("Te digo en qué carpeta de Documentos va; nada se mueve sin tu clic.")
                        .font(.system(size: 11, design: .rounded)).foregroundColor(.white.opacity(0.65))
                }
            }
            .padding(.horizontal, 16).padding(.bottom, 16).padding(.top, 4)
        }
    }

    private var tarjetaMensaje: some View {
        VStack(spacing: 0) {
            HStack {
                ranvi(.tarjeta).padding(.leading, GeometriaPantalla.margenPersonaje(.tarjeta))
                Spacer(minLength: 0)
                if case .asoma = m.fase {} else if m.resumen.total > 0 {
                    Text("\(m.resumen.total)")
                        .font(.system(size: 12, weight: .bold, design: .rounded)).foregroundColor(Color(hex: 0xFFC25C))
                        .padding(.horizontal, 9).padding(.vertical, 3)
                        .background(Capsule().fill(Color(hex: 0xFFC25C, alpha: 0.18))).padding(.trailing, 16)
                }
            }
            .frame(height: geo.banda)
            VStack(alignment: .leading, spacing: 5) {
                Text(titulo).font(.system(size: 14, weight: .semibold, design: .rounded)).foregroundColor(.white)
                    .lineLimit(2).fixedSize(horizontal: false, vertical: true)
                Text(detalle).font(.system(size: 11.5, design: .rounded)).foregroundColor(.white.opacity(0.68))
                    .lineLimit(3).fixedSize(horizontal: false, vertical: true)
                if m.lineas > 0 { listaPropuestas.padding(.top, 4) }
                Spacer(minLength: 4)
                botones
            }
            .padding(.horizontal, 20).padding(.top, 2).padding(.bottom, 14)
            .frame(maxWidth: .infinity, alignment: .leading)
        }
    }

    private var propuestasVisibles: [Propuesta] {
        if case .soltado(let p) = m.fase { return p }
        return m.resumen.propuestas
    }

    /// «archivo → carpeta de Documentos» (las mismas propuestas que la ventana).
    private var listaPropuestas: some View {
        VStack(alignment: .leading, spacing: 0) {
            ForEach(Array(propuestasVisibles.prefix(m.lineas).enumerated()), id: \.offset) { _, p in
                HStack(spacing: 6) {
                    Circle().fill(p.seguro ? Color(hex: 0x34D399) : Color(hex: 0xFFC25C)).frame(width: 6, height: 6)
                    Text(p.nombre).lineLimit(1).truncationMode(.middle).foregroundColor(.white.opacity(0.9))
                    Text("→").foregroundColor(.white.opacity(0.4))
                    Text(p.seguro ? p.destinoCorto : "por revisar").lineLimit(1).truncationMode(.head)
                        .foregroundColor(p.seguro ? Color(hex: 0x8E939C) : Color(hex: 0xFFC25C))
                        .layoutPriority(1)
                }
                .font(.system(size: 11, design: .rounded))
                .frame(height: GeometriaPantalla.altoLinea, alignment: .leading)
            }
        }
    }

    // MARK: textos (en español)
    private var donde: String {
        let r = m.resumen
        switch (r.descargas > 0, r.escritorio > 0) {
        case (true, true): return "\(r.descargas) en Descargas y \(r.escritorio) en el Escritorio"
        case (true, false): return r.total == 1 ? "en Descargas" : "\(r.total) en Descargas"
        case (false, true): return r.total == 1 ? "en el Escritorio" : "\(r.total) en el Escritorio"
        default: return ""
        }
    }

    private var titulo: String {
        let r = m.resumen
        switch m.fase {
        case .pregunta: return "Llevan más de \(horasTexto(r.horasAviso)) h sin decidir"
        case .asoma: return r.total == 1 ? "Hay 1 archivo nuevo" : "Hay \(r.total) archivos esperando"
        case .trabajando: return "Organizando…"
        case .listo(let mov, _, _): return mov == 1 ? "Listo: 1 archivo organizado" : "Listo: \(mov) archivos organizados"
        case .sinPermiso: return "Necesito tu permiso"
        case .error: return "No pude organizar"
        case .reposo: return r.total == 0 ? "Todo en orden" : (r.total == 1 ? "1 archivo esperando" : "\(r.total) archivos esperando")
        case .pausa: return "Vigilancia en pausa"
        case .saluda: return "¡Hola! Soy \(r.personaje)"
        case .oculta: return ""
        case .soltando: return "Suéltalo aquí"
        case .soltado(let p):
            return p.count == 1 ? "¿Guardo «\(p[0].nombre)»?" : "¿Guardo estos \(p.count) archivos?"
        case .aviso(let t, _, _): return t
        case .nota: return ""
        }
    }

    private var detalle: String {
        let r = m.resumen
        switch m.fase {
        case .pregunta:
            return "\(donde.prefix(1).uppercased() + donde.dropFirst()). ¿Los guardo en sus carpetas de Documentos? Solo muevo lo que tiene carpeta clara, no borro nada y puedes deshacerlo."
        case .asoma:
            let seguros = r.propuestas.filter { $0.seguro }.count
            let lugar = donde.prefix(1).uppercased() + donde.dropFirst()
            if seguros == 0 { return "\(lugar). No reconozco su carpeta: abre la ventana de Ranvi para elegirla." }
            let cuantos = (r.total == 1 || seguros >= r.total) ? "" : " (\(seguros) de \(r.total))"
            return "\(lugar). Sé en qué carpeta de Documentos va\(cuantos). Nada se mueve sin tu permiso."
        case .trabajando: return "Un momento, estoy guardando cada archivo en su carpeta."
        case .listo(_, let rev, _): return rev > 0 ? "\(rev) necesitan que los revises tú." : "Todo quedó en su sitio. Si algo no te gusta, puedes deshacerlo."
        case .sinPermiso(let c): return "macOS no me deja ver \(nombreCarpeta(c)). Actívame en Ajustes del Sistema → Privacidad y seguridad → Archivos y carpetas."
        case .error(let e): return e
        case .reposo:
            return r.total == 0
                ? "Vigilo Descargas y el Escritorio. Si se acumulan archivos te aviso, y no muevo nada sin tu permiso."
                : "\(donde.prefix(1).uppercased() + donde.dropFirst()). Puedo guardarlos ya en su carpeta o, pasadas \(horasTexto(r.horasAviso)) h sin decidir, te pediré permiso."
        case .pausa: return "No miraré Descargas ni el Escritorio hasta que me reanudes."
        case .saluda:
            return r.total > 0
                ? "Vigilo Descargas y el Escritorio. Ahora hay \(r.total) archivo\(r.total == 1 ? "" : "s") esperando; te aviso si se acumulan."
                : "Vigilo Descargas y el Escritorio y te aviso si se acumulan archivos. No muevo nada sin tu permiso."
        case .oculta: return ""
        case .soltando: return ""
        case .soltado(let p):
            let seguros = p.filter { $0.seguro }.count
            if seguros == 0 { return "No reconozco su carpeta. Elígela tú en la ventana de Ranvi." }
            return seguros == p.count ? "Sé dónde va. Se puede deshacer." : "Sé dónde van \(seguros) de \(p.count); el resto lo eliges tú."
        case .aviso(_, let d, _): return d
        case .nota: return ""
        }
    }

    @ViewBuilder private var botones: some View {
        HStack(spacing: 7) {
            switch m.fase {
            case .pregunta:
                BotonIsla(texto: "Sí, organizar", estilo: .principal) { m.alAccion(.organizar) }
                BotonIsla(texto: "Revisar") { m.alAccion(.revisar) }
                BotonIsla(texto: "Más tarde") { m.alAccion(.masTarde) }
                BotonIsla(texto: "Dejar aquí") { m.alAccion(.dejarAqui) }
            case .asoma:
                BotonIsla(texto: "Organizar ahora", estilo: .principal) { m.alAccion(.organizar) }
                BotonIsla(texto: "Revisar") { m.alAccion(.revisar) }
                BotonIsla(texto: "Dejar aquí") { m.alAccion(.dejarAqui) }
            case .listo(_, _, let lote):
                if let l = lote { BotonIsla(texto: "Deshacer", estilo: .principal) { m.alAccion(.deshacer(l)) } }
                BotonIsla(texto: "Ver") { m.alAccion(.revisar) }
                BotonIsla(texto: "Cerrar") { m.alAccion(.cerrar) }
            case .sinPermiso:
                BotonIsla(texto: "Abrir Ajustes", estilo: .principal) { m.alAccion(.abrirAjustes) }
                BotonIsla(texto: "Más tarde") { m.alAccion(.masTarde) }
            case .error:
                BotonIsla(texto: "Abrir la app", estilo: .principal) { m.alAccion(.revisar) }
                BotonIsla(texto: "Cerrar") { m.alAccion(.cerrar) }
            case .reposo:
                if m.resumen.propuestas.contains(where: { $0.seguro }) {
                    BotonIsla(texto: "Organizar ahora", estilo: .principal) { m.alAccion(.organizar) }
                    BotonIsla(texto: "Revisar") { m.alAccion(.revisar) }
                } else {
                    BotonIsla(texto: "Abrir Ranvi", estilo: .principal) { m.alAccion(.abrir) }
                }
                BotonIsla(texto: "Pausar") { m.alAccion(.pausar) }
            case .pausa:
                BotonIsla(texto: "Reanudar", estilo: .principal) { m.alAccion(.reanudar) }
                BotonIsla(texto: "Abrir") { m.alAccion(.abrir) }
            case .saluda:
                BotonIsla(texto: "Abrir Ranvi", estilo: .principal) { m.alAccion(.abrir) }
                BotonIsla(texto: "Entendido") { m.alAccion(.cerrar) }
            case .soltado(let p):
                if p.contains(where: { $0.seguro }) {
                    BotonIsla(texto: "Guardar", estilo: .principal) { m.alAccion(.guardarSoltados) }
                    BotonIsla(texto: "Elegir carpeta") { m.alAccion(.funcion("soltar")) }
                } else {
                    BotonIsla(texto: "Elegir carpeta", estilo: .principal) { m.alAccion(.funcion("soltar")) }
                }
                BotonIsla(texto: "Cancelar") { m.alAccion(.cerrar) }
            case .aviso(_, _, let f) where f.hasPrefix("inicio"):     // saludo de «Mi día»
                BotonIsla(texto: "Ver mi día", estilo: .principal) { m.alAccion(.funcion("inicio")) }
                if f == "inicio|semana" { BotonIsla(texto: "Ver mi semana") { m.alAccion(.funcion("resumen")) } }
                BotonIsla(texto: "Más tarde") { m.alAccion(.miDiaLuego) }
            case .aviso(_, _, let f) where f.hasPrefix("aprobar|"):   // entrega del equipo lista para aprobar
                let id = String(f.dropFirst("aprobar|".count))
                BotonIsla(texto: "Aprobar", estilo: .principal) { m.alAccion(.agenticaAprobar(id)) }
                BotonIsla(texto: "Devolver…") { m.alAccion(.agenticaDevolver(id)) }
                if !m.entregableAviso.isEmpty { BotonIsla(texto: "Ver entregable") { m.alAccion(.abrirEnlace(m.entregableAviso)) } }
                BotonIsla(texto: "Luego") { m.alAccion(.cerrar) }
            case .aviso(_, _, let f) where f.hasPrefix("aprobarSi|"):
                let id = String(f.dropFirst("aprobarSi|".count))
                BotonIsla(texto: "Sí, aprobar", estilo: .principal) { m.alAccion(.agenticaAprobarSi(id)) }
                BotonIsla(texto: "Cancelar") { m.alAccion(.cerrar) }
            case .aviso(_, _, let f) where f.hasPrefix("auto|"):      // organizado solo por una regla autorizada
                BotonIsla(texto: "Deshacer", estilo: .principal) { m.alAccion(.deshacer(String(f.dropFirst("auto|".count)))) }
                BotonIsla(texto: "Ver tandas") { m.alAccion(.funcion("organizar")) }
            case .aviso(_, _, let f) where f.hasPrefix("cierre|"):    // cierre del día
                if (Int(f.dropFirst("cierre|".count)) ?? 0) > 0 { BotonIsla(texto: "Pasar recordatorios a mañana", estilo: .principal) { m.alAccion(.cierrePosponer) } }
                BotonIsla(texto: "Ver mi día", estilo: (Int(f.dropFirst("cierre|".count)) ?? 0) > 0 ? .suave : .principal) { m.alAccion(.funcion("inicio")) }
            case .aviso(_, _, let f) where f.hasPrefix("plazo|"):     // plazo urgente: se resuelve aquí
                let id = String(f.dropFirst("plazo|".count))
                BotonIsla(texto: "Hecho", estilo: .principal) { m.alAccion(.plazoMarcar(id, "hecho")) }
                BotonIsla(texto: "Ya lo atendí") { m.alAccion(.plazoMarcar(id, "atendido")) }
                BotonIsla(texto: "Ver plazos") { m.alAccion(.funcion("plazos")) }
            case .aviso(_, _, let f) where f.hasPrefix("correo|"):    // correo atrasado: se resuelve aquí
                let id = String(f.dropFirst("correo|".count))
                BotonIsla(texto: "Atendida", estilo: .principal) { m.alAccion(.correoMarcar(id, "atendido")) }
                BotonIsla(texto: "No requiere respuesta") { m.alAccion(.correoMarcar(id, "no_requiere")) }
                BotonIsla(texto: "Ver correos") { m.alAccion(.funcion("correos")) }
            case .aviso(_, _, let f):
                BotonIsla(texto: f == "plazos" ? "Ver plazos" : f == "agenda" ? "Ver agenda" : f == "resumen" ? "Ver resumen" : f == "correos" ? "Ver correos" : f == "limpieza" ? "Ver limpieza" : f == "equipo" ? "Ver equipo" : "Ver",
                          estilo: .principal) { m.alAccion(.funcion(f)) }
                BotonIsla(texto: "Entendido") { m.alAccion(.cerrar) }
            case .trabajando, .oculta, .soltando, .nota:
                EmptyView()
            }
        }
    }
}

/// Una función del panel del notch. `cifra` es su número general (nil si no tiene, como Buscar); `abrir` lleva a la ventana.
struct FuncionIsla: Identifiable {
    var id: String
    var titulo: String
    var icono: String
    var color: Color
    var cifra: Int?
    var unidad: (Int) -> String = { _ in "" }
    var detalle: String
    var abrir: () -> Void
    var contexto: String = ""              // a qué cosa se aplica la acción rápida («Informe PROG» · mañana)
    var rapidas: [AccionRapida] = []       // acciones que se resuelven en el notch, sin abrir la ventana
}

struct AccionRapida: Identifiable {
    var id: String { texto }
    var texto: String
    var principal = false
    var accion: () -> Void
}

/// Un recuadro del panel de funciones: icono, nombre, cifra y una línea de estado.
struct Recuadro: View {
    var titulo: String
    var icono: String
    var color: Color
    var valor: String?
    var detalle: String
    var accion: () -> Void
    @State private var encima = false

    var body: some View {
        Button(action: accion) {
            VStack(alignment: .leading, spacing: 3) {
                HStack(spacing: 6) {
                    ZStack {
                        RoundedRectangle(cornerRadius: 7, style: .continuous).fill(color.opacity(0.18)).frame(width: 24, height: 24)
                        Image(systemName: icono).font(.system(size: 11.5, weight: .semibold)).foregroundColor(color)
                    }
                    Spacer(minLength: 0)
                    if let v = valor {
                        Text(v).font(.system(size: 13, weight: .bold, design: .rounded)).foregroundColor(color)
                    }
                }
                Text(titulo).font(.system(size: 11.5, weight: .semibold, design: .rounded)).foregroundColor(.white).lineLimit(1)
                Text(detalle).font(.system(size: 10, design: .rounded)).foregroundColor(.white.opacity(0.55)).lineLimit(1)
            }
            .padding(.horizontal, 9).padding(.vertical, 7)
            .frame(maxWidth: .infinity, minHeight: 62, maxHeight: 62, alignment: .topLeading)
            .background(RoundedRectangle(cornerRadius: 12, style: .continuous).fill(Color.white.opacity(encima ? 0.11 : 0.06)))
            .overlay(RoundedRectangle(cornerRadius: 12, style: .continuous).stroke(Color.white.opacity(0.07), lineWidth: 1))
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .onHover { encima = $0 }
        .accessibilityLabel("\(titulo): \(valor.map { "\($0), " } ?? "")\(detalle)")
    }
}

/// El campo de la nota rápida. Es un NSTextField (no un TextField de SwiftUI) para tomar el foco en cuanto el panel
/// del notch recibe el teclado: Intro guarda y Esc cancela. Escribe en varias líneas si la nota es larga.
struct CampoNota: NSViewRepresentable {
    @Binding var texto: String
    var activo: Bool
    var alGuardar: () -> Void
    var alCancelar: () -> Void

    final class Campo: NSTextField {
        var observador: NSObjectProtocol?
        override func viewDidMoveToWindow() {
            super.viewDidMoveToWindow()
            if let o = observador { NotificationCenter.default.removeObserver(o); observador = nil }
            guard let w = window else { return }
            observador = NotificationCenter.default.addObserver(forName: NSWindow.didBecomeKeyNotification, object: w,
                                                                queue: .main) { [weak self] _ in self?.enfocar() }
            if w.isKeyWindow { DispatchQueue.main.async { [weak self] in self?.enfocar() } }
        }
        func enfocar() {
            guard isEditable, let w = window, w.isKeyWindow, w.firstResponder !== currentEditor() else { return }
            w.makeFirstResponder(self)
            currentEditor()?.selectedRange = NSRange(location: stringValue.utf16.count, length: 0)
        }
        deinit { if let o = observador { NotificationCenter.default.removeObserver(o) } }
    }

    final class Coordinador: NSObject, NSTextFieldDelegate {
        var padre: CampoNota
        init(_ p: CampoNota) { padre = p }
        func controlTextDidChange(_ n: Notification) {
            if let c = n.object as? NSTextField { padre.texto = c.stringValue }
        }
        func control(_ control: NSControl, textView: NSTextView, doCommandBy sel: Selector) -> Bool {
            switch sel {
            case #selector(NSResponder.insertNewline(_:)): padre.texto = control.stringValue; padre.alGuardar(); return true
            case #selector(NSResponder.cancelOperation(_:)): padre.alCancelar(); return true
            case #selector(NSResponder.insertLineBreak(_:)), #selector(NSResponder.insertNewlineIgnoringFieldEditor(_:)):
                textView.insertText("\n", replacementRange: textView.selectedRange()); return true     // ⌥Intro: otra línea
            default: return false
            }
        }
    }

    func makeCoordinator() -> Coordinador { Coordinador(self) }

    func makeNSView(context: Context) -> Campo {
        let c = Campo()
        c.isBordered = false
        c.drawsBackground = false
        c.focusRingType = .none
        c.textColor = .white
        c.font = .systemFont(ofSize: 13)
        c.usesSingleLineMode = false
        c.cell?.wraps = true
        c.cell?.isScrollable = false
        c.lineBreakMode = .byWordWrapping
        c.maximumNumberOfLines = 0
        c.placeholderAttributedString = NSAttributedString(string: "Escribe lo que no quieres olvidar…",
            attributes: [.foregroundColor: NSColor.white.withAlphaComponent(0.4), .font: NSFont.systemFont(ofSize: 13)])
        c.delegate = context.coordinator
        c.setAccessibilityLabel("Nota rápida")
        return c
    }

    func updateNSView(_ c: Campo, context: Context) {
        context.coordinator.padre = self
        if c.stringValue != texto { c.stringValue = texto }
        c.isEditable = activo
        if activo { DispatchQueue.main.async { c.enfocar() } }
    }
}
