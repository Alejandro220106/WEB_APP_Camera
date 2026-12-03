"""Salud del servicio y estado de las cámaras.

``/api/salud`` es lo que vigila el monitoreo externo (por ejemplo Uptime Kuma):
responde 200 si la app y MediaMTX funcionan y 503 si MediaMTX no contesta, así
una sola comprobación cubre toda la cadena. ``/api/camaras`` da el detalle por
cámara para la página.
"""

from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from app.config import Configuracion, obtener_configuracion

router = APIRouter(prefix="/api", tags=["salud"])


async def consultar_mediamtx(request: Request) -> tuple[bool, set[str]]:
    """Pregunta a la API local de MediaMTX qué cámaras están recibiendo video.

    Devuelve ``(mediamtx_responde, nombres_listos)``. Nunca lanza excepciones:
    red caída, respuesta no-JSON o con forma inesperada cuentan como "no responde".
    """
    cliente: httpx.AsyncClient = request.app.state.cliente_api
    try:
        respuesta = await cliente.get("/v3/paths/list")
        respuesta.raise_for_status()
        # "ready" = MediaMTX está recibiendo video de esa cámara en este momento.
        return True, {p["name"] for p in respuesta.json().get("items", []) if p.get("ready")}
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
        return False, set()


@router.get("/salud")
async def salud(
    request: Request,
    config: Annotated[Configuracion, Depends(obtener_configuracion)],
) -> JSONResponse:
    """200 si todo funciona; 503 si MediaMTX no responde.

    "camaras_listas" es informativo y NO cambia el código: con ``sourceOnDemand``
    en la Raspberry, es normal que sea 0 mientras nadie está mirando.
    """
    responde, listas = await consultar_mediamtx(request)
    cuerpo = {
        "estado": "ok" if responde else "degradado",
        "mediamtx": responde,
        "camaras_listas": len(listas & config.camaras.keys()),
        "camaras_total": len(config.camaras),
    }
    return JSONResponse(cuerpo, status_code=200 if responde else 503)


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
    mediamtx_ok, listas = await consultar_mediamtx(request)

    # Se recorre la LISTA BLANCA (no lo que diga MediaMTX): si existieran otros
    # paths en el servidor, nunca se exponen a la red.
    camaras = [
        {"id": cam, "nombre": nombre, "transmitiendo": cam in listas}
        for cam, nombre in config.camaras.items()
    ]
    return {"mediamtx": mediamtx_ok, "camaras": camaras}
