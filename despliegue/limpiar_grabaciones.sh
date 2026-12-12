#!/usr/bin/env bash
# Tope de la grabación: nada de más de 60 minutos y nunca más de 4 GB.
# Lo ejecuta galeron-limpieza.timer cada 5 min como usuario mediamtx.
set -euo pipefail
CARPETA="${1:-/var/lib/mediamtx/grabaciones}"
TOPE=$((4 * 1024 * 1024 * 1024))
[[ -d "$CARPETA" ]] || exit 0

find "$CARPETA" -type f -name '*.mp4' -mmin +60 -delete

# Si aun así se pasa (cámaras con más bitrate de lo previsto), fuera lo más viejo.
while (( $(du -sb "$CARPETA" | cut -f1) > TOPE )); do
  viejo=$(find "$CARPETA" -type f -name '*.mp4' -printf '%T@ %p\n' | sort -n | sed -n '1s/^[^ ]* //p')
  [[ -n "$viejo" ]] || break
  rm -f -- "$viejo"
done
