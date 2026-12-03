"""Comprobación de vida del servicio.

Lo consultan systemd, el monitoreo o una persona con ``curl`` para saber si
la aplicación responde. Es deliberadamente simple y no depende de MediaMTX:
"la app está viva" y "las cámaras funcionan" son preguntas distintas
(la segunda la responde ``/api/camaras``, más abajo).
"""

from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, Request

from app.config import Configuracion, obtener_configuracion

router = APIRouter(prefix="/api", tags=["salud"])


@router.get("/salud")
async def salud() -> dict[str, str]:
    """Responde 200 con ``{"estado": "ok"}`` mientras el proceso atienda peticiones."""
    return {"estado": "ok"}


@router.get("/camaras")
async def estado_camaras(
    request: Request,
    config: Annotated[Configuracion, Depends(obtener_configuracion)],
) -> dict:
    """Estado de cada cámara de la lista blanca, según la API local de MediaMTX.

    Respuesta de ejemplo::

        {"mediamtx": true,
         "camaras": [{"id": "cam1", "nombre": "Cámara 1", "transmitiendo": true}, ...]}

    Si MediaMTX no responde NO se devuelve un error: todas las cámaras salen
    como caídas y ``mediamtx`` es ``false``. Así la página siempre tiene algo
    útil que mostrar ("servidor de video caído") en vez de quedarse en blanco.
    """
    cliente: httpx.AsyncClient = request.app.state.cliente_api
    listas: set[str] = set()
    mediamtx_ok = False
    try:
        respuesta = await cliente.get("/v3/paths/list")
        respuesta.raise_for_status()
        # "ready" = MediaMTX está recibiendo video de esa cámara en este momento.
        listas = {p["name"] for p in respuesta.json().get("items", []) if p.get("ready")}
        mediamtx_ok = True
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        # Red caída, respuesta no-JSON o con forma inesperada: se reporta como caído.
        pass

    # Se recorre la LISTA BLANCA (no lo que diga MediaMTX): si existieran otros
    # paths en el servidor, nunca se exponen a la red.
    camaras = [
        {"id": cam, "nombre": nombre, "transmitiendo": cam in listas}
        for cam, nombre in config.camaras.items()
    ]
    return {"mediamtx": mediamtx_ok, "camaras": camaras}
