# Galerón en vivo · Pollera El Gallón

Aplicación web para ver las 4 cámaras del galerón y la temperatura de sus 4 zonas,
pensada para que la use el dueño desde su celular (letra y botones grandes).

**Tres pestañas:**
- **Cámaras:** 2 en vivo y "Ver cámaras 3 y 4" (en computadora y en el .exe, las 4). Tocar una
  la amplía, con zoom por pellizco o doble toque; "Cerrar" o el botón atrás vuelven.
- **Temperatura:** 4 zonas con su ventilador (encendido arriba de 28 °C). Si no hay un dato
  reciente dice "Sin datos", nunca "Todo bien".
- **Grabado:** la última hora de cada cámara ("¿Hace cuánto?": 2 a 45 minutos).

**En modo de pruebas** (`instalar.sh sim`) las cámaras y los sensores son simulados y se graba
la última hora (unos 0.9 GB; 22 GB escritos al día). **Con las cámaras reales** (`real`) no se
graba y la temperatura aparece "Sin datos" hasta conectar los sensores.

**Desde internet:** Tailscale Funnel + login. En el celular, "Agregar a la pantalla de inicio"
la deja como una app.

> **¿Prefiere una app de escritorio?** Ver [escritorio/README.md](escritorio/README.md):
> `GaleronEnVivo.exe` muestra las cámaras en su propia ventana, sin navegador.

## Arquitectura

```
Celular por internet ── HTTPS (Tailscale Funnel, *.ts.net) ──┐
Navegador en la LAN ─── HTTP :8080 ──────────────────────────┤
                                                             ▼
FastAPI (esta aplicación: login + proxy WHEP + proxy LL-HLS)
   │  127.0.0.1:8889 WHEP (LAN)   │  127.0.0.1:8888 LL-HLS (internet)
   ▼                              ▼
MediaMTX ──── video WebRTC (ICE :8189 UDP/TCP) ────► Navegador en la LAN
   ▲
   │  RTSP (substream H.264)
4 cámaras ZKTeco 854N22C-S7-MI (PoE)
```

- **FastAPI** sirve la página y actúa como *proxy* de la señalización WHEP. El navegador
  nunca habla con MediaMTX para negociar, y solo se aceptan las cámaras de la lista blanca.
- **El video no pasa por Python**: una vez negociada la conexión, los paquetes viajan
  directo de MediaMTX al navegador. La Raspberry Pi casi no gasta CPU en la aplicación.
- **Dos transportes de video:** en la LAN (http) WebRTC, ~0.2 s de atraso; por internet
  (https vía Funnel, que solo deja pasar HTTPS) LL-HLS a través del proxy de la app, que
  exige sesión. En la VM saturada el HLS llegó con ~7–8 s de atraso; falta medirlo en la Pi.
  `?hls=1` en la dirección fuerza HLS dentro de la LAN para diagnosticar.
- **H.264 obligatorio** en el substream de las cámaras: los navegadores no reproducen
  H.265 por WebRTC de forma confiable.

## Hardware

| Equipo | Función |
|---|---|
| Raspberry Pi 4 Modelo B (Raspberry Pi OS Lite 64-bit) | Ejecuta MediaMTX y esta aplicación |
| 4× ZKTeco 854N22C-S7-MI (4 MP, PoE 802.3af, IP67) | Cámaras del galerón |
| Switch TP-Link TL-SG1008P (PoE) | Alimenta y conecta las cámaras |

Para pruebas se usa una VM Debian 12 que publica 4 cámaras simuladas con `ffmpeg`.

## Seguridad

- **Login obligatorio** (usuario + contraseña con hash bcrypt, cookie firmada HttpOnly/Secure
  que se renueva sola: en la práctica se entra una vez por celular). Tras 5 intentos fallidos
  la IP queda bloqueada 15 min.
- **Acceso desde internet por Tailscale Funnel** (`https://<equipo>.<tailnet>.ts.net`): HTTPS
  automático, sin abrir puertos en el router y compatible con CGNAT. Por ahí el video viaja como
  LL-HLS; dentro de la LAN sigue siendo WebRTC (~0.2 s).
- El firewall (`nftables`) solo deja entrar a la LAN de la pollera o por **Tailscale**.
- MediaMTX escucha solo en `127.0.0.1` (WebRTC 8889, API 9997); hacia la red solo se
  abren el **8080** (app) y el **8189** (medios WebRTC).
- Las URLs RTSP con credenciales de las cámaras viven en un `.env` que **no** se sube al repo.
- La documentación interactiva de FastAPI (`/docs`) está desactivada.

## Cómo ejecutar el proyecto, paso a paso

Hay tres formas de ejecutarlo. Elija según lo que necesite:

| Quiero… | Camino | Dirección |
|---|---|---|
| Ver la app funcionando o mostrarla | **A. Usar la VM de pruebas** | http://127.0.0.1:8080 |
| Cambiar código y ver el resultado al instante | **B. Correr el código en Windows** | http://127.0.0.1:8081 |
| Instalarla en el galerón | **C. Raspberry Pi 4** | [despliegue/RASPBERRY.md](despliegue/RASPBERRY.md) |

### Requisitos

| Requisito | Para qué | Camino |
|---|---|---|
| VirtualBox + VM **OrangePi-Sim** | Simula la Raspberry Pi: corre MediaMTX con 4 cámaras falsas y la app | A y B |
| Navegador Edge, Chrome o Firefox | Reproduce el video con WebRTC | A y B |
| Python **3.11+** | Versión de Raspberry Pi OS Bookworm: lo que funcione aquí funciona allá | B |
| Git | Clonar y versionar el código | B |
| Llave SSH `id_pollera` | Entrar a la VM sin contraseña y abrir el túnel del paso B3 | B |

### A. Usar la VM de pruebas

1. **Encender la VM.** En PowerShell:
   ```powershell
   & 'C:\Program Files\Oracle\VirtualBox\VBoxManage.exe' startvm OrangePi-Sim --type headless
   ```
   *Por qué:* la VM hace el papel de la Raspberry Pi. `headless` la enciende sin abrir su
   ventana, porque no se necesita su pantalla.
2. **Esperar unos 40 segundos.** *Por qué:* al arrancar, systemd levanta MediaMTX,
   que lanza un `ffmpeg` por cámara, y luego la app (`camara-web`). Todo es automático.
3. **Abrir http://127.0.0.1:8080.** *Por qué:* VirtualBox redirige el puerto 8080 de la
   laptop al 8080 de la VM, y **solo** en `127.0.0.1`: nadie más en la red Wi-Fi lo ve.
4. **Comprobar:** los 4 recuadros dicen **"En vivo"** y http://127.0.0.1:8080/api/salud
   responde `"estado":"ok"`. Con login activo, primero aparece la pantalla de acceso.
5. **Desde el celular (opcional):** la VM publica la app con Funnel en su dirección
   `https://….ts.net` (ver `tailscale funnel status` dentro de la VM). En la VM,
   `/etc/camara-web.env` lleva `GALERON_COOKIE_SEGURA=false` porque la laptop entra por http.

> La VM tiene **1 CPU** y ya trabaja al límite codificando las 4 cámaras falsas. Abra
> **una sola** ventana a la vez: varias pestañas o ventanas la saturan y las cámaras
> pasan a "Sin señal". La Raspberry Pi real no codifica video (las cámaras ya lo
> entregan en H.264), así que no tiene esta limitación.

### B. Correr el código en Windows

1. **Clonar el repositorio y crear el entorno virtual:**
   ```powershell
   git clone https://github.com/Alejandro220106/WEB_APP_Camera.git
   cd WEB_APP_Camera
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements-dev.txt
   ```
   *Por qué:* el entorno virtual aísla las dependencias del proyecto (con versiones fijas)
   de las demás instalaciones de Python del equipo. `requirements-dev.txt` incluye las
   de producción más las de pruebas (`pytest`, `respx`, `ruff`).
2. **Encender la VM** (pasos A1 y A2). *Por qué:* de ella sale el video; la app solo
   negocia las conexiones.
3. **Abrir un túnel SSH hacia MediaMTX** y dejar esa ventana abierta:
   ```powershell
   ssh -i C:\Users\Alejandro\E3_Pollera\vm\id_pollera -p 2222 -N -L 18889:127.0.0.1:8889 -L 19997:127.0.0.1:9997 pollera@127.0.0.1
   ```
   *Por qué:* por seguridad, MediaMTX solo escucha dentro de la VM (`127.0.0.1`). El túnel
   lleva, cifrados, los puertos 18889 y 19997 de la laptop al WebRTC (8889) y a la API
   (9997) de la VM. `-N` indica que no se abre una terminal, solo el túnel.
4. **En otra ventana, arrancar la app apuntando al túnel:**
   ```powershell
   .venv\Scripts\activate
   $env:GALERON_MEDIAMTX_WEBRTC_URL = "http://127.0.0.1:18889"
   $env:GALERON_MEDIAMTX_API_URL = "http://127.0.0.1:19997"
   uvicorn app.main:app --port 8081 --reload
   ```
   *Por qué:* las variables `GALERON_*` cambian la configuración sin tocar el código. Se
   usa el **8081** porque el 8080 ya lo ocupa la VM. `--reload` reinicia la app cada vez
   que se guarda un archivo.
5. **Abrir http://127.0.0.1:8081** y cerrar la pestaña del paso A, para no saturar la VM.
6. **Antes de cada commit:**
   ```powershell
   ruff check .
   pytest
   ```
   *Por qué:* `ruff` detecta errores y problemas de estilo y seguridad; `pytest` corre
   las pruebas con un MediaMTX simulado, así que no necesita la VM y tarda un segundo.

### Llevar los cambios a la VM

La VM no tiene Git, así que se copia una "foto" del código y se reinstala:

```powershell
git archive --format=tar.gz -o galeron.tgz HEAD
scp -i C:\Users\Alejandro\E3_Pollera\vm\id_pollera -P 2222 galeron.tgz pollera@127.0.0.1:/tmp/
ssh -i C:\Users\Alejandro\E3_Pollera\vm\id_pollera -p 2222 pollera@127.0.0.1
```

Dentro de la VM:

```bash
rm -rf ~/WEB_APP_Camera && mkdir ~/WEB_APP_Camera && tar -xzf /tmp/galeron.tgz -C ~/WEB_APP_Camera
cd ~/WEB_APP_Camera && sudo bash despliegue/instalar.sh sim
```

*Por qué:* `git archive` empaqueta solo lo que está en el último commit (sin `.venv` ni
archivos sueltos). `instalar.sh` es idempotente: se puede repetir sin miedo, y valida el
firewall antes de aplicarlo.

### C. Raspberry Pi 4

Ver [despliegue/RASPBERRY.md](despliegue/RASPBERRY.md): sistema, MediaMTX, configuración
de las cámaras ZKTeco, credenciales, login, Tailscale Funnel y verificación.

**Plan para el entorno real:** la configuración final se hará en la Raspberry Pi con las
4 cámaras cableadas punto a punto, administrándola de forma remota por SSH a través de
**Tailscale** (la Pi se une al tailnet desde el primer arranque). Ahí quedan pendientes:
rutas RTSP reales de cada ZKTeco, pruebas de estrés (cortes de luz, red y cámara, varios
espectadores), atraso de LL-HLS, ancho de banda de subida y temperatura de la Pi.

## Configuración

Variables de entorno (o archivo `.env`) con el prefijo `GALERON_`:

| Variable | Valor por defecto | Para qué sirve |
|---|---|---|
| `GALERON_MEDIAMTX_WEBRTC_URL` | `http://127.0.0.1:8889` | Servidor WebRTC/WHEP de MediaMTX |
| `GALERON_MEDIAMTX_API_URL` | `http://127.0.0.1:9997` | API de MediaMTX (estado de cámaras) |
| `GALERON_TIEMPO_ESPERA` | `5.0` | Segundos máximos de espera a MediaMTX |
| `GALERON_MEDIAMTX_HLS_URL` | `http://127.0.0.1:8888` | Servidor LL-HLS de MediaMTX (internet) |
| `GALERON_LOGIN_ACTIVO` | `true` | Exigir inicio de sesión |
| `GALERON_USUARIO` | `pollera` | Usuario del login |
| `GALERON_CLAVE_HASH` | *(vacío = nadie entra)* | Hash bcrypt de la contraseña |
| `GALERON_SECRETO_SESION` | *(aleatorio al arrancar)* | Firma de la cookie; fijarlo para que un reinicio no cierre sesiones |
| `GALERON_SESION_DIAS` | `400` | Vigencia de la sesión (se renueva en cada visita) |
| `GALERON_COOKIE_SEGURA` | `true` | Cookie solo por HTTPS; `false` para entrar por http en la LAN |
| `GALERON_TITULO` | `Galerón en vivo · Pollera El Gallón` | Título de la página |

## Calidad

```bash
ruff check .
pytest
```

## Operación (Raspberry Pi / VM)

| Tarea | Comando |
|---|---|
| Ver el registro en vivo | `journalctl -u camara-web -f` |
| Solo advertencias y errores | `journalctl -u camara-web -p warning --since today` |
| Reiniciar la app | `sudo systemctl restart camara-web` |
| Estado general | `curl -s 127.0.0.1:8080/api/salud` |
| Actualizar a la última versión | `git pull && sudo bash despliegue/instalar.sh real` |

Cada negociación deja una línea `negociacion cam=cam1 estado=201 duracion_ms=…`.
Duraciones altas de forma sostenida indican una Raspberry Pi saturada o una cámara lenta.

**Monitoreo externo (Uptime Kuma):** monitor HTTP a `http://<ip>:8080/api/salud`.
Responde **200** si la app y MediaMTX funcionan y **503** si MediaMTX no contesta.
`camaras_listas` es informativo: con `sourceOnDemand` vale 0 mientras nadie mira.

### Problemas comunes

| Síntoma | Causa probable | Qué revisar |
|---|---|---|
| Recuadro en "Sin señal" | Cámara apagada o URL RTSP errónea | `journalctl -u mediamtx -n 50` y `ffprobe` de su URL |
| Todos en "Sin señal" | MediaMTX caído | `systemctl status mediamtx` |
| La página no carga | App caída o firewall | `systemctl status camara-web`, `sudo nft list ruleset` |
| "Conectando…" eterno desde fuera | Puerto 8189 bloqueado | Regla del 8189 en `nftables.conf` |
| Por Funnel vuelve siempre al login | Cookie sin HTTPS o secreto cambiante | `GALERON_SECRETO_SESION` fijo en `/etc/camara-web.env` |
| La página `.ts.net` no abre | Funnel apagado | `tailscale funnel status`; `sudo tailscale funnel --bg 8080` |
| No gira ni pasa a pantalla completa | iPhone/Safari no lo permite | Normal: se amplía igual; girar el celular a mano |
