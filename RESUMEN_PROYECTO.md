# Resumen del proyecto · Galerón en vivo (Pollera El Gallón)

Estado al 5 de diciembre de 2026 · Repositorio: `Alejandro220106/WEB_APP_Camera` (37 commits en `main`)

## 1. Qué es

Aplicación web con las 4 cámaras del galerón **en vivo**, la temperatura de 4 zonas y la última
hora grabada (solo en modo de pruebas; con cámaras reales no se graba). Interfaz de tres pestañas
con letra grande para el dueño; las secciones siguientes recogen la historia anterior.
Se ve desde la red local (LAN), desde la app de escritorio de Windows y, desde el 5/12, desde
**cualquier celular por internet** con usuario y contraseña.

## 2. Cambios de hardware respecto al E2 (aprobados)

| Antes (E2) | Ahora | Motivo |
|---|---|---|
| Orange Pi Zero 3 | **Raspberry Pi 4 Modelo B 2 GB** (67.50 USD) | Decisión del equipo; mismo Python 3.11, binario arm64 de MediaMTX |
| Cámaras Reolink | **4× ZKTeco BS/ES-854N22C-S7-MI** (PoE, 4 MP) | Decisión del equipo; el switch PoE TL-SG1008P sirve igual |
| — | Substream de las cámaras en **H.264** | Los navegadores no reproducen H.265 por WebRTC |

Recomendado para la Pi: fuente oficial 5.1 V / 3 A, disipador (y ventilador si va en caja cerrada), microSD A1/A2 de marca.

## 3. Arquitectura final

```
Celular por internet ── HTTPS (Tailscale Funnel, *.ts.net) ──┐
Navegador en la LAN ─── HTTP :8080 ──────────────────────────┤
                                                             ▼
FastAPI (login + proxy WHEP + proxy LL-HLS)
   │ 127.0.0.1:8889 WebRTC (LAN)      │ 127.0.0.1:8888 LL-HLS (internet)
   ▼                                  ▼
MediaMTX ── video WebRTC (ICE 8189) ──► navegador en la LAN
   ▲  RTSP (substream H.264, solo cuando alguien mira)
4 cámaras ZKTeco (PoE)
```

- MediaMTX nunca queda expuesto: solo escucha en `127.0.0.1`; todo pasa por la app.
- En la LAN el video va por **WebRTC** (~0.2 s de atraso). Por internet va por **LL-HLS**, porque Funnel solo deja pasar HTTPS.
- Firewall `nftables`: hacia la red solo abre **8080** (app) y **8189** (video WebRTC).

## 4. Trabajo en la máquina virtual (OrangePi-Sim, simula la Pi)

- MediaMTX pasado a **solo vivo**: grabación y reproducción apagadas, grabaciones antiguas borradas.
- 4 cámaras simuladas con `ffmpeg` (640×360, 15 fps, con la hora impresa).
- App instalada como servicio `camara-web` (systemd endurecido, reinicio automático).
- **Lag corregido (4b0957c):** WebRTC elegía la ruta cifrada de Tailscale y saturaba la CPU. Se excluyó la interfaz `tailscale0`.
- **Pruebas de estrés** (4/12, pausadas a mitad por decisión del equipo):

| Prueba | Resultado |
|---|---|
| Entradas inválidas o maliciosas | Todas rechazadas con el código correcto |
| 15 recargas seguidas y 12 sesiones abandonadas | Sin fugas; se limpian solas en ~10 s |
| Inundación de peticiones | La app sigue viva; respuestas lentas (hasta 15 s) |
| Cámara caída | Las demás siguen; vuelve sola en ~11 s |
| Corte de red de 20 s / 90 s | Vuelve sola en <7 s / 14–20 s |
| Corte de luz (apagado en frío) | Todo arranca solo; app sana en 45 s |
| Configuración real de la Pi (2.ª instancia) | Cámara a demanda en 0.6–0.9 s; una sola conexión por cámara aunque haya varios espectadores |

- La VM tiene **1 CPU**: con un solo espectador ya va al 100 %. Ese lag es de la VM, no de la app.
- **Acceso por internet desplegado y probado** desde un celular con datos móviles: https://orangepi-sim.tailf0b025.ts.net

## 5. Cambios en la aplicación

**Servidor (FastAPI):**
- Proxy WHEP (WebRTC) y proxy LL-HLS, con lista blanca de cámaras y de nombres de archivo.
- `/api/camaras` (estado de cada cámara) y `/api/salud` (para Uptime Kuma: 200 / 503).
- **Login:** contraseña con hash bcrypt, cookie firmada de 400 días que se renueva sola (se entra una vez por celular), bloqueo de 15 min tras 5 intentos fallidos. `/api/salud` queda libre.
- 35 pruebas automáticas (pytest) y revisión de estilo (ruff) en verde.

**Interfaz web:**
- Mosaico 2×2 con reconexión automática, estados "En vivo / Conectando / Sin señal" y reloj de Costa Rica.
- Clic en una cámara → vista ampliada; "Ver las 4", Esc o el botón atrás regresan.
- **Celular vertical:** una cámara debajo de otra, completas, deslizando.
- **Celular horizontal:** 2 cámaras grandes por fila, deslizando.
- **Cámara ampliada en celular:** pantalla completa y giro a horizontal (Android), con **zoom de detalle**: pellizco hasta 4×, arrastre y doble toque.
- Pantalla de login y botón "Salir".

**App de escritorio (Windows):** `GaleronEnVivo.exe` (pywebview), ventana propia, se abre una sola vez y recuerda la dirección del servidor.

**Despliegue:** `instalar.sh sim|real`, configuración de MediaMTX para la VM y para las ZKTeco, credenciales RTSP fuera del repo, guía `RASPBERRY.md` (incluye Funnel y login) y README paso a paso.

## 6. Qué falta por hacer

1. **Montar la Raspberry Pi** con Raspberry Pi OS Lite 64-bit y unirla a **Tailscale** para administrarla en remoto por SSH.
2. **Configurar cada ZKTeco:** substream en H.264 (Baseline/Main, sin B-frames), audio apagado, ~640×360 o 720p a 15 fps, usuario de solo lectura.
3. **Obtener la URL RTSP real** de cada cámara (ZKTeco no la publica: web de la cámara u ONVIF) y probarla con `ffprobe`.
4. Instalar con `instalar.sh real`, crear el login y activar **Funnel** en la Pi.
5. **Investigar el atraso de LL-HLS:** en la VM llegó con 7–8 s; el objetivo era 1–3 s.
6. **Decidir las 4 correcciones propuestas** tras medir en el entorno real:
   1. Detectar imagen congelada y mostrar "Imagen lenta".
   2. Mostrar "La cámara no responde" cuando una cámara cae, en vez de "Oferta SDP inválida".
   3. Endurecimiento opcional: limitar el tamaño de las cabeceras HTTP y las conexiones por IP.
   4. Solo para la VM: cámaras simuladas sin recodificar.
7. Actualizar el CAPEX del E2 con la Pi 4 2 GB. Opcional: MediaMTX v1.22.0 y firmar el `.exe`.

## 7. Qué probar en la Raspberry Pi (entorno real)

| # | Prueba | Cómo | Esperado |
|---|---|---|---|
| 1 | Servicios | `systemctl is-active mediamtx camara-web` | `active` ×2 |
| 2 | Cada cámara | `ffprobe` de su URL RTSP; ver el mosaico | 4 × "En vivo" |
| 3 | LAN (WebRTC) | `http://IP-de-la-Pi:8080` | Atraso < 1 s, fluido |
| 4 | Internet (Funnel) | Celular con datos móviles → `https://….ts.net` | Login y 4 cámaras por HLS |
| 5 | **Atraso de HLS** | Hora impresa en la cámara contra el reloj | Idealmente 1–3 s |
| 6 | **Varios espectadores** | 1, 2, 3 y 5 celulares a la vez | Sin congelarse; anotar CPU (`htop`) |
| 7 | **Ancho de banda de subida** | Medir el internet del galerón | ~2 Mbps por persona mirando |
| 8 | Temperatura y energía, 24 h | `vcgencmd measure_temp` y `get_throttled` | < 80 °C y `throttled=0x0` |
| 9 | Corte de luz | Desenchufar la Pi y volverla a enchufar | Todo vuelve solo, sin tocar nada |
| 10 | Cámara desconectada | Quitar el cable de una cámara | Esa dice "Sin señal" y vuelve sola; las demás siguen |
| 11 | Corte de internet | Desconectar el router 1–2 min | La LAN sigue; Funnel vuelve solo |
| 12 | Login | Contraseña incorrecta 5 veces; reiniciar la Pi | Bloqueo de 15 min; la sesión sigue tras el reinicio |
| 13 | Celulares | Android (giro y zoom) y iPhone (zoom; giro a mano) | Vistas vertical y horizontal correctas |
| 14 | Grabado | Pestaña Grabado, "15 min"; reiniciar MediaMTX y repetir | Reproduce; avisa si no hay video |
| 15 | Monitoreo | Uptime Kuma contra `/api/salud` | 200 con todo bien, 503 si cae MediaMTX |
