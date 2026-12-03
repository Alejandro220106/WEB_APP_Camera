"""Punto de entrada de la aplicación FastAPI.

Se ejecuta con:  ``uvicorn app.main:app --host 0.0.0.0 --port 8080``
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI

from app.config import obtener_configuracion
from app.rutas import salud, whep


@asynccontextmanager
async def ciclo_de_vida(aplicacion: FastAPI) -> AsyncIterator[None]:
    """Recursos que viven mientras el servidor esté encendido.

    Se crea UN cliente HTTP hacia MediaMTX al arrancar y se cierra al apagar.
    Así las conexiones se reutilizan y no quedan sockets abiertos al detener
    el servicio con systemd.
    """
    config = obtener_configuracion()
    async with httpx.AsyncClient(
        base_url=config.mediamtx_webrtc_url, timeout=config.tiempo_espera
    ) as cliente:
        aplicacion.state.cliente_mediamtx = cliente
        yield


def crear_aplicacion() -> FastAPI:
    """Fábrica de la aplicación.

    Usar una función (en vez de crear la app al importar el módulo) permite
    que las pruebas construyan instancias limpias e independientes.
    """
    aplicacion = FastAPI(
        title="Galerón en vivo",
        version="0.1.0",
        lifespan=ciclo_de_vida,
        # La documentación interactiva (/docs, /redoc, /openapi.json) se apaga:
        # el sistema no ofrece una API pública y publicarla solo da información
        # gratuita a quien explore la red.
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    aplicacion.include_router(salud.router)
    aplicacion.include_router(whep.router)
    return aplicacion


app = crear_aplicacion()
