// Comprueba la geometría del notch con medidas reales de MacBook (sin necesitar una pantalla con notch).
// Uso: se compila junto con Modelo.swift y Geometria.swift; devuelve código distinto de 0 si algo no cuadra.
import CoreGraphics
import Foundation

var fallos = 0
func comprobar(_ ok: Bool, _ texto: String) { print(ok ? "ok    " : "FALLA ", texto); if !ok { fallos += 1 } }

// MacBook Pro 14": 1512x982, notch de 38 pt de alto; las áreas libres a cada lado suman 1512-188 = 1324
let mbp14 = GeometriaPantalla.calcular(marco: CGRect(x: 0, y: 0, width: 1512, height: 982), safeTop: 38,
                                       izq: CGRect(x: 0, y: 944, width: 662, height: 38), der: CGRect(x: 850, y: 944, width: 662, height: 38))
comprobar(mbp14.tieneNotch, "14\": detecta el notch")
comprobar(mbp14.anchoNotch == 188 && mbp14.altoNotch == 38, "14\": notch de 188 x 38 (obtenido \(mbp14.anchoNotch) x \(mbp14.altoNotch))")
let c = mbp14.tamano(para: .compacta), t = mbp14.tamano(para: .tarjeta)
comprobar(c.width == 188 + 104 && c.height == 42, "14\": isla compacta = notch + 2 orejas (\(c))")
comprobar(t.width == 470 && t.height == 38 + 134, "14\": tarjeta de 470 de ancho (\(t))")
let tl = mbp14.tamano(para: .tarjeta, lineas: 2)
comprobar(tl.height == 38 + 134 + 2 * 18 + 8, "14\": la tarjeta crece con la lista de propuestas")
let pn = mbp14.tamanoPanel
comprobar(pn.width >= mbp14.tamano(para: .tarjeta, lineas: 3).width && pn.height >= mbp14.tamano(para: .tarjeta, lineas: 3).height, "panel fijo: cabe la tarjeta más grande")
let ri = mbp14.rectIsla(.compacta)
comprobar(ri.maxY == 982 && ri.midX == 756, "rectIsla: centrada y pegada arriba")
let mi = mbp14.tamano(para: .minima)
comprobar(mi.width == 188 + 88 && mi.height == 41, "14\": isla mínima de reposo = notch + 2 orejas pequeñas (\(mi))")
comprobar(mi.width < c.width, "14\": el reposo es más discreto que el aviso")
let o = mbp14.origen(para: t)
comprobar(o.x + t.width / 2 == 756, "14\": la tarjeta queda centrada en el notch (centro \(o.x + t.width / 2))")
comprobar(o.y + t.height == 982, "14\": pegada al borde superior (arriba = \(o.y + t.height))")

// MacBook Air sin notch: 1440x900
let air = GeometriaPantalla.calcular(marco: CGRect(x: 0, y: 0, width: 1440, height: 900), safeTop: 0, izq: nil, der: nil)
comprobar(!air.tieneNotch, "Air: sin notch")
comprobar(air.tamano(para: .compacta) == CGSize(width: 172, height: 36), "Air: pastilla de 172 x 36")
comprobar(air.origen(para: air.tamano(para: .compacta)).y + 36 == 900, "Air: pegada al borde superior")
comprobar(air.tamano(para: .minima) == CGSize(width: 112, height: 34), "Air: pastilla de reposo de 112 x 34")
comprobar(air.origen(para: air.tamano(para: .minima)).y + 34 == 900, "Air: el reposo también queda pegado al borde superior")
comprobar(air.banda == 38, "Air: franja superior de 38 pt (el personaje cabe)")

// datos incoherentes: nunca debe fallar ni inventarse un notch
let raro = GeometriaPantalla.calcular(marco: CGRect(x: 0, y: 0, width: 1000, height: 800), safeTop: 30,
                                      izq: CGRect(x: 0, y: 0, width: 600, height: 30), der: CGRect(x: 0, y: 0, width: 600, height: 30))
comprobar(!raro.tieneNotch, "áreas que suman más que la pantalla: se trata como sin notch")
comprobar(GeometriaPantalla.calcular(marco: CGRect(x: 0, y: 0, width: 1512, height: 982), safeTop: 38, izq: nil, der: nil).tieneNotch == false,
          "safeTop sin áreas laterales: sin notch")
comprobar(mbp14.tamano(para: .oculta) == .zero, "oculta: tamaño cero")

// pantalla secundaria a la derecha (origen desplazado): debe centrarse en SU marco
let ext = GeometriaPantalla.calcular(marco: CGRect(x: 1512, y: 0, width: 1920, height: 1080), safeTop: 0, izq: nil, der: nil)
let oe = ext.origen(para: ext.tamano(para: .tarjeta))
let mitad = ext.tamano(para: .tarjeta).width / 2
comprobar(oe.x + mitad == 1512 + 960, "externa: centrada en su propia pantalla (centro \(oe.x + mitad))")
print(fallos == 0 ? "\nTODO OK" : "\n\(fallos) FALLO(S)")
exit(fallos == 0 ? 0 : 1)
