# Puesta en marcha en la Raspberry Pi 4

Guía para pasar de la VM de pruebas a la instalación real en el galerón.

## 1. Sistema operativo

1. Con **Raspberry Pi Imager**, grabar **Raspberry Pi OS Lite (64-bit)** en la microSD.
   En las opciones avanzadas: activar SSH **solo con llave pública**, definir usuario y
   nombre de equipo.
2. Conectar la Pi por cable al switch PoE y fijarle IP en la red de la pollera
   (`192.168.10.0/28`).
3. Actualizar: `sudo apt update && sudo apt full-upgrade -y`.

### Hardware recomendado

- **Fuente oficial de 5.1 V / 3 A (USB-C, 15 W).** Por debajo de ~4.63 V la Pi baja su
  frecuencia y la microSD puede corromperse; un cargador de teléfono no sirve.
- **Disipador como mínimo; ventilador si va en caja cerrada.** La Pi opera con
  ambiente de 0 a 50 °C y empieza a perder rendimiento a 80 °C en el SoC; el galerón
  es caluroso.
- **microSD de marca (A1/A2).** Con cámaras reales no se graba y se escribe poco; en modo `sim` se graba la última hora (~22 GB al día): para uso continuo, un USB o SSD.

## 2. MediaMTX (arm64)

Descargar el binario `linux_arm64` desde las *releases* oficiales de MediaMTX,
**verificar su SHA-256** contra el archivo `checksums.sha256` publicado y copiarlo a
`/usr/local/bin/mediamtx`. Crear el usuario `mediamtx` y el servicio igual que en la VM
(mismo `mediamtx.service` endurecido del E3).

## 3. Cámaras ZKTeco 854N22C-S7-MI

En la página web de **cada** cámara:

1. **Video → Substream:** códec **H.264** perfil **Baseline o Main, sin B-frames**
   (ni H.265 ni B-frames se reproducen por WebRTC en los navegadores), resolución
   640×360 o 1280×720, **15 fps**, CBR ~512–1024 kbps. El main stream no se usa.
   **Audio desactivado:** si la cámara lo envía en AAC, WebRTC no lo admite.
2. **Usuarios:** crear un usuario de **solo vista** con contraseña propia. La app
   nunca usa la cuenta de administrador.
3. **Red:** IP fija `192.168.10.11` … `.14`, cambiar la contraseña de admin y
   desactivar servicios que no se usan (P2P/nube, UPnP).

### Obtener la URL RTSP del substream

ZKTeco no publica la ruta RTSP de este modelo, así que **no se debe adivinar**. Dos formas
confiables:

- **Página web de la cámara:** algunos firmwares la muestran en *Red → RTSP* o
  *Configuración → Stream*.
- **ONVIF (Profile S):** con *ONVIF Device Manager* (Windows) se descubre la cámara,
  se elige el perfil del substream y se lee su **Stream URI** (`GetStreamUri`).

Probarla desde la Pi antes de seguir (debe decir `h264` y la resolución elegida):

```bash
ffprobe -rtsp_transport tcp -v error -select_streams v:0 \
  -show_entries stream=codec_name,width,height,avg_frame_rate \
  "rtsp://visor:CLAVE@192.168.10.11:554/RUTA"
```

## 4. Credenciales y despliegue

```bash
git clone https://github.com/Alejandro220106/WEB_APP_Camera.git && cd WEB_APP_Camera
sudo install -m 640 -o root -g mediamtx despliegue/.env.ejemplo /etc/mediamtx/camaras.env
sudo nano /etc/mediamtx/camaras.env      # pegar las 4 URLs probadas en el paso 3
# Con sourceOnDemand, el primer espectador espera a que MediaMTX abra la cámara
# (hasta 10 s): la app debe esperar más que eso antes de dar la negociación por perdida.
echo "GALERON_TIEMPO_ESPERA=12" | sudo tee /etc/camara-web.env
sudo bash despliegue/instalar.sh real
```

### Login (obligatorio antes de publicar en internet)

```bash
PY=/opt/camara-web/.venv/bin/python
# Hash de la contraseña: getpass la pide sin mostrarla ni dejarla en el historial.
HASH=$($PY -c "import bcrypt,getpass;print(bcrypt.hashpw(getpass.getpass('Clave: ').encode()[:72],bcrypt.gensalt()).decode())")
# Secreto FIJO de la cookie: así un reinicio o un apagón no cierra las sesiones.
SECRETO=$($PY -c "import secrets;print(secrets.token_hex(32))")
printf "GALERON_USUARIO=pollera\nGALERON_CLAVE_HASH='%s'\nGALERON_SECRETO_SESION=%s\n" \
  "$HASH" "$SECRETO" | sudo tee -a /etc/camara-web.env >/dev/null
sudo chmod 600 /etc/camara-web.env && sudo systemctl restart camara-web
```

`instalar.sh real` carga `mediamtx_zkteco.yml`, conecta el archivo de credenciales
a MediaMTX, aplica el firewall e instala el servicio de la app.

## 5. Verificación

| Comprobación | Comando / acción | Resultado esperado |
|---|---|---|
| Servicios | `systemctl is-active mediamtx camara-web` | `active` ×2 |
| Puertos | `sudo ss -tlnp` | 8080 abierto; 8889, 8554, 9997 y 9996 (solo `sim`) solo en `127.0.0.1` |
| Cámaras | `curl -s 127.0.0.1:8080/api/camaras` | `"mediamtx": true` |
| Navegador | `http://192.168.10.x:8080` desde la LAN | 4 recuadros "En vivo" |
| Remoto | `http://<ip-tailscale>:8080` | Igual que en la LAN |
| Grabación (`sim`) | `sudo find /var/lib/mediamtx/grabaciones -name '*.mp4' -mmin +66` | Vacío (nada de más de 1 h) |
| Temperatura (`sim`) | `cat /run/galeron/estado.json` | 4 zonas, hora reciente |

**Demostración:** `echo 31 | sudo tee /run/galeron/w1/forzar_2` calienta la zona 2 y
`sudo touch /run/galeron/w1/fallar_4` hace fallar el sensor 4; se deshace borrando el archivo.

**Prueba de 24 horas** con las 4 cámaras abiertas: revisar cada tanto `htop`,
`vcgencmd measure_temp` (por debajo de 80 °C) y `vcgencmd get_throttled` (debe dar
`throttled=0x0`; otro valor indica bajo voltaje o calor). No hay mediciones publicadas
de este escenario en una Pi 4 de 2 GB: esta prueba es la que lo confirma.

## 6. Acceso desde internet (Tailscale Funnel, gratis)

Funnel publica la app en `https://<nombre-de-la-pi>.<tailnet>.ts.net` con HTTPS
automático. La conexión es solo **de salida** desde la Pi: no se abre ningún puerto en
el router y funciona aunque el proveedor use CGNAT. Cualquier celular entra con el
navegador, sin instalar nada.

1. En <https://login.tailscale.com/admin> → **DNS**: activar *MagicDNS* y *HTTPS Certificates*.
2. En **Access controls**, permitir Funnel (la consola lo ofrece al correr el paso 3):
   `"nodeAttrs": [{"target": ["autogroup:member"], "attr": ["funnel"]}]`
3. En la Pi:

```bash
sudo tailscale funnel --bg 8080   # --bg: queda guardado y vuelve solo tras reiniciar
tailscale funnel status           # muestra la dirección pública https://...ts.net
```

Para retirarlo: `sudo tailscale funnel --https=443 off`.

**Qué ve quien entra por Funnel:** el login y, tras entrar, el mosaico por **LL-HLS**
(WebRTC no atraviesa el túnel). En la LAN se sigue usando `http://192.168.10.x:8080` con
WebRTC; como ahí no hay HTTPS, para iniciar sesión desde la LAN se agrega
`GALERON_COOKIE_SEGURA=false` en `/etc/camara-web.env`.

**Ancho de banda:** cada persona mirando consume ~2 Mbps de **subida** del galerón
(4 cámaras × ~500 kbps). Funnel no publica un límite fijo, pero no es para mucho
tráfico: probar con 2–3 celulares a la vez en el entorno real, y medir ahí el atraso
(en la VM saturada fue de 7–8 s).

**Verificar desde datos móviles** (wifi apagado): abrir la dirección `.ts.net`, entrar
y ver las 4 cámaras "En vivo". `curl -sI https://<dirección>.ts.net/api/salud` debe
responder `200` sin login (lo usa Uptime Kuma).

**Acceso remoto (equipos del tailnet):** `tailscale status` debe mostrar la conexión como *direct*. Si dice
*relay*, el video pasa por servidores DERP con ancho de banda limitado.

Con `sourceOnDemand` el estado de `/api/camaras` dice `false` mientras nadie esté mirando:
es normal, MediaMTX solo se conecta a la cámara cuando se abre la página.
