#!/usr/bin/env bash
# instalar.sh — Instala o actualiza "Galerón en vivo" en la VM o en la Raspberry Pi.
#
# Uso (desde la raíz del repositorio):   sudo bash despliegue/instalar.sh sim|real
#   sim  → VM de pruebas: cámaras simuladas (mediamtx_vivo.yml)
#   real → Raspberry Pi 4: cámaras ZKTeco (mediamtx_zkteco.yml)
#
# Es idempotente: se puede correr las veces que haga falta (por ejemplo, tras
# cada "git pull") y deja el sistema en el mismo estado final.
#
# Solo en la VM, desde la laptop (PowerShell), redirigir el puerto de la app:
#   & 'C:\Program Files\Oracle\VirtualBox\VBoxManage.exe' controlvm OrangePi-Sim `
#       natpf1 "app,tcp,127.0.0.1,8080,,8080"
set -euo pipefail   # cualquier error detiene el script; nada queda a medias en silencio

MODO="${1:-}"
case "$MODO" in
  sim)  CONFIG_MEDIAMTX="despliegue/mediamtx_vivo.yml" ;;
  real) CONFIG_MEDIAMTX="despliegue/mediamtx_zkteco.yml" ;;
  *)    echo "Uso: sudo bash despliegue/instalar.sh sim|real" >&2; exit 1 ;;
esac
[[ $EUID -eq 0 ]] || { echo "Ejecutar con sudo." >&2; exit 1; }
[[ -f app/main.py ]] || { echo "Ejecutar desde la raíz del repositorio." >&2; exit 1; }
[[ -f "$CONFIG_MEDIAMTX" ]] || { echo "Falta $CONFIG_MEDIAMTX" >&2; exit 1; }

DESTINO=/opt/camara-web
echo "==> 1/5 Paquetes y usuario de sistema"
apt-get update -qq
apt-get install -y -qq python3-venv rsync curl >/dev/null
# Usuario sin shell ni home: si alguien comprometiera la app, no obtiene una sesión.
id camara-web &>/dev/null || useradd --system --no-create-home --shell /usr/sbin/nologin camara-web
id galeron-temp &>/dev/null || useradd --system --no-create-home --shell /usr/sbin/nologin galeron-temp

echo "==> 2/5 Código y entorno virtual en $DESTINO"
mkdir -p "$DESTINO"
# --delete: lo que se borró del repo también desaparece del servidor.
rsync -a --delete --exclude ".venv" --exclude "__pycache__" \
  app temperatura requirements.txt despliegue/limpiar_grabaciones.sh "$DESTINO/"
[[ -d "$DESTINO/.venv" ]] || python3 -m venv "$DESTINO/.venv"
"$DESTINO/.venv/bin/pip" install -q --upgrade pip
"$DESTINO/.venv/bin/pip" install -q -r "$DESTINO/requirements.txt"
# El código pertenece a root y nadie más puede escribirlo: aunque alguien comprometiera
# la app (que corre como camara-web), no podría modificar su propio código.
chown -R root:root "$DESTINO" && chmod -R go-w "$DESTINO"

echo "==> 3/5 MediaMTX ($MODO)"
install -m 644 "$CONFIG_MEDIAMTX" /etc/mediamtx/mediamtx.yml
if [[ $MODO == real ]]; then
  # Las URLs RTSP con credenciales viven fuera del repo, legibles solo por mediamtx.
  [[ -f /etc/mediamtx/camaras.env ]] || {
    echo "Falta /etc/mediamtx/camaras.env (ver despliegue/.env.ejemplo)" >&2; exit 1; }
  chown root:mediamtx /etc/mediamtx/camaras.env && chmod 640 /etc/mediamtx/camaras.env
  # "Drop-in" de systemd: agrega el EnvironmentFile sin tocar mediamtx.service.
  mkdir -p /etc/systemd/system/mediamtx.service.d
  cat > /etc/systemd/system/mediamtx.service.d/camaras.conf <<'CONF'
[Service]
EnvironmentFile=/etc/mediamtx/camaras.env
CONF
fi
if [[ $MODO == sim ]]; then
  # Carpeta /var/lib/mediamtx escribible por el servicio, para la grabación.
  mkdir -p /etc/systemd/system/mediamtx.service.d
  printf '[Service]\nStateDirectory=mediamtx\nStateDirectoryMode=0750\n' \
    > /etc/systemd/system/mediamtx.service.d/grabacion.conf
fi
# Recargar ANTES de reiniciar: si no, los "drop-in" recién escritos no se aplican.
systemctl daemon-reload
systemctl restart mediamtx

echo "==> 4/5 Firewall (se valida ANTES de aplicar)"
nft -c -f despliegue/nftables.conf
install -m 644 despliegue/nftables.conf /etc/nftables.conf
systemctl reload nftables          # reload, nunca restart (borraría las reglas de Tailscale)

echo "==> 5/5 Servicio camara-web"
install -m 644 despliegue/camara-web.service /etc/systemd/system/camara-web.service
systemctl daemon-reload
systemctl enable --now camara-web
systemctl restart camara-web

echo "==> Temperatura y limpieza de grabaciones"
for unidad in galeron-limpieza.service galeron-limpieza.timer; do
  install -m 644 "despliegue/$unidad" "/etc/systemd/system/$unidad"
done
if [[ $MODO == sim ]]; then
  install -m 644 despliegue/galeron-temp.service /etc/systemd/system/galeron-temp.service
  systemctl daemon-reload
  systemctl enable galeron-temp
  systemctl restart galeron-temp     # restart: toma el código nuevo al actualizar
else
  # Con hardware real no se muestran datos inventados.
  systemctl disable --now galeron-temp 2>/dev/null || true
  systemctl daemon-reload
fi
systemctl enable --now galeron-limpieza.timer

if [[ $MODO == sim ]]; then
  echo "==> Comprobando que se esté grabando (puede tardar unos segundos)"
  for intento in $(seq 30); do
    curl -fsS "http://127.0.0.1:9996/list?path=cam1" >/dev/null 2>&1 && break
    [[ $intento -lt 30 ]] || { echo "No hay grabación: journalctl -u mediamtx" >&2; exit 1; }
    sleep 1
  done
fi

# Espera hasta 15 s a que la app responda.
for _ in $(seq 15); do
  if curl -fsS http://127.0.0.1:8080/api/salud >/dev/null; then
    echo "Listo: http://<ip-de-la-pi>:8080"; exit 0
  fi
  sleep 1
done
echo "La app no respondió. Revisar: journalctl -u camara-web -n 50" >&2
exit 1
