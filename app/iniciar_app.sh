#!/usr/bin/env bash
# Abre la app de la boya con un clic (Linux). Lo llama el acceso directo del escritorio.
# - Si la app ya está corriendo, solo abre el navegador.
# - Si no, busca el puerto de la estación (/dev/ttyUSB*), arranca la app y abre el navegador.
# Cerrar esta ventana (o Ctrl+C) detiene la app.
set -u
APP="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
URL="http://localhost:8080"
cd "$APP" || exit 1

abrir_navegador() {
  for _ in $(seq 1 60); do
    curl -s -o /dev/null "$URL" && { xdg-open "$URL" >/dev/null 2>&1; return; }
    sleep 0.5
  done
  echo "La app no respondió en $URL"
}

if curl -s -o /dev/null "$URL"; then
  echo "La app ya está abierta: abriendo $URL"
  xdg-open "$URL" >/dev/null 2>&1
  sleep 2
  exit 0
fi

echo "=== App de la boya de oleaje ==="
puertos=(/dev/ttyUSB*)
while [ ! -e "${puertos[0]}" ]; do
  echo "No hay estación conectada (/dev/ttyUSB*). Conéctela por USB... (Ctrl+C para salir)"
  sleep 3
  puertos=(/dev/ttyUSB*)
done
PUERTO="${puertos[0]}"
[ "${#puertos[@]}" -gt 1 ] && echo "Hay varios puertos (${puertos[*]}); se usa $PUERTO. Deje conectada solo la estación."
echo "Estación en $PUERTO"
echo "La app se abre en el navegador: $URL"
echo "Desde el celular (misma red WiFi): http://$(hostname -I | awk '{print $1}'):8080"
echo "NO cierre esta ventana mientras use la app."
echo

abrir_navegador &
exec .venv/bin/python -m boya_app --puerto "$PUERTO"
