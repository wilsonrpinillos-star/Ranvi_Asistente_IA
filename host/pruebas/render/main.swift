// Dibuja cada estado de la isla en un PNG (sobre un fondo que imita el borde superior de la pantalla) para revisar el aspecto
// sin necesitar capturar la pantalla. Uso: render <carpeta_de_salida>
import SwiftUI
import AppKit

let salida = CommandLine.arguments.count > 1 ? CommandLine.arguments[1] : "."
try? FileManager.default.createDirectory(atPath: salida, withIntermediateDirectories: true)

struct Escena: View {
    let m: ModeloIsla
    let geo: GeometriaPantalla
    var body: some View {
        ZStack(alignment: .top) {
            LinearGradient(colors: [Color(hex: 0x3B4E7A), Color(hex: 0x1C2540)], startPoint: .top, endPoint: .bottom)
            Rectangle().fill(Color.black.opacity(0.25)).frame(height: geo.banda)           // barra de menús simulada
            if geo.tieneNotch {
                Rectangle().fill(Color.black).frame(width: geo.anchoNotch, height: geo.altoNotch)   // notch físico
                    .clipShape(FormaIsla(radio: 10))
            }
            IslaVista(m: m, geo: geo, tiempoFijo: 1.0)
        }
        .frame(width: 600, height: 300, alignment: .top)
    }
}

struct Gestos: View {
    var body: some View {
        VStack(spacing: 18) {
            ForEach(PersonajeVisual.allCases, id: \.self) { v in
                HStack(spacing: 18) {
                    ForEach(GestoRanvi.allCases, id: \.self) { g in
                        RanviVista(gesto: g, tam: 96, tiempoFijo: 1.3, visual: v)
                    }
                }
            }
        }.padding(20).background(Color.black)
    }
}

@MainActor func guardar<V: View>(_ vista: V, _ ruta: String) -> Bool {
    let r = ImageRenderer(content: vista)
    r.scale = 2
    guard let ns = r.nsImage, let tiff = ns.tiffRepresentation, let rep = NSBitmapImageRep(data: tiff),
          let png = rep.representation(using: .png, properties: [:]) else { return false }
    do { try png.write(to: URL(fileURLWithPath: ruta)); return true } catch { return false }
}

func resumen(total: Int, d: Int, e: Int) -> ResumenVigilancia {
    var r = ResumenVigilancia(); r.total = total; r.descargas = d; r.escritorio = e; r.horasAviso = 4
    let ejemplos = [Propuesta(nombre: "Oficio_Respuesta_1955.pdf", destino: "Gestion/Comunicaciones/Oficios", seguro: true),
                    Propuesta(nombre: "Resolucion_Actualizada_09-11-2026.docx", destino: "Gestion/Informes", seguro: true),
                    Propuesta(nombre: "Alfredo.jpg", destino: "_Bandeja_de_entrada/Por_clasificar", seguro: false)]
    r.propuestas = Array(ejemplos.prefix(total)); return r
}

MainActor.assumeIsolated {
    let conNotch = GeometriaPantalla(marco: CGRect(x: 0, y: 0, width: 1512, height: 982), altoNotch: 38, anchoNotch: 190)
    let sinNotch = GeometriaPantalla(marco: CGRect(x: 0, y: 0, width: 1920, height: 1080), altoNotch: 0, anchoNotch: 0)
    let casos: [(String, GeometriaPantalla, FaseIsla, ResumenVigilancia, Bool)] = [
        ("1_asoma_notch", conNotch, .asoma, resumen(total: 5, d: 4, e: 1), false),
        ("2_asoma_expandida_notch", conNotch, .asoma, resumen(total: 5, d: 4, e: 1), true),
        ("3_pregunta_notch", conNotch, .pregunta, resumen(total: 7, d: 5, e: 2), false),
        ("4_trabajando_notch", conNotch, .trabajando, resumen(total: 7, d: 5, e: 2), false),
        ("5_listo_notch", conNotch, .listo(movidos: 6, revisar: 1, lote: "20261128_220626"), resumen(total: 1, d: 1, e: 0), false),
        ("6_sinpermiso_notch", conNotch, .sinPermiso("descargas"), resumen(total: 0, d: 0, e: 0), false),
        ("7_pregunta_sin_notch", sinNotch, .pregunta, resumen(total: 7, d: 7, e: 0), false),
        ("8_asoma_sin_notch", sinNotch, .asoma, resumen(total: 4, d: 0, e: 4), false),
        ("9_reposo_notch", conNotch, .reposo, resumen(total: 0, d: 0, e: 0), false),
        ("10_reposo_sin_notch", sinNotch, .reposo, resumen(total: 0, d: 0, e: 0), false),
        ("11_reposo_expandida_sin_notch", sinNotch, .reposo, resumen(total: 0, d: 0, e: 0), true),
        ("12_reposo_con_pendientes", sinNotch, .reposo, resumen(total: 2, d: 2, e: 0), true),
        ("13_pausa_expandida", sinNotch, .pausa, resumen(total: 0, d: 0, e: 0), true),
        ("14_saludo_sin_notch", sinNotch, .saluda, resumen(total: 0, d: 0, e: 0), false),
        ("15_saludo_notch", conNotch, .saluda, resumen(total: 0, d: 0, e: 0), false),
        ("16_panel_funciones_notch", conNotch, .reposo, resumen(total: 2, d: 2, e: 0), true),
        ("17_soltando_notch", conNotch, .soltando, resumen(total: 0, d: 0, e: 0), false),
        ("18_soltado_notch", conNotch, .soltado([
            Propuesta(nombre: "Informe de gestion Norte.docx", destino: "Gestion/Informes", seguro: true),
            Propuesta(nombre: "foto.jpg", destino: "_Bandeja_de_entrada/Por_clasificar", seguro: false)]), resumen(total: 0, d: 0, e: 0), false),
        ("19_plazo_notch", conNotch, .aviso(titulo: "Vence mañana: Derecho de petición Psicología", detalle: "Lo encontré en tus documentos, correo o calendario.", funcion: "plazos"),
         resumen(total: 0, d: 0, e: 0), false),
        ("20_mi_dia_lunes_notch", conNotch, .aviso(titulo: "Buenos días: lunes 7 de diciembre", detalle: "1 plazo para hoy, 3 reuniones (la primera a las 9:00) y 2 correos que llevan días esperando.", funcion: "inicio|semana"),
         resumen(total: 0, d: 0, e: 0), false),
        ("21_limpieza_notch", conNotch, .aviso(titulo: "Puedes liberar 2,4 GB en Documentos", detalle: "38 propuestas de limpieza (duplicados y archivos pesados sin uso).", funcion: "limpieza"),
         resumen(total: 0, d: 0, e: 0), false),
        ("22_nota_escribiendo_notch", conNotch, .nota(.escribiendo), resumen(total: 0, d: 0, e: 0), false),
        ("23_nota_guardada_notch", conNotch, .nota(.guardada(id: "x", sugerencia: "Tarea para Ana Pérez, seguimiento el lunes 7 de diciembre")),
         resumen(total: 0, d: 0, e: 0), false),
        ("24_nota_guardada_sin_notch", sinNotch, .nota(.guardada(id: "x", sugerencia: "")), resumen(total: 0, d: 0, e: 0), false),
    ]
    for (nombre, geo, fase, res, exp) in casos {
        let m = ModeloIsla(); m.fase = fase; m.resumen = res; m.expandida = exp
        m.textoNota = "Pedirle a Ana el informe PROG para el viernes"
        var f = ResumenFunciones(); f.semana = 3; f.vencidos = 0; f.hayProximo = true; f.proximoHabiles = 1
        f.agendaPendientes = 2; f.agendaTotal = 3; f.proximaReunion = "10:00 Mesa planes de mejoramiento"; f.correosPendientes = 30; f.correosAtrasados = 7; f.correoMasAntiguo = "Ana Pérez, 15 d"
        f.esperandoPendientes = 4; f.esperandoLargos = 2; m.funciones = f
        print(guardar(Escena(m: m, geo: geo), "\(salida)/\(nombre).png") ? "ok" : "FALLÓ", nombre)
    }
    // resumen de una función elegida en el panel del notch (paso previo a abrir la ventana)
    for (nombre, geo, k) in [("25_funcion_correos_notch", conNotch, "correos"), ("26_funcion_plazos_sin_notch", sinNotch, "plazos"),
                             ("27_funcion_buscar_notch", conNotch, "buscar")] {
        let m = ModeloIsla(); m.fase = .reposo; m.resumen = resumen(total: 2, d: 2, e: 0); m.expandida = true
        var f = ResumenFunciones(); f.semana = 3; f.hayProximo = true; f.proximoHabiles = 1; f.correosPendientes = 12; f.correosAtrasados = 4
        f.correoMasAntiguo = "Ana Pérez, 15 d"; m.funciones = f; m.funcionElegida = k
        print(guardar(Escena(m: m, geo: geo), "\(salida)/\(nombre).png") ? "ok" : "FALLÓ", nombre)
    }
    print(guardar(Gestos(), "\(salida)/0_gestos.png") ? "ok" : "FALLÓ", "gestos")
}
