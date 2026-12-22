// Dibuja el notch con Ranvi (las dos caras) en PNG para la página de descarga (landing). Datos de ejemplo, sin nada personal.
// Uso: landing <carpeta_de_salida>
import SwiftUI
import AppKit

let salida = CommandLine.arguments.count > 1 ? CommandLine.arguments[1] : "."
try? FileManager.default.createDirectory(atPath: salida, withIntermediateDirectories: true)

struct Escena: View {
    let m: ModeloIsla
    let geo: GeometriaPantalla
    let ancho: CGFloat, alto: CGFloat
    var body: some View {
        ZStack(alignment: .top) {
            LinearGradient(colors: [Color(hex: 0x2F4D8F), Color(hex: 0x14213F)], startPoint: .top, endPoint: .bottom)
            Rectangle().fill(Color.black.opacity(0.25)).frame(height: geo.banda)
            Rectangle().fill(Color.black).frame(width: geo.anchoNotch, height: geo.altoNotch).clipShape(FormaIsla(radio: 10))
            IslaVista(m: m, geo: geo, tiempoFijo: 1.0)
        }
        .frame(width: ancho, height: alto, alignment: .top)
    }
}

@MainActor func guardar<V: View>(_ vista: V, _ ruta: String) {
    let r = ImageRenderer(content: vista); r.scale = 2
    guard let ns = r.nsImage, let tiff = ns.tiffRepresentation, let rep = NSBitmapImageRep(data: tiff),
          let png = rep.representation(using: .png, properties: [:]) else { print("FALLÓ", ruta); return }
    try? png.write(to: URL(fileURLWithPath: ruta)); print("ok", ruta)
}

MainActor.assumeIsolated {
    let geo = GeometriaPantalla(marco: CGRect(x: 0, y: 0, width: 1512, height: 982), altoNotch: 38, anchoNotch: 190)
    for v in PersonajeVisual.allCases {
        // 1) un aviso de plazo
        var m = ModeloIsla(); m.visual = v
        m.fase = .aviso(titulo: "Vence mañana: informe de seguimiento", detalle: "Lo encontré en tus documentos, correo o calendario.", funcion: "plazos")
        guardar(Escena(m: m, geo: geo, ancho: 640, alto: 250), "\(salida)/notch_\(v.rawValue)_aviso.png")
        // fondo grande para componer la imagen «ventana + notch»
        m = ModeloIsla(); m.visual = v
        m.fase = .aviso(titulo: "Vence mañana: informe de seguimiento", detalle: "Lo encontré en tus documentos, correo o calendario.", funcion: "plazos")
        guardar(Escena(m: m, geo: geo, ancho: 750, alto: 680), "\(salida)/escena_\(v.rawValue).png")
        // 2) el saludo de «Mi día»
        m = ModeloIsla(); m.visual = v
        m.fase = .aviso(titulo: "Buenos días: lunes 7 de diciembre", detalle: "1 plazo para hoy, 3 reuniones (la primera a las 9:00) y 2 correos esperando respuesta.", funcion: "inicio|semana")
        guardar(Escena(m: m, geo: geo, ancho: 640, alto: 250), "\(salida)/notch_\(v.rawValue)_midia.png")
        // 3) en reposo, con el panel de funciones abierto
        m = ModeloIsla(); m.visual = v; m.fase = .reposo; m.expandida = true
        var r = ResumenVigilancia(); r.total = 2; r.descargas = 2; m.resumen = r
        var f = ResumenFunciones(); f.semana = 3; f.hayProximo = true; f.proximoHabiles = 1; f.agendaPendientes = 2; f.agendaTotal = 3
        f.proximaReunion = "10:00 Reunión de seguimiento"; f.correosPendientes = 12; f.correosAtrasados = 4; f.esperandoPendientes = 4; m.funciones = f
        guardar(Escena(m: m, geo: geo, ancho: 640, alto: 330), "\(salida)/notch_\(v.rawValue)_panel.png")
    }
}
