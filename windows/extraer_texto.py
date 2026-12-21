# -*- coding: utf-8 -*-
"""Extrae el texto de un PDF para que el motor pueda buscar plazos (equivale al extractor PDFKit del Mac).
Uso: extraer_texto.py archivo.pdf  → texto por la salida estándar. Lee como mucho 40 páginas. Necesita `pypdf`; sin él, sale con error
y el motor simplemente no lee los PDF (el resto sigue igual)."""
import sys


def texto_de(ruta: str, paginas: int = 40, limite: int = 200000) -> str:
    from pypdf import PdfReader
    lector = PdfReader(ruta)
    partes, n = [], 0
    for pag in lector.pages[:paginas]:
        t = pag.extract_text() or ""
        partes.append(t)
        n += len(t.encode("utf8"))
        if n > limite:
            break
    return "\n".join(partes)


def main(argv) -> int:
    if len(argv) < 2:
        return 1
    try:
        t = texto_de(argv[1])
    except Exception:       # noqa: BLE001 — PDF dañado, cifrado o sin pypdf: el motor lo trata como «sin texto»
        return 1
    sys.stdout.buffer.write(t.encode("utf8"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
