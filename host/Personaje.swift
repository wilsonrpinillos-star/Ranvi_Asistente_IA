// Ranvi: el personaje de la marca Ranvi Lab y la cara de Ranvi_Asistente_IA. Cabeza calva con pelo gris punteado a los lados,
// gafas redondas, barba negra con brillo y una sonrisa abierta. Se dibuja con código (sin imágenes) para poder animarlo:
// parpadea, mira hacia el ratón y cambia de gesto (como el personaje de Coucou).
import SwiftUI

extension Color {
    init(hex: UInt32, alpha: Double = 1) {
        self.init(.sRGB, red: Double((hex >> 16) & 0xFF) / 255, green: Double((hex >> 8) & 0xFF) / 255,
                  blue: Double(hex & 0xFF) / 255, opacity: alpha)
    }
}

enum GestoRanvi: CaseIterable {
    case normal, feliz, sorpresa, amor, guino, durmiendo, pensando, mareado, orgulloso, molesto

    /// Gestos con partículas o movimiento continuo (corazones, estrellas, zetas…): solo ellos usan el reloj de animación.
    var animado: Bool {
        switch self {
        case .amor, .mareado, .orgulloso, .durmiendo, .pensando, .feliz: return true
        default: return false
        }
    }
}

struct RanviVista: View {
    var gesto: GestoRanvi = .normal
    var tam: CGFloat = 32
    /// Hacia dónde mira (-1…1 en cada eje; y positiva = abajo).
    var mirada: CGPoint = .zero
    /// Cambia cada vez que reacciona: da un saltito.
    var bote: Int = 0
    var fps: Double = 24
    var tiempoFijo: Double? = nil          // para capturas estáticas (sin animación)
    /// Qué cara se dibuja (Ajustes → Personalizar a Ranvi).
    var visual: PersonajeVisual = .clasico

    @State private var ojosCerrados = false
    @State private var pulso = false

    var body: some View {
        Group {
            if let t = tiempoFijo ?? (ProcessInfo.processInfo.environment["RANVI_SIN_ANIMACION"] == "1" ? 1.0 : nil) {
                lienzo(t, false)
            } else if gesto.animado {
                TimelineView(.periodic(from: Date(timeIntervalSinceReferenceDate: 0), by: 1.0 / fps)) { ctx in
                    lienzo(ctx.date.timeIntervalSinceReferenceDate, false)
                }
            } else {
                // en reposo se dibuja una vez y solo se redibuja al parpadear o al mover los ojos (casi no gasta CPU)
                lienzo(1.0, ojosCerrados)
                    .onReceive(Timer.publish(every: 3.7, on: .main, in: .common).autoconnect()) { _ in parpadear() }
            }
        }
        .frame(width: tam, height: tam)
        .scaleEffect(pulso ? 1.18 : 1, anchor: .bottom)
        .animation(.interpolatingSpring(stiffness: 320, damping: 11), value: pulso)
        .onChange(of: bote) { _ in
            pulso = true
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.14) { pulso = false }
        }
    }

    private func parpadear() {
        guard gesto == .normal || gesto == .sorpresa || gesto == .molesto else { return }
        ojosCerrados = true
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.13) { ojosCerrados = false }
    }

    private func lienzo(_ t: Double, _ cerrar: Bool) -> some View {
        Canvas { g, size in
            if visual == .lab { RanviLab.dibujar(&g, size, gesto: gesto, mirada: mirada, t: t, cerrar: cerrar) }
            else { Ranvi.dibujar(&g, size, gesto: gesto, mirada: mirada, t: t, cerrar: cerrar) }
        }
    }
}

/// Las formas del Ranvi oficial (vectorizadas de la imagen de la marca), listas para dibujar a cualquier tamaño.
enum RanviForma {
    static func lazos(_ txt: String) -> [[CGPoint]] {
        txt.split(separator: "|").map { l in
            l.split(separator: " ").compactMap { par -> CGPoint? in
                let v = par.split(separator: ",").compactMap { Double($0) }
                return v.count == 2 ? CGPoint(x: v[0], y: v[1]) : nil
            }
        }
    }
    /// Curvas suaves que pasan por los puntos medios (así el trazo no se ve poligonal ni a 700 px).
    static func camino(_ txt: String) -> Path {
        var p = Path()
        for l in lazos(txt) where l.count > 2 {
            func medio(_ a: CGPoint, _ b: CGPoint) -> CGPoint { CGPoint(x: (a.x + b.x) / 2, y: (a.y + b.y) / 2) }
            p.move(to: medio(l[l.count - 1], l[0]))
            for i in 0..<l.count { p.addQuadCurve(to: medio(l[i], l[(i + 1) % l.count]), control: l[i]) }
            p.closeSubpath()
        }
        return p
    }
    static let silueta = camino(RanviTrazos.silueta)
    static let tinta = camino(RanviTrazos.tinta)
    static let pelo = camino(RanviTrazos.pelo)
    static let bocaLinea = camino(RanviTrazos.bocaLinea)
    static let bocaHueco = camino(RanviTrazos.bocaHueco)
    static let cejas = RanviTrazos.cejas.map { camino($0) }
    static let puntos: [(CGPoint, CGFloat)] = RanviTrazos.puntos.split(separator: " ").compactMap { t in
        let v = t.split(separator: ",").compactMap { Double($0) }
        return v.count == 3 ? (CGPoint(x: v[0], y: v[1]), CGFloat(v[2])) : nil
    }
}

/// El dibujo en sí (separado de la vista para poder reutilizarlo en el icono y en las pruebas).
/// La cara, las gafas, la nariz y la barba son los trazos de la imagen oficial; solo se animan ojos, cejas y boca.
enum Ranvi {
    static let tinta = Color(hex: 0x0B0B0B)
    static let piel = Color.white
    static let canas = Color(hex: 0xD6D6D6)
    static let rojo = Color(hex: 0xFF4D6D)
    static let contorno = Color(hex: 0xEDEAE4)

    static func dibujar(_ g: inout GraphicsContext, _ size: CGSize, gesto: GestoRanvi, mirada: CGPoint, t: Double, cerrar: Bool) {
        let lado = min(size.width, size.height)
        let s = lado * 0.96
        let ox = (size.width - s) / 2, oy = (size.height - s) / 2
        func P(_ x: CGFloat, _ y: CGFloat) -> CGPoint { CGPoint(x: ox + x * s, y: oy + y * s) }
        let escala = CGAffineTransform(a: s, b: 0, c: 0, d: s, tx: ox, ty: oy)
        func E(_ p: Path) -> Path { p.applying(escala) }
        let lw = max(1.0, RanviTrazos.grosor * s)

        var g2 = g
        let centro = P(0.5, 0.55)
        let giro: Double = gesto == .mareado ? sin(t * 7) * 0.14 : 0
        let resp: CGFloat = gesto == .durmiendo ? CGFloat(sin(t * 1.6)) * s * 0.012 : 0
        g2.translateBy(x: centro.x, y: centro.y + resp)
        g2.rotate(by: .radians(giro))
        g2.translateBy(x: -centro.x, y: -centro.y)

        let silueta = E(RanviForma.silueta)
        // borde claro de pegatina: sobre la isla negra la barba no se pierde con el fondo
        g2.stroke(silueta, with: .color(contorno), style: StrokeStyle(lineWidth: lw * 2.2, lineJoin: .round))
        g2.fill(silueta, with: .color(piel))

        // pelo gris punteado (como en la imagen oficial)
        g2.drawLayer { l in
            l.clip(to: silueta)
            let pelo = E(RanviForma.pelo)
            l.fill(pelo, with: .color(s >= 60 ? canas : Color(hex: 0xC8C8C8)))
            if s >= 60 {
                for (c, r) in RanviForma.puntos {
                    let q = P(c.x, c.y), rr = max(0.55, r * s)
                    l.fill(Path(ellipseIn: CGRect(x: q.x - rr, y: q.y - rr, width: rr * 2, height: rr * 2)), with: .color(Color(hex: 0x2A2A2A)))
                }
            }
        }

        // contorno, oreja, gafas, nariz y barba con su brillo: trazos oficiales
        g2.fill(E(RanviForma.tinta), with: .color(tinta), style: FillStyle(eoFill: true))

        boca(&g2, E, P, s, lw, gesto, t)
        cejas(&g2, E, s, gesto)
        ojos(&g2, P, s, lw, gesto, mirada, t, cerrar)

        extras(&g, P, s, gesto, t)
    }

    // MARK: cejas (las oficiales; se alzan o se fruncen)
    private static func cejas(_ g: inout GraphicsContext, _ E: (Path) -> Path, _ s: CGFloat, _ gesto: GestoRanvi) {
        let alza: CGFloat = gesto == .sorpresa ? -0.032 : (gesto == .feliz || gesto == .amor || gesto == .orgulloso ? -0.012 : 0)
        for (i, c) in RanviForma.cejas.enumerated() {
            let ce = RanviTrazos.cejasCentro[i]
            var tr = CGAffineTransform(translationX: ce.x, y: ce.y + alza)
            if gesto == .molesto { tr = tr.rotated(by: i == 0 ? 0.28 : -0.28) }
            if gesto == .pensando && i == 1 { tr = tr.translatedBy(x: 0, y: -0.02) }
            tr = tr.translatedBy(x: -ce.x, y: -ce.y)
            g.fill(E(c.applying(tr)), with: .color(tinta))
        }
    }

    // MARK: ojos (pupilas ovaladas como en la imagen oficial)
    private static func ojos(_ g: inout GraphicsContext, _ P: (CGFloat, CGFloat) -> CGPoint, _ s: CGFloat, _ lw: CGFloat,
                             _ gesto: GestoRanvi, _ mirada: CGPoint, _ t: Double, _ cerrar: Bool) {
        var mx = max(-1, min(1, mirada.x)), my = max(-1, min(1, mirada.y))
        if gesto == .pensando { mx = 0.6; my = -0.9 }
        let desp: CGFloat = 0.017
        let estilo = StrokeStyle(lineWidth: lw * 0.95, lineCap: .round, lineJoin: .round)
        for (i, pr) in RanviTrazos.pupilas.enumerated() {
            let c = P(pr.midX + mx * desp, pr.midY + my * desp)
            let rx = pr.width / 2 * s, ry = pr.height / 2 * s
            let w = rx * 1.9     // media anchura de los ojos cerrados
            let cerrado = cerrar && (gesto == .normal || gesto == .sorpresa || gesto == .molesto)
            switch gesto {
            case .feliz, .orgulloso:
                var p = Path()
                p.move(to: CGPoint(x: c.x - w, y: c.y + ry * 0.35))
                p.addQuadCurve(to: CGPoint(x: c.x + w, y: c.y + ry * 0.35), control: CGPoint(x: c.x, y: c.y - ry * 1.3))
                g.stroke(p, with: .color(tinta), style: estilo)
            case .guino where i == 1, .durmiendo:
                var p = Path()
                p.move(to: CGPoint(x: c.x - w, y: c.y))
                p.addQuadCurve(to: CGPoint(x: c.x + w, y: c.y), control: CGPoint(x: c.x, y: c.y + ry * 1.1))
                g.stroke(p, with: .color(tinta), style: estilo)
            case .amor:
                let latido = 1 + CGFloat(sin(t * 9)) * 0.12
                g.fill(corazon(c, s * 0.042 * latido), with: .color(rojo))
            case .mareado:
                var p = Path()
                let vueltas = 2.2, giro = t * 6 * (i == 0 ? 1 : -1)
                for k in 0...40 {
                    let a = Double(k) / 40 * vueltas * 2 * .pi + giro
                    let rr = ry * 1.25 * CGFloat(k) / 40
                    let q = CGPoint(x: c.x + rr * CGFloat(cos(a)), y: c.y + rr * CGFloat(sin(a)))
                    if k == 0 { p.move(to: q) } else { p.addLine(to: q) }
                }
                g.stroke(p, with: .color(tinta), style: StrokeStyle(lineWidth: lw * 0.6, lineCap: .round))
            default:
                if cerrado {
                    var p = Path()
                    p.move(to: CGPoint(x: c.x - w * 0.85, y: c.y)); p.addLine(to: CGPoint(x: c.x + w * 0.85, y: c.y))
                    g.stroke(p, with: .color(tinta), style: estilo)
                } else {
                    let k: CGFloat = gesto == .sorpresa ? 1.22 : 1
                    g.fill(Path(ellipseIn: CGRect(x: c.x - rx * k, y: c.y - ry * k, width: rx * 2 * k, height: ry * 2 * k)), with: .color(tinta))
                    if gesto == .molesto {      // párpado caído
                        var p = Path()
                        p.move(to: CGPoint(x: c.x - w, y: c.y - ry * 0.45)); p.addLine(to: CGPoint(x: c.x + w, y: c.y - ry * 0.45))
                        g.stroke(p, with: .color(tinta), style: StrokeStyle(lineWidth: lw * 1.1, lineCap: .round))
                    }
                }
            }
        }
    }

    // MARK: boca (la oficial; para otros gestos se cierra el hueco y se dibuja otra)
    private static func boca(_ g: inout GraphicsContext, _ E: (Path) -> Path, _ P: (CGFloat, CGFloat) -> CGPoint, _ s: CGFloat,
                             _ lw: CGFloat, _ gesto: GestoRanvi, _ t: Double) {
        let bc = RanviTrazos.bocaCentro
        let blanca = GraphicsContext.Shading.color(.white)
        switch gesto {
        case .normal, .guino:
            g.fill(E(RanviForma.bocaLinea), with: .color(tinta))
            return
        default: break
        }
        // tapar la boca oficial con barba
        let hueco = E(RanviForma.bocaHueco)
        g.fill(hueco, with: .color(tinta))
        g.stroke(hueco, with: .color(tinta), lineWidth: max(1, lw * 0.25))
        switch gesto {
        case .feliz, .orgulloso, .amor:
            // la misma sonrisa oficial, un poco más abierta
            let tr = CGAffineTransform(translationX: bc.x, y: bc.y - 0.01).scaledBy(x: 1.06, y: 1.22).translatedBy(x: -bc.x, y: -bc.y)
            g.fill(E(RanviForma.bocaHueco.applying(tr)), with: blanca)
            g.fill(E(RanviForma.bocaLinea.applying(tr)), with: .color(tinta))
        case .sorpresa:
            let c = P(bc.x - 0.01, bc.y)
            g.fill(Path(ellipseIn: CGRect(x: c.x - s * 0.04, y: c.y - s * 0.05, width: s * 0.08, height: s * 0.10)), with: blanca)
        case .molesto, .pensando:
            var p = Path()
            p.move(to: P(bc.x - 0.07, bc.y + 0.005))
            p.addQuadCurve(to: P(bc.x + 0.07, bc.y - 0.005), control: P(bc.x, bc.y + (gesto == .molesto ? -0.025 : 0.02)))
            g.stroke(p, with: blanca, style: StrokeStyle(lineWidth: lw * 1.1, lineCap: .round))
        case .durmiendo:
            let a = CGFloat(0.5 + 0.5 * sin(t * 1.6)), c = P(bc.x - 0.01, bc.y)
            let h = s * (0.03 + 0.025 * a)
            g.fill(Path(ellipseIn: CGRect(x: c.x - s * 0.028, y: c.y - h / 2, width: s * 0.056, height: h)), with: blanca)
        case .mareado:
            var p = Path()
            p.move(to: P(bc.x - 0.09, bc.y))
            for k in 1...4 {
                p.addQuadCurve(to: P(bc.x - 0.09 + 0.045 * CGFloat(k), bc.y), control: P(bc.x - 0.1125 + 0.045 * CGFloat(k), k % 2 == 0 ? bc.y + 0.025 : bc.y - 0.025))
            }
            g.stroke(p, with: blanca, style: StrokeStyle(lineWidth: lw, lineCap: .round))
        default: break
        }
    }

    // MARK: detalles
    private static func extras(_ g: inout GraphicsContext, _ P: (CGFloat, CGFloat) -> CGPoint, _ s: CGFloat, _ gesto: GestoRanvi, _ t: Double) {
        switch gesto {
        case .sorpresa:
            let c = P(0.90, 0.13), rr = s * 0.11
            g.fill(Path(ellipseIn: CGRect(x: c.x - rr, y: c.y - rr, width: rr * 2, height: rr * 2)), with: .color(Color(hex: 0xFB923C)))
            g.draw(g.resolve(Text("!").font(.system(size: s * 0.18, weight: .black, design: .rounded)).foregroundColor(.white)), at: c)
        case .amor:
            for k in 0..<3 {
                let fase = (t * 0.7 + Double(k) / 3).truncatingRemainder(dividingBy: 1)
                let c = P(0.87 + CGFloat(sin(fase * 6 + Double(k))) * 0.04, 0.30 - CGFloat(fase) * 0.28)
                var h = g
                h.opacity = 1 - fase
                h.fill(corazon(c, s * (0.045 + 0.03 * CGFloat(k % 2))), with: .color(rojo))
            }
        case .durmiendo:
            for k in 0..<2 {
                let fase = (t * 0.45 + Double(k) * 0.5).truncatingRemainder(dividingBy: 1)
                var h = g
                h.opacity = 1 - fase
                h.draw(h.resolve(Text("z").font(.system(size: s * (0.15 + 0.06 * CGFloat(fase)), weight: .bold, design: .rounded))
                    .foregroundColor(Color(hex: 0x9CB3FF))), at: P(0.85 + CGFloat(fase) * 0.08, 0.20 - CGFloat(fase) * 0.16))
            }
        case .mareado:
            for k in 0..<3 {
                let a = t * 3 + Double(k) * 2.094
                g.fill(estrella(P(0.50 + CGFloat(cos(a)) * 0.30, 0.05 + CGFloat(sin(a)) * 0.06), s * 0.05), with: .color(Color(hex: 0xFFD166)))
            }
        case .pensando:
            for k in 0..<3 {
                let on = Int(t * 3) % 4 > k
                let c = P(0.82 + CGFloat(k) * 0.07, 0.10)
                g.fill(Path(ellipseIn: CGRect(x: c.x - s * 0.023, y: c.y - s * 0.023, width: s * 0.046, height: s * 0.046)),
                       with: .color(.white.opacity(on ? 0.95 : 0.3)))
            }
        case .orgulloso, .feliz:
            let n = gesto == .orgulloso ? 3 : 2
            let pos: [(CGFloat, CGFloat)] = [(0.12, 0.12), (0.92, 0.30), (0.88, 0.05)]
            for k in 0..<n {
                let brilla = CGFloat(0.6 + 0.4 * sin(t * 5 + Double(k) * 1.7))
                g.fill(estrella(P(pos[k].0, pos[k].1), s * 0.055 * brilla), with: .color(Color(hex: 0xFFD166)))
            }
        case .molesto:
            var p = Path()
            let c = P(0.88, 0.12), a = s * 0.05
            for (dx, dy) in [(-1.0, -1.0), (1.0, -1.0), (-1.0, 1.0), (1.0, 1.0)] as [(CGFloat, CGFloat)] {
                p.move(to: CGPoint(x: c.x + dx * a * 0.35, y: c.y + dy * a))
                p.addQuadCurve(to: CGPoint(x: c.x + dx * a, y: c.y + dy * a * 0.35), control: CGPoint(x: c.x + dx * a * 0.4, y: c.y + dy * a * 0.4))
            }
            g.stroke(p, with: .color(Color(hex: 0xFF453A)), style: StrokeStyle(lineWidth: max(1, s * 0.028), lineCap: .round))
        default: break
        }
    }

    static func corazon(_ c: CGPoint, _ r: CGFloat) -> Path {
        var p = Path()
        p.move(to: CGPoint(x: c.x, y: c.y + r))
        p.addCurve(to: CGPoint(x: c.x - r, y: c.y - r * 0.25), control1: CGPoint(x: c.x - r * 0.4, y: c.y + r * 0.6), control2: CGPoint(x: c.x - r, y: c.y + r * 0.2))
        p.addArc(center: CGPoint(x: c.x - r * 0.5, y: c.y - r * 0.3), radius: r * 0.5, startAngle: .degrees(180), endAngle: .degrees(0), clockwise: false)
        p.addArc(center: CGPoint(x: c.x + r * 0.5, y: c.y - r * 0.3), radius: r * 0.5, startAngle: .degrees(180), endAngle: .degrees(0), clockwise: false)
        p.addCurve(to: CGPoint(x: c.x, y: c.y + r), control1: CGPoint(x: c.x + r, y: c.y + r * 0.2), control2: CGPoint(x: c.x + r * 0.4, y: c.y + r * 0.6))
        p.closeSubpath()
        return p
    }

    static func estrella(_ c: CGPoint, _ a: CGFloat) -> Path {
        var p = Path(); let b = a * 0.3
        p.move(to: CGPoint(x: c.x, y: c.y - a)); p.addLine(to: CGPoint(x: c.x + b, y: c.y - b)); p.addLine(to: CGPoint(x: c.x + a, y: c.y))
        p.addLine(to: CGPoint(x: c.x + b, y: c.y + b)); p.addLine(to: CGPoint(x: c.x, y: c.y + a)); p.addLine(to: CGPoint(x: c.x - b, y: c.y + b))
        p.addLine(to: CGPoint(x: c.x - a, y: c.y)); p.addLine(to: CGPoint(x: c.x - b, y: c.y - b)); p.closeSubpath()
        return p
    }
}
