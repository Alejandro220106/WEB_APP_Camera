"""Lo grabado en la última hora (servidor "playback" de MediaMTX, solo local).

Primero el navegador pregunta DÓNDE hay video (hace N segundos, o desde un
instante) y luego pide ese trozo. Los huecos (reinicios, cortes) se resuelven
aquí, con el reloj de la Raspberry y no con el del celular.
"""

import math
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse

from app.clips import obtener_clip
from app.config import Configuracion, obtener_configuracion
from app.rutas.whep import validar_camara

router = APIRouter(prefix="/api/camaras", tags=["grabado"])

VENTANA_S = 3600  # lo que se conserva
DURACION_S = 60  # tamaño máximo de cada trozo
MARGEN_S = 5  # lo último todavía se está escribiendo


def obtener_cliente_playback(request: Request) -> httpx.AsyncClient:
    return request.app.state.cliente_playback


def rfc3339(instante: float) -> str:
    return datetime.fromtimestamp(instante, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


async def listar_tramos(cliente: httpx.AsyncClient, cam: str) -> list[tuple[float, float]]:
    """Tramos grabados como (inicio, fin), en orden. Sin grabación: lista vacía."""
    try:
        respuesta = await cliente.get("/list", params={"path": cam})
        if respuesta.status_code == 404:
            return []
        respuesta.raise_for_status()
        tramos = []
        for tramo in respuesta.json():
            inicio = datetime.fromisoformat(tramo["start"]).timestamp()
            tramos.append((inicio, inicio + float(tramo["duration"])))
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as error:
        raise HTTPException(status_code=502, detail="No se puede leer lo grabado") from error
    return sorted(tramos)


def buscar_trozo(tramos: list[tuple[float, float]], desde: float, ahora: float) -> tuple | None:
    """Primer trozo reproducible en ``desde`` o después: (inicio, duración) enteros."""
    for comienzo, fin in tramos:
        inicio = math.ceil(max(desde, comienzo))
        duracion = min(DURACION_S, math.floor(min(fin, ahora - MARGEN_S) - inicio))
        if duracion >= 2:
            return inicio, duracion
    return None


@router.get("/{cam}/grabado")
async def donde_hay_video(
    respuesta: Response,
    cam: Annotated[str, Depends(validar_camara)],
    cliente: Annotated[httpx.AsyncClient, Depends(obtener_cliente_playback)],
    hace: Annotated[int | None, Query(ge=60, le=VENTANA_S)] = None,
    desde: Annotated[int | None, Query(ge=0)] = None,
) -> dict:
    """``?hace=900`` al elegir un botón; ``?desde=<epoch>`` para continuar."""
    if (hace is None) == (desde is None):
        raise HTTPException(status_code=422, detail="Indique 'hace' o 'desde'")
    respuesta.headers["Cache-Control"] = "no-store"
    ahora = time.time()
    buscado = ahora - hace if hace is not None else max(desde, ahora - VENTANA_S)
    trozo = buscar_trozo(await listar_tramos(cliente, cam), buscado, ahora)
    # Si pidió "hace 45 minutos" y solo hay video posterior, no se le muestra
    # otra hora como si fuera esa: se le dice que no hay.
    if trozo is None or (hace is not None and trozo[0] > buscado + DURACION_S):
        return {"disponible": False, "ahora": int(ahora)}
    return {"disponible": True, "inicio": trozo[0], "duracion": trozo[1], "ahora": int(ahora)}


@router.get("/{cam}/grabado/{inicio}.mp4")
async def clip(
    cam: Annotated[str, Depends(validar_camara)],
    cliente: Annotated[httpx.AsyncClient, Depends(obtener_cliente_playback)],
    config: Annotated[Configuracion, Depends(obtener_configuracion)],
    inicio: int,
    duracion: Annotated[int, Query(ge=2, le=DURACION_S)] = DURACION_S,
) -> FileResponse:
    """El trozo en MP4, con soporte de Range."""
    ahora = time.time()
    # Solo video ya escrito y dentro de la ventana (con holgura para quien va viendo).
    if not ahora - VENTANA_S - 120 <= inicio <= ahora - duracion - 3:
        raise HTTPException(status_code=404, detail="No hay video de esa hora")
    carpeta = Path(config.carpeta_clips or Path(tempfile.gettempdir()) / "galeron-clips")
    parametros = {"path": cam, "start": rfc3339(inicio), "duration": duracion, "format": "mp4"}
    archivo = await obtener_clip(
        cliente, carpeta, f"{cam}-{inicio}-{duracion}.mp4", parametros, inicio
    )
    return FileResponse(
        archivo, media_type="video/mp4", headers={"Cache-Control": "private, max-age=300"}
    )
