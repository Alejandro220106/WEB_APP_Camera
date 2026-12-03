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
- **microSD de marca (A1/A2).** Como no se graba video, se escribe poco en ella.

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

`instalar.sh real` carga `mediamtx_zkteco.yml`, conecta el archivo de credenciales
a MediaMTX, aplica el firewall e instala el servicio de la app.

## 5. Verificación

| Comprobación | Comando / acción | Resultado esperado |
|---|---|---|
| Servicios | `systemctl is-active mediamtx camara-web` | `active` ×2 |
| Puertos | `sudo ss -tlnp` | 8080 abierto; 8889, 8554, 9997 solo en `127.0.0.1`; sin 9996 |
| Cámaras | `curl -s 127.0.0.1:8080/api/camaras` | `"mediamtx": true` |
| Navegador | `http://192.168.10.x:8080` desde la LAN | 4 recuadros "En vivo" |
| Remoto | `http://<ip-tailscale>:8080` | Igual que en la LAN |
| Sin grabación | `ls /var/lib/mediamtx/recordings` | No existe o vacío |

**Prueba de 24 horas** con las 4 cámaras abiertas: revisar cada tanto `htop`,
`vcgencmd measure_temp` (por debajo de 80 °C) y `vcgencmd get_throttled` (debe dar
`throttled=0x0`; otro valor indica bajo voltaje o calor). No hay mediciones publicadas
de este escenario en una Pi 4 de 2 GB: esta prueba es la que lo confirma.

**Acceso remoto:** `tailscale status` debe mostrar la conexión como *direct*. Si dice
*relay*, el video pasa por servidores DERP con ancho de banda limitado.

Con `sourceOnDemand` el estado de `/api/camaras` dice `false` mientras nadie esté mirando:
es normal, MediaMTX solo se conecta a la cámara cuando se abre la página.
