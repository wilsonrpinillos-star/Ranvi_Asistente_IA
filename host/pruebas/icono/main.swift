// Genera el icono (PNG 1024x1024) de la app con Ranvi sobre un cuadrado negro (modo oscuro, como Coucou). Uso: icono salida.png
// Se compila junto con Personaje.swift.
import SwiftUI
import AppKit

struct IconoApp: View {
    var body: some View {
        ZStack {
            RoundedRectangle(cornerRadius: 190, style: .continuous)
                .fill(LinearGradient(colors: [Color(hex: 0x1C1D21), Color(hex: 0x050506)], startPoint: .top, endPoint: .bottom))
                .frame(width: 920, height: 920)
            RoundedRectangle(cornerRadius: 190, style: .continuous).strokeBorder(Color(hex: 0xFB923C, alpha: 0.55), lineWidth: 10)
                .frame(width: 920, height: 920)
            RanviVista(gesto: .feliz, tam: 700, tiempoFijo: 1.0)
                .shadow(color: .black.opacity(0.25), radius: 24, y: 14)
        }
        .frame(width: 1024, height: 1024)
    }
}

let destino = CommandLine.arguments.count > 1 ? CommandLine.arguments[1] : "icono.png"

@MainActor func guardar() -> Bool {
    let r = ImageRenderer(content: IconoApp())
    r.scale = 1
    guard let ns = r.nsImage, let tiff = ns.tiffRepresentation, let rep = NSBitmapImageRep(data: tiff),
          let png = rep.representation(using: .png, properties: [:]) else { return false }
    do { try png.write(to: URL(fileURLWithPath: destino)); return true } catch { return false }
}

MainActor.assumeIsolated {
    print(guardar() ? "icono: \(destino)" : "no se pudo generar el icono")
}
