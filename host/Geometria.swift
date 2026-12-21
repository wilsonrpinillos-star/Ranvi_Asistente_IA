// Dónde y de qué tamaño dibujar la isla según la pantalla (con notch o sin él). Lógica pura: se prueba sin pantalla.
import CoreGraphics

struct GeometriaPantalla: Equatable {
    var marco: CGRect          // marco de la pantalla en coordenadas globales (origen abajo-izquierda, como AppKit)
    var altoNotch: CGFloat     // 0 si no hay notch
    var anchoNotch: CGFloat    // 0 si no hay notch

    var tieneNotch: Bool { altoNotch > 0 && anchoNotch > 0 }
    /// Altura de la franja superior reservada (la del notch, o una franja fina si no hay notch).
    var banda: CGFloat { tieneNotch ? altoNotch : 38 }

    /// - safeTop: NSScreen.safeAreaInsets.top.  izq/der: NSScreen.auxiliaryTopLeftArea / auxiliaryTopRightArea.
    /// El notch está centrado; su ancho es lo que dejan libre las dos áreas laterales.
    static func calcular(marco: CGRect, safeTop: CGFloat, izq: CGRect?, der: CGRect?) -> GeometriaPantalla {
        if safeTop > 0, let i = izq, let d = der {
            let ancho = max(0, marco.width - i.width - d.width)
            if ancho > 0 { return GeometriaPantalla(marco: marco, altoNotch: safeTop, anchoNotch: ancho) }
        }
        return GeometriaPantalla(marco: marco, altoNotch: 0, anchoNotch: 0)
    }

    /// Tamaño y margen izquierdo de Ranvi en cada disposición (la vista y la detección del ratón usan los mismos).
    static func tamPersonaje(_ d: Disposicion) -> CGFloat {
        switch d { case .minima: return 28; case .compacta: return 30; default: return 34 }
    }
    static func margenPersonaje(_ d: Disposicion) -> CGFloat { d == .tarjeta ? 12 : 10 }

    /// Centro de Ranvi en coordenadas globales (AppKit), dada la isla ya colocada.
    func centroPersonaje(_ d: Disposicion, isla: CGRect) -> CGPoint {
        let t = GeometriaPantalla.tamPersonaje(d), m = GeometriaPantalla.margenPersonaje(d)
        let alto = d == .tarjeta ? banda : (tieneNotch ? altoNotch : isla.height)
        let x = (d == .minima && !tieneNotch) ? isla.midX : isla.minX + m + t / 2
        return CGPoint(x: x, y: isla.maxY - alto / 2)
    }

    /// Alto de cada línea de la lista «archivo → carpeta» de la tarjeta.
    static let altoLinea: CGFloat = 18
    static let maxLineas = 3
    static let lineasPanel = 4         // la tarjeta de recuadros (panel de funciones) es la más alta

    /// El panel NO cambia de tamaño (como Coucou): es fijo y la isla se anima dentro; fuera de la isla deja pasar los clics.
    var tamanoPanel: CGSize {
        let t = tamano(para: .tarjeta, lineas: GeometriaPantalla.lineasPanel)
        return CGSize(width: t.width + 40, height: t.height + 24)
    }

    /// Rectángulo de la isla en coordenadas globales (AppKit): centrada y pegada al borde superior.
    func rectIsla(_ d: Disposicion, lineas: Int = 0) -> CGRect {
        let t = tamano(para: d, lineas: lineas)
        return CGRect(origin: origen(para: t), size: t)
    }

    func tamano(para d: Disposicion, lineas: Int = 0) -> CGSize {
        switch d {
        case .oculta:
            return .zero
        case .minima:
            // presencia discreta: solo el personaje, junto al notch (o una pastilla pequeña si no hay notch)
            return tieneNotch ? CGSize(width: anchoNotch + 2 * 44, height: altoNotch + 3) : CGSize(width: 112, height: 34)
        case .compacta:
            // las «orejas» a ambos lados del notch (o una pastilla si no hay notch)
            return tieneNotch ? CGSize(width: anchoNotch + 2 * 52, height: altoNotch + 4) : CGSize(width: 172, height: 36)
        case .tarjeta:
            let n = CGFloat(max(0, min(GeometriaPantalla.lineasPanel, lineas)))
            return CGSize(width: max(470, anchoNotch + 190), height: banda + 134 + (n > 0 ? n * GeometriaPantalla.altoLinea + 8 : 0))
        }
    }

    /// Esquina inferior-izquierda del panel (AppKit) para dejarlo centrado y pegado al borde superior.
    func origen(para tam: CGSize) -> CGPoint {
        CGPoint(x: marco.midX - tam.width / 2, y: marco.maxY - tam.height)
    }
}
