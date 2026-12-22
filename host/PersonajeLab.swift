// Ranvi Lab: la segunda versión de Ranvi (cabello negro, gafas redondas y sonrisa, sin barba). Mismos gestos que el Ranvi
// clásico, dibujados con los trazos de RanviLabTrazos (vectorizados de la imagen de referencia): parpadea, mira al ratón y reacciona.
import SwiftUI

/// Qué cara usa Ranvi (Ajustes → «Personalizar a Ranvi»). Se guarda en el motor (ui.json) y llega al notch con cada consulta.
enum PersonajeVisual: String, CaseIterable {
    case clasico, lab
    var nombre: String { self == .clasico ? "Ranvi" : "Ranvi Lab" }
}

enum RanviLabForma {
    static let silueta = RanviForma.camino(RanviLabTrazos.silueta)
    static let tinta = RanviForma.camino(RanviLabTrazos.tinta)
    static let bocaLinea = RanviForma.camino(RanviLabTrazos.bocaLinea)
    static let bocaCubre = RanviForma.camino(RanviLabTrazos.bocaCubre)
    static let cejas = RanviLabTrazos.cejas.map { RanviForma.camino($0) }
}

enum RanviLab {
    static let tinta = Color(hex: 0x0B0B0B)
    static let piel = Color.white
    static let rojo = Color(hex: 0xFF4D6D)
    static let lengua = Color(hex: 0xFF7A8C)
    static let contorno = Color(hex: 0xEDEAE4)

    static func dibujar(_ g: inout GraphicsContext, _ size: CGSize, gesto: GestoRanvi, mirada: CGPoint, t: Double, cerrar: Bool) {
        let lado = min(size.width, size.height)
        let s = lado * 0.96
        let ox = (size.width - s) / 2, oy = (size.height - s) / 2
        func P(_ x: CGFloat, _ y: CGFloat) -> CGPoint { CGPoint(x: ox + x * s, y: oy + y * s) }
        let escala = CGAffineTransform(a: s, b: 0, c: 0, d: s, tx: ox, ty: oy)
        func E(_ p: Path) -> Path { p.applying(escala) }
        let lw = max(1.0, RanviLabTrazos.grosor * s)

        var g2 = g
        let centro = P(0.5, 0.55)
        let giro: Double = gesto == .mareado ? sin(t * 7) * 0.14 : 0
        let resp: CGFloat = gesto == .durmiendo ? CGFloat(sin(t * 1.6)) * s * 0.012 : 0
        g2.translateBy(x: centro.x, y: centro.y + resp)
        g2.rotate(by: .radians(giro))
        g2.translateBy(x: -centro.x, y: -centro.y)

        let silueta = E(RanviLabForma.silueta)
        g2.stroke(silueta, with: .color(contorno), style: StrokeStyle(lineWidth: lw * 2.2, lineJoin: .round))
        g2.fill(silueta, with: .color(piel))
        g2.fill(E(RanviLabForma.tinta), with: .color(tinta), style: FillStyle(eoFill: true))

        boca(&g2, E, P, s, lw, gesto, t)
        cejas(&g2, E, s, gesto)
        ojos(&g2, P, s, lw, gesto, mirada, t, cerrar)
        extras(&g, P, s, gesto, t)
    }

    private static func cejas(_ g: inout GraphicsContext, _ E: (Path) -> Path, _ s: CGFloat, _ gesto: GestoRanvi) {
        let alza: CGFloat = gesto == .sorpresa ? -0.034 : (gesto == .feliz || gesto == .amor || gesto == .orgulloso ? -0.014 : 0)
        for (i, c) in RanviLabForma.cejas.enumerated() {
            let ce = RanviLabTrazos.cejasCentro[i]
            var tr = CGAffineTransform(translationX: ce.x, y: ce.y + alza)
            if gesto == .molesto { tr = tr.rotated(by: i == 0 ? 0.30 : -0.30) }
            if gesto == .pensando && i == 1 { tr = tr.translatedBy(x: 0, y: -0.022) }
            tr = tr.translatedBy(x: -ce.x, y: -ce.y)
            g.fill(E(c.applying(tr)), with: .color(tinta))
        }
    }

    private static func ojos(_ g: inout GraphicsContext, _ P: (CGFloat, CGFloat) -> CGPoint, _ s: CGFloat, _ lw: CGFloat,
                             _ gesto: GestoRanvi, _ mirada: CGPoint, _ t: Double, _ cerrar: Bool) {
        var mx = max(-1, min(1, mirada.x)), my = max(-1, min(1, mirada.y))
        if gesto == .pensando { mx = 0.6; my = -0.9 }
        let desp: CGFloat = 0.02
        let estilo = StrokeStyle(lineWidth: lw * 0.95, lineCap: .round, lineJoin: .round)
        for (i, pr) in RanviLabTrazos.pupilas.enumerated() {
            let c = P(pr.midX + mx * desp, pr.midY + my * desp)
            let rx = pr.width / 2 * s, ry = pr.height / 2 * s
            let w = rx * 1.9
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
                g.fill(Ranvi.corazon(c, s * 0.046 * latido), with: .color(rojo))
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
                    if gesto == .molesto {
                        var p = Path()
                        p.move(to: CGPoint(x: c.x - w, y: c.y - ry * 0.45)); p.addLine(to: CGPoint(x: c.x + w, y: c.y - ry * 0.45))
                        g.stroke(p, with: .color(tinta), style: StrokeStyle(lineWidth: lw * 1.1, lineCap: .round))
                    }
                }
            }
        }
    }

    /// La sonrisa trazada; para los demás gestos se tapa con piel y se dibuja otra boca en tinta.
    private static func boca(_ g: inout GraphicsContext, _ E: (Path) -> Path, _ P: (CGFloat, CGFloat) -> CGPoint, _ s: CGFloat,
                             _ lw: CGFloat, _ gesto: GestoRanvi, _ t: Double) {
        let bc = RanviLabTrazos.bocaCentro, hw = RanviLabTrazos.bocaAncho / 2
        switch gesto {
        case .normal, .guino:
            g.fill(E(RanviLabForma.bocaLinea), with: .color(tinta))
            return
        default: break
        }
        g.fill(E(RanviLabForma.bocaCubre), with: .color(piel))
        let linea = StrokeStyle(lineWidth: lw * 1.0, lineCap: .round, lineJoin: .round)
        switch gesto {
        case .feliz, .orgulloso, .amor:
            // sonrisa abierta con la lengua
            var boca = Path()
            boca.move(to: P(bc.x - hw * 1.0, bc.y - 0.026))
            boca.addQuadCurve(to: P(bc.x + hw * 1.0, bc.y - 0.034), control: P(bc.x, bc.y - 0.004))
            boca.addQuadCurve(to: P(bc.x - hw * 1.0, bc.y - 0.026), control: P(bc.x + 0.01, bc.y + 0.115))
            boca.closeSubpath()
            g.fill(boca, with: .color(tinta))
            g.stroke(boca, with: .color(tinta), style: StrokeStyle(lineWidth: lw * 0.7, lineJoin: .round))
            var l = g
            l.clip(to: boca)
            let c = P(bc.x + 0.012, bc.y + 0.05)
            l.fill(Path(ellipseIn: CGRect(x: c.x - s * 0.05, y: c.y - s * 0.022, width: s * 0.10, height: s * 0.07)), with: .color(lengua))
        case .sorpresa:
            let c = P(bc.x, bc.y + 0.01)
            g.fill(Path(ellipseIn: CGRect(x: c.x - s * 0.03, y: c.y - s * 0.043, width: s * 0.06, height: s * 0.086)), with: .color(tinta))
        case .molesto, .pensando:
            var p = Path()
            p.move(to: P(bc.x - 0.075, bc.y + 0.004))
            p.addQuadCurve(to: P(bc.x + 0.075, bc.y - 0.004), control: P(bc.x, bc.y + (gesto == .molesto ? -0.032 : 0.022)))
            g.stroke(p, with: .color(tinta), style: linea)
        case .durmiendo:
            let a = CGFloat(0.5 + 0.5 * sin(t * 1.6)), c = P(bc.x, bc.y)
            let h = s * (0.026 + 0.026 * a)
            g.fill(Path(ellipseIn: CGRect(x: c.x - s * 0.026, y: c.y - h / 2, width: s * 0.052, height: h)), with: .color(tinta))
        case .mareado:
            var p = Path()
            p.move(to: P(bc.x - 0.09, bc.y))
            for k in 1...4 {
                p.addQuadCurve(to: P(bc.x - 0.09 + 0.045 * CGFloat(k), bc.y), control: P(bc.x - 0.1125 + 0.045 * CGFloat(k), k % 2 == 0 ? bc.y + 0.025 : bc.y - 0.025))
            }
            g.stroke(p, with: .color(tinta), style: linea)
        default: break
        }
    }

    /// Detalles (corazones, zetas, estrellas…): en las esquinas libres, lejos del cabello.
    private static func extras(_ g: inout GraphicsContext, _ P: (CGFloat, CGFloat) -> CGPoint, _ s: CGFloat, _ gesto: GestoRanvi, _ t: Double) {
        switch gesto {
        case .sorpresa:
            let c = P(0.91, 0.075), rr = s * 0.095
            g.fill(Path(ellipseIn: CGRect(x: c.x - rr, y: c.y - rr, width: rr * 2, height: rr * 2)), with: .color(Color(hex: 0xFB923C)))
            g.draw(g.resolve(Text("!").font(.system(size: s * 0.16, weight: .black, design: .rounded)).foregroundColor(.white)), at: c)
        case .amor:
            for k in 0..<3 {
                let fase = (t * 0.7 + Double(k) / 3).truncatingRemainder(dividingBy: 1)
                let c = P(0.91 + CGFloat(sin(fase * 6 + Double(k))) * 0.03, 0.78 - CGFloat(fase) * 0.34)
                var h = g
                h.opacity = 1 - fase
                h.fill(Ranvi.corazon(c, s * (0.045 + 0.03 * CGFloat(k % 2))), with: .color(rojo))
            }
        case .durmiendo:
            for k in 0..<2 {
                let fase = (t * 0.45 + Double(k) * 0.5).truncatingRemainder(dividingBy: 1)
                var h = g
                h.opacity = 1 - fase
                h.draw(h.resolve(Text("z").font(.system(size: s * (0.15 + 0.06 * CGFloat(fase)), weight: .bold, design: .rounded))
                    .foregroundColor(Color(hex: 0x9CB3FF))), at: P(0.88 + CGFloat(fase) * 0.06, 0.66 - CGFloat(fase) * 0.26))
            }
        case .mareado:
            for k in 0..<3 {
                let a = t * 3 + Double(k) * 2.094
                g.fill(Ranvi.estrella(P(0.50 + CGFloat(cos(a)) * 0.30, 0.04 + CGFloat(sin(a)) * 0.05), s * 0.05), with: .color(Color(hex: 0xFFD166)))
            }
        case .pensando:
            for k in 0..<3 {
                let on = Int(t * 3) % 4 > k
                let c = P(0.83 + CGFloat(k) * 0.07, 0.06)
                g.fill(Path(ellipseIn: CGRect(x: c.x - s * 0.023, y: c.y - s * 0.023, width: s * 0.046, height: s * 0.046)),
                       with: .color(.white.opacity(on ? 0.95 : 0.3)))
            }
        case .orgulloso, .feliz:
            let n = gesto == .orgulloso ? 3 : 2
            let pos: [(CGFloat, CGFloat)] = [(0.07, 0.09), (0.95, 0.50), (0.93, 0.74)]
            for k in 0..<n {
                let brilla = CGFloat(0.6 + 0.4 * sin(t * 5 + Double(k) * 1.7))
                g.fill(Ranvi.estrella(P(pos[k].0, pos[k].1), s * 0.055 * brilla), with: .color(Color(hex: 0xFFD166)))
            }
        case .molesto:
            var p = Path()
            let c = P(0.91, 0.075), a = s * 0.05
            for (dx, dy) in [(-1.0, -1.0), (1.0, -1.0), (-1.0, 1.0), (1.0, 1.0)] as [(CGFloat, CGFloat)] {
                p.move(to: CGPoint(x: c.x + dx * a * 0.35, y: c.y + dy * a))
                p.addQuadCurve(to: CGPoint(x: c.x + dx * a, y: c.y + dy * a * 0.35), control: CGPoint(x: c.x + dx * a * 0.4, y: c.y + dy * a * 0.4))
            }
            g.stroke(p, with: .color(Color(hex: 0xFF453A)), style: StrokeStyle(lineWidth: max(1, s * 0.028), lineCap: .round))
        default: break
        }
    }
}
