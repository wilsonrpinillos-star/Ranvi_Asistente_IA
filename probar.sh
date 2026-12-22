#!/bin/bash
# Ejecuta TODAS las pruebas de Ranvi_Asistente_IA con un solo comando.
#   ./probar.sh            pruebas del motor (Python) + comprobación de tipos del Swift
#   ./probar.sh --rapido   solo las del motor (lo usa construir_app.sh antes de compilar)
# Termina con código distinto de 0 si algo falla.
set -u
AQUI="$(cd "$(dirname "$0")" && pwd)"
cd "$AQUI"
RAPIDO=0; [ "${1:-}" = "--rapido" ] && RAPIDO=1
fallos=0; total=0
# Las pruebas NUNCA tocan tus datos reales: todo lo que no fijen ellas va a una carpeta temporal que se borra al terminar.
RANVI_DATOS="$(mktemp -d)"; export RANVI_DATOS
trap 'rm -rf "$RANVI_DATOS"' EXIT
for t in tests/test_*.py; do
  total=$((total+1))
  if salida=$(python3 -B "$t" 2>&1); then
    printf "  ok      %s\n" "$t"
  else
    fallos=$((fallos+1)); printf "  FALLA   %s\n" "$t"; echo "$salida" | tail -25 | sed 's/^/          /'
  fi
done
if [ "$RAPIDO" = 0 ]; then
  total=$((total+1))
  if salida=$(swiftc -typecheck host/{Modelo,Geometria,Personaje,RanviTrazos,PersonajeLab,RanviLabTrazos,IslaVista,Isla,Vigilante,Fuentes,Llavero}.swift host/main.swift -framework Cocoa -framework EventKit -framework ServiceManagement 2>&1) && ! echo "$salida" | grep -q "error:"; then
    printf "  ok      Swift (tipos)\n"
  else
    fallos=$((fallos+1)); printf "  FALLA   Swift (tipos)\n"; echo "$salida" | grep "error:" | head -20 | sed 's/^/          /'
  fi
fi
echo
if [ "$fallos" -eq 0 ]; then echo "Todo en verde ($total grupos)."; else echo "$fallos de $total grupos fallan."; exit 1; fi
