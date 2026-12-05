"""Proxy de HLS entre el navegador y MediaMTX (acceso desde internet).

Por Tailscale Funnel solo pasa HTTPS, así que WebRTC (que necesita UDP/ICE
directo) no sirve fuera de la LAN. Ahí el video llega como LL-HLS: listas
``.m3u8`` y trozos ``.mp4`` que MediaMTX genera en 127.0.0.1:8888.

Esta ruta es el ÚNICO camino hacia ese servidor. Así:
- el login (siguiente commit) protege también el video, no solo la página;
- solo se aceptan cámaras de la lista blanca y nombres de archivo HLS;
- MediaMTX nunca queda expuesto a la red.
"""

import re
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response

from app.rutas.whep import validar_camara

router = APIRouter(prefix="/api/camaras", tags=["hls"])

# Nombres que MediaMTX usa en HLS: index.m3u8, <id>_video.m3u8, <id>_init.mp4,
# <id>_seg7.mp4, <id>_part3.mp4... Todo lo demás (puntos dobles, barras,
# otras extensiones) se rechaza antes de tocar MediaMTX.
ARCHIVO_HLS = re.compile(r"^[A-Za-z0-9_-]{1,64}\.(m3u8|mp4)$")

# Parámetros de LL-HLS: el reproductor pide "avísame cuando exista el trozo N"
# y MediaMTX retiene la respuesta hasta tenerlo (bloqueo de lista). Solo estos
# pasan, más "session": el id con el que MediaMTX enlaza las sublistas y trozos
# a la misma sesión de reproducción. Cualquier otro parámetro se descarta.
PARAMETROS_LLHLS = ("_HLS_msn", "_HLS_part", "_HLS_skip", "session")

TIPOS = {"m3u8": "application/vnd.apple.mpegurl", "mp4": "video/mp4"}


def obtener_cliente_hls(request: Request) -> httpx.AsyncClient:
    """Cliente compartido hacia el servidor HLS de MediaMTX (creado en main.py)."""
    return request.app.state.cliente_hls


@router.get("/{cam}/hls/{archivo}")
async def archivo_hls(
    request: Request,
    archivo: str,
    cam: Annotated[str, Depends(validar_camara)],
    cliente: Annotated[httpx.AsyncClient, Depends(obtener_cliente_hls)],
) -> Response:
    """Entrega una lista o un trozo HLS de la cámara pedida."""
    if not ARCHIVO_HLS.fullmatch(archivo):
        raise HTTPException(status_code=404, detail="Archivo no encontrado")
    parametros = {k: v for k, v in request.query_params.items() if k in PARAMETROS_LLHLS}
    if archivo == "index.m3u8":
        # MediaMTX (v1.21+) redirige la primera petición a "?cookieCheck=1" para
        # comprobar si el navegador guarda cookies (las usa para su propio login,
        # que aquí no se usa). El proxy no es un navegador: se salta la prueba.
        parametros["cookieCheck"] = "1"
    try:
        respuesta = await cliente.get(f"/{cam}/{archivo}", params=parametros)
    except httpx.TimeoutException as error:
        raise HTTPException(status_code=504, detail="MediaMTX no respondió a tiempo") from error
    except httpx.HTTPError as error:
        raise HTTPException(status_code=502, detail="No se pudo contactar a MediaMTX") from error

    if respuesta.status_code == 404:
        # La cámara no transmite todavía (o el trozo ya expiró): el reproductor reintenta.
        raise HTTPException(status_code=404, detail="La cámara no está transmitiendo")
    if respuesta.status_code != 200:
        raise HTTPException(status_code=502, detail="Respuesta inesperada de MediaMTX")

    extension = archivo.rsplit(".", 1)[1]
    return Response(
        content=respuesta.content,
        media_type=TIPOS[extension],
        # Las listas cambian cada 200 ms: nunca se guardan en caché. Los trozos
        # sí podrían, pero es video privado: tampoco se guardan en intermediarios.
        headers={"Cache-Control": "no-store" if extension == "m3u8" else "private, max-age=30"},
    )
