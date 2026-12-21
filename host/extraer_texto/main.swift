// Extrae el texto de un PDF con PDFKit (de macOS) para que el motor pueda buscar plazos. Uso: extraer_texto archivo.pdf
// Lee como mucho 40 páginas: los plazos suelen estar al principio y así un PDF enorme no frena la revisión.
import Foundation
import PDFKit

guard CommandLine.arguments.count > 1, let doc = PDFDocument(url: URL(fileURLWithPath: CommandLine.arguments[1])) else { exit(1) }
var texto = ""
for i in 0..<min(doc.pageCount, 40) {
    if let p = doc.page(at: i)?.string { texto += p + "\n" }
    if texto.utf8.count > 200_000 { break }
}
FileHandle.standardOutput.write(texto.data(using: .utf8) ?? Data())
