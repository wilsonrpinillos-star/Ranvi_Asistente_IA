#!/bin/bash
# Construye "Ranvi_Asistente_IA.app" (sin Xcode: solo las herramientas de línea de comandos de Apple).
# Uso: ./construir_app.sh [carpeta_destino]     (por defecto /Applications; si no se puede escribir, ~/Applications)
# Firma siempre con el mismo certificado local (ver paso 4): macOS conserva los permisos de carpetas entre versiones.
set -euo pipefail
AQUI="$(cd "$(dirname "$0")" && pwd)"
NOMBRE="Ranvi_Asistente_IA"
ANTERIOR="Ranvi Asistente"      # nombre con el que se instaló antes: se aparta para no tener dos copias
EJEC="Ranvi"
# Identificador, certificado y carpeta de datos son internos y NO cambian aunque cambie el nombre de la app:
# macOS asocia a ellos los permisos ya concedidos (carpetas, Calendario, Mail).
# Por defecto se usan nombres neutros. Si ya tenías una versión instalada con otros, ponlos en construir.local.env (no se
# publica) para conservar los permisos concedidos; ver construir.local.env.ejemplo.
ID="com.ranvi.asistente"
CN="Ranvi Asistente (firma local)"
DATOS_NOMBRE="Ranvi_Asistente_IA"
# RANVI_PUBLICO=1: compilación para repartir (identidad neutra, sin rutas ni configuración tuyas, firma ad hoc)
if [ -z "${RANVI_PUBLICO:-}" ] && [ -f "$AQUI/construir.local.env" ]; then . "$AQUI/construir.local.env"; fi
VERSION="$(cat "$AQUI/VERSION" 2>/dev/null || echo 1.0.0)"
CASA_PLIST=""
[ -z "${RANVI_PUBLICO:-}" ] && [ -f "$AQUI/reglas.json" ] && CASA_PLIST="<key>RanviCasa</key><string>$AQUI</string>"   # solo para copiar una configuración anterior
if [ -n "${1:-}" ]; then DEST="$1"; elif [ -w /Applications ]; then DEST="/Applications"; else DEST="$HOME/Applications"; fi
APP="$DEST/$NOMBRE.app"
COMPILACION="$(date +%Y%m%d.%H%M)"      # número de compilación: la ventana y el registro lo muestran
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

# Antes de compilar, las pruebas del motor: si alguna falla, no se instala nada.
if [ -x "$AQUI/probar.sh" ] && [ -z "${RANVI_SIN_PRUEBAS:-}" ]; then
  echo "0/5 Pruebas del motor"
  "$AQUI/probar.sh" --rapido
fi

echo "1/5 Icono"
swiftc -O "$AQUI/host/pruebas/icono/main.swift" "$AQUI/host/Personaje.swift" "$AQUI/host/RanviTrazos.swift" "$AQUI/host/PersonajeLab.swift" "$AQUI/host/RanviLabTrazos.swift" -o "$TMP/icono" -framework SwiftUI -framework AppKit
"$TMP/icono" "$TMP/icono_1024.png" >/dev/null
IS="$TMP/AppIcon.iconset"; mkdir "$IS"
for t in 16 32 128 256 512; do
  sips -z $t $t "$TMP/icono_1024.png" --out "$IS/icon_${t}x${t}.png" >/dev/null
  sips -z $((t*2)) $((t*2)) "$TMP/icono_1024.png" --out "$IS/icon_${t}x${t}@2x.png" >/dev/null
done
iconutil -c icns "$IS" -o "$TMP/AppIcon.icns"

echo "2/5 Compilando la ventana nativa, la isla del notch y la vigilancia (Swift)"
swiftc -O "$AQUI"/host/{Modelo,Geometria,Personaje,RanviTrazos,PersonajeLab,RanviLabTrazos,IslaVista,Isla,Vigilante,Fuentes,Llavero}.swift "$AQUI/host/main.swift" -o "$TMP/$EJEC" \
  -framework Cocoa -framework WebKit -framework SwiftUI -framework ServiceManagement -framework EventKit -framework Security
swiftc -O "$AQUI/host/extraer_texto/main.swift" -o "$TMP/extraer_texto" -framework PDFKit

echo "3/5 Ensamblando la app"
B="$TMP/$NOMBRE.app"
mkdir -p "$B/Contents/MacOS" "$B/Contents/Resources"
cp "$TMP/$EJEC" "$B/Contents/MacOS/$EJEC"
cp "$TMP/AppIcon.icns" "$B/Contents/Resources/AppIcon.icns"
cp "$TMP/extraer_texto" "$B/Contents/Resources/extraer_texto"
# copia de respaldo del motor dentro de la app (se usa solo si la carpeta Herramientas no existe)
mkdir -p "$B/Contents/Resources/engine"
cp -R "$AQUI/engine/." "$B/Contents/Resources/engine/"
find "$B/Contents/Resources/engine" -name "__pycache__" -prune -exec rm -rf {} + 2>/dev/null || true
cat > "$B/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>$NOMBRE</string>
  <key>CFBundleDisplayName</key><string>$NOMBRE</string>
  <key>CFBundleIdentifier</key><string>$ID</string>
  <key>CFBundleExecutable</key><string>$EJEC</string>
  <key>CFBundleIconFile</key><string>AppIcon</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>$VERSION</string>
  <key>CFBundleVersion</key><string>$COMPILACION</string>
  $CASA_PLIST
  <key>LSMinimumSystemVersion</key><string>13.0</string>
  <key>LSApplicationCategoryType</key><string>public.app-category.productivity</string>
  <key>NSHighResolutionCapable</key><true/>
  <key>LSMultipleInstancesProhibited</key><true/>
  <key>NSAppTransportSecurity</key><dict><key>NSAllowsLocalNetworking</key><true/></dict>
  <key>NSDocumentsFolderUsageDescription</key><string>Ranvi guarda aquí, en las carpetas que correspondan, los documentos que decides conservar.</string>
  <key>NSDownloadsFolderUsageDescription</key><string>Ranvi revisa tus Descargas para proponerte dónde guardar cada documento.</string>
  <key>NSDesktopFolderUsageDescription</key><string>Ranvi revisa tu Escritorio para proponerte dónde guardar cada documento.</string>
  <key>NSCalendarsUsageDescription</key><string>Ranvi mira tu Calendario para avisarte de entregas y plazos. No modifica nada y no sale de tu Mac.</string>
  <key>NSCalendarsFullAccessUsageDescription</key><string>Ranvi mira tu Calendario para avisarte de entregas y plazos. No modifica nada y no sale de tu Mac.</string>
  <key>NSAppleEventsUsageDescription</key><string>Ranvi lee los correos recientes de Mail para encontrar plazos y correos por responder. No envía ni borra nada y no sale de tu Mac.</string>
</dict></plist>
PLIST
plutil -lint "$B/Contents/Info.plist" >/dev/null

if [ -n "${RANVI_PUBLICO:-}" ]; then
  echo "4/5 Firma ad hoc (compilación para repartir: quien la reciba debe abrirla la primera vez con clic derecho → Abrir)"
  codesign --force --deep --sign - --identifier "$ID" "$B"
  codesign --verify --deep --strict "$B"
else
echo "4/5 Firmando con el certificado local de la app (siempre el mismo: macOS conserva los permisos)"
# Certificado autofirmado propio, en un llavero exclusivo (no toca tu llavero de inicio de sesión).
# Como la identidad no cambia entre versiones, macOS no vuelve a pedir acceso a Documentos/Escritorio/Descargas.
FIRMA_DIR="$HOME/Library/Application Support/$DATOS_NOMBRE/firma"
KC="$FIRMA_DIR/organizador-firma.keychain-db"
if [ ! -f "$KC" ]; then
  echo "   creando el certificado local (solo la primera vez)"
  mkdir -p "$FIRMA_DIR"; chmod 700 "$FIRMA_DIR"
  openssl rand -hex 24 > "$FIRMA_DIR/clave_llavero"; chmod 600 "$FIRMA_DIR/clave_llavero"
  T="$TMP/cert"; mkdir -p "$T"
  cat > "$T/ext.cnf" <<CNF
[req]
distinguished_name=dn
x509_extensions=ext
prompt=no
[dn]
CN=$CN
[ext]
basicConstraints=critical,CA:false
keyUsage=critical,digitalSignature
extendedKeyUsage=critical,codeSigning
CNF
  openssl req -x509 -newkey rsa:2048 -nodes -days 7300 -keyout "$T/clave.pem" -out "$T/cert.pem" -config "$T/ext.cnf" 2>/dev/null
  openssl pkcs12 -export -inkey "$T/clave.pem" -in "$T/cert.pem" -out "$T/firma.p12" -passout pass:ranvi 2>/dev/null
  security create-keychain -p "$(cat "$FIRMA_DIR/clave_llavero")" "$KC"
  security set-keychain-settings "$KC"                      # sin bloqueo automático
  security import "$T/firma.p12" -k "$KC" -P ranvi -T /usr/bin/codesign >/dev/null
  security set-key-partition-list -S apple-tool:,apple:,codesign: -s -k "$(cat "$FIRMA_DIR/clave_llavero")" "$KC" >/dev/null
  rm -rf "$T"
fi
security unlock-keychain -p "$(cat "$FIRMA_DIR/clave_llavero")" "$KC"
# por huella: el certificado es autofirmado (no «de confianza»), así que codesign no lo encuentra por nombre
HUELLA="$(security find-identity "$KC" | awk -v cn="\"$CN\"" 'index($0, cn) {print $2; exit}')"
[ -n "$HUELLA" ] || { echo "No encuentro el certificado local en $KC"; exit 1; }
# codesign solo busca en la lista de llaveros del usuario: se añade el de firma un momento y se deja todo como estaba
LLAVEROS="$(security list-keychains -d user | tr -d '"' | xargs)"
restaurar_llaveros() { security list-keychains -d user -s $LLAVEROS; }
trap 'restaurar_llaveros; rm -rf "$TMP"' EXIT
security list-keychains -d user -s $LLAVEROS "$KC"
codesign --force --deep --sign "$HUELLA" --identifier "$ID" "$B"
restaurar_llaveros
codesign --verify --deep --strict "$B"
fi

echo "5/5 Instalando en $DEST"
mkdir -p "$DEST"
if [ -e "$APP" ]; then
  mkdir -p "$AQUI/dist/anteriores"
  echo "   (ya existía una versión: se guarda en dist/anteriores para no ensuciar la carpeta de aplicaciones)"
  mv "$APP" "$AQUI/dist/anteriores/$NOMBRE $(date +%Y%m%d_%H%M%S).app"
fi
if [ -e "$DEST/$ANTERIOR.app" ]; then
  mkdir -p "$AQUI/dist/anteriores"
  echo "   (la app con el nombre anterior, «$ANTERIOR», se guarda en dist/anteriores)"
  mv "$DEST/$ANTERIOR.app" "$AQUI/dist/anteriores/$ANTERIOR $(date +%Y%m%d_%H%M%S).app"
fi
cp -R "$B" "$APP"
mkdir -p "$AQUI/dist"
if [ -n "${RANVI_PUBLICO:-}" ]; then ZIP="$AQUI/dist/Ranvi_Asistente_IA-$VERSION-mac.zip"; else
  ZIP="$AQUI/dist/Ranvi_Asistente_IA.zip"; rm -f "$AQUI/dist/Ranvi_Asistente.zip"; fi
rm -f "$ZIP"
ditto -c -k --keepParent "$APP" "$ZIP"
echo "Listo: $APP"
echo "Copia comprimida: $ZIP"
