"""Trozos grabados guardados temporalmente para poder servirlos por partes.

El playback de MediaMTX no acepta peticiones ``Range`` y sin ellas el iPhone no
reproduce video. Se baja el trozo completo y ``FileResponse`` lo sirve. La carpeta
vive en el /tmp privado del servicio (RAM), así que hay topes estrictos.
"""

import asyncio
import os
import time
from collections import defaultdict
from pathlib import Path

import httpx
from fastapi import HTTPException

TOPE_CLIP = 16 * 1024 * 1024
TOPE_TOTAL = 48 * 1024 * 1024
EN_USO_S = 10  # un clip recién pedido no se borra: puede estar enviándose

_usos: dict[Path, float] = {}
_candados: defaultdict[Path, asyncio.Lock] = defaultdict(asyncio.Lock)


def _desalojar(carpeta: Path) -> None:
    """Borra los menos usados hasta quedar bajo el tope."""
    archivos = sorted(carpeta.glob("*.mp4"), key=lambda a: _usos.get(a, 0))
    total = sum(a.stat().st_size for a in archivos)
    for archivo in archivos:
        if total <= TOPE_TOTAL or time.monotonic() - _usos.get(archivo, -EN_USO_S) < EN_USO_S:
            return
        total -= archivo.stat().st_size
        archivo.unlink(missing_ok=True)
        _usos.pop(archivo, None)


async def _descargar(cliente: httpx.AsyncClient, parametros: dict, destino: Path) -> None:
    temporal = destino.with_suffix(".tmp")
    try:
        async with cliente.stream("GET", "/get", params=parametros) as respuesta:
            if respuesta.status_code == 404:
                raise HTTPException(status_code=404, detail="No hay video de esa hora")
            respuesta.raise_for_status()
            with temporal.open("wb") as salida:
                async for parte in respuesta.aiter_bytes():
                    salida.write(parte)
                    if salida.tell() > TOPE_CLIP:
                        raise HTTPException(status_code=502, detail="El video pesa demasiado")
        os.replace(temporal, destino)
    except httpx.HTTPError as error:
        raise HTTPException(status_code=502, detail="No se puede leer lo grabado") from error
    finally:
        temporal.unlink(missing_ok=True)


async def obtener_clip(
    cliente: httpx.AsyncClient, carpeta: Path, nombre: str, parametros: dict, instante: int
) -> Path:
    """Ruta del clip, descargándolo una sola vez aunque lleguen varias peticiones."""
    carpeta.mkdir(parents=True, exist_ok=True)
    destino = carpeta / nombre
    async with _candados[destino]:
        _usos[destino] = time.monotonic()
        if not destino.exists():
            await _descargar(cliente, parametros, destino)
            # Fecha fija: si se regenera, el ETag no cambia y Range sigue valiendo.
            os.utime(destino, (instante, instante))
            _desalojar(carpeta)
    return destino
