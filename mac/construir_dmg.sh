#!/bin/bash
# Construye el instalador de Mac: dist/Ranvi_Asistente_IA-<versión>-mac.dmg
# Al abrirlo, la persona ve la app y la carpeta Aplicaciones: arrastra una sobre la otra y listo.
# Uso: ./mac/construir_dmg.sh            (no instala nada en tu Mac ni toca tus datos)
set -euo pipefail
AQUI="$(cd "$(dirname "$0")/.." && pwd)"
NOMBRE="Ranvi_Asistente_IA"
VERSION="$(cat "$AQUI/VERSION" 2>/dev/null || echo 1.0.0)"
SALIDA="$AQUI/dist/$NOMBRE-$VERSION-mac.dmg"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

echo "1/3 App neutra (firma ad hoc), compilada en una carpeta temporal"
RANVI_PUBLICO=1 RANVI_SIN_PRUEBAS="${RANVI_SIN_PRUEBAS:-}" "$AQUI/construir_app.sh" "$TMP/app" >/dev/null
[ -d "$TMP/app/$NOMBRE.app" ] || { echo "No se generó $NOMBRE.app"; exit 1; }

echo "2/3 Contenido del disco"
DISCO="$TMP/disco"; mkdir -p "$DISCO"
cp -R "$TMP/app/$NOMBRE.app" "$DISCO/"
ln -s /Applications "$DISCO/Aplicaciones"
cat > "$DISCO/Leeme primero.txt" <<TXT
Instalar Ranvi_Asistente_IA (Mac)

1. Arrastra "$NOMBRE" sobre "Aplicaciones".
2. Abre Aplicaciones y haz doble clic en "$NOMBRE".

La primera vez, macOS puede decir que no puede verificar la app (es gratuita y no está
notarizada por Apple). No está dañada. Para abrirla:

  macOS 15 o posterior:
    a) Intenta abrirla una vez y cierra el aviso.
    b) Ve a Ajustes del Sistema > Privacidad y seguridad, baja hasta "Seguridad".
    c) Pulsa "Abrir de todos modos" junto a $NOMBRE y confirma.

  macOS 13 o 14:
    Clic derecho (o Control + clic) sobre la app > "Abrir" > "Abrir".

Solo se hace una vez. Después, macOS te pedirá permisos (carpetas, Calendario, Mail) cuando
Ranvi los necesite; puedes decir que sí a lo que quieras usar. Todo ocurre en tu Mac.

Para desinstalar: arrastra la app de Aplicaciones a la Papelera.
Tus datos quedan en ~/Library/Application Support/$NOMBRE (puedes borrarlos si quieres).
TXT

echo "3/3 Imagen de disco"
mkdir -p "$AQUI/dist"; rm -f "$SALIDA"
hdiutil create -volname "$NOMBRE" -srcfolder "$DISCO" -fs HFS+ -format UDZO -ov "$SALIDA" >/dev/null
hdiutil verify "$SALIDA" >/dev/null
echo "Listo: $SALIDA"
