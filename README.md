# Galerón en vivo · Pollera El Gallón

Aplicación web que muestra **en vivo** las 4 cámaras del galerón en un mosaico 2×2.
El sistema **solo transmite**: no graba ni guarda video en ningún momento.

## Arquitectura

```
Navegador (LAN de la pollera o Tailscale)
   │  HTTP :8080  → página del mosaico + señalización WHEP
   ▼
FastAPI (esta aplicación)
   │  HTTP 127.0.0.1:8889/{cam}/whep  → solo intercambio SDP
   ▼
MediaMTX ──── video WebRTC (ICE :8189 UDP/TCP) ────► Navegador
   ▲
   │  RTSP (substream H.264)
4 cámaras ZKTeco 854N22C-S7-MI (PoE)
```

- **FastAPI** sirve la página y actúa como *proxy* de la señalización WHEP. El navegador
  nunca habla con MediaMTX para negociar, y solo se aceptan las cámaras de la lista blanca.
- **El video no pasa por Python**: una vez negociada la conexión, los paquetes viajan
  directo de MediaMTX al navegador. La Raspberry Pi casi no gasta CPU en la aplicación.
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

- Sin login: el acceso lo controla la red. El firewall (`nftables`) solo deja entrar
  desde la LAN de la pollera o por **Tailscale** (túnel WireGuard cifrado).
- MediaMTX escucha solo en `127.0.0.1` (WebRTC 8889, API 9997); hacia la red solo se
  abren el **8080** (app) y el **8189** (medios WebRTC).
- Las URLs RTSP con credenciales de las cámaras viven en un `.env` que **no** se sube al repo.
- La documentación interactiva de FastAPI (`/docs`) está desactivada.

## Correr en local

Requisitos: Python 3.11 o superior y un MediaMTX accesible (la VM de pruebas).

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
uvicorn app.main:app --host 127.0.0.1 --port 8080 --reload
```

Comprobar que responde:

```bash
curl http://127.0.0.1:8080/api/salud   # → {"estado":"ok"}
```

## Configuración

Variables de entorno (o archivo `.env`) con el prefijo `GALERON_`:

| Variable | Valor por defecto | Para qué sirve |
|---|---|---|
| `GALERON_MEDIAMTX_WEBRTC_URL` | `http://127.0.0.1:8889` | Servidor WebRTC/WHEP de MediaMTX |
| `GALERON_MEDIAMTX_API_URL` | `http://127.0.0.1:9997` | API de MediaMTX (estado de cámaras) |
| `GALERON_TIEMPO_ESPERA` | `5.0` | Segundos máximos de espera a MediaMTX |
| `GALERON_TITULO` | `Galerón en vivo · Pollera El Gallón` | Título de la página |

## Calidad

```bash
ruff check .
pytest
```
