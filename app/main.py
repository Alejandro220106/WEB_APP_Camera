"""Punto de entrada de la aplicación FastAPI.

Se ejecuta con:  ``uvicorn app.main:app --host 0.0.0.0 --port 8080``
"""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app import sesion
from app.config import obtener_configuracion
from app.rutas import grabado, hls, paginas, salud, temperatura, whep

# Formato simple, una línea por evento: journald ya agrega fecha, equipo y servicio.
logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
# httpx anota cada petición interna a MediaMTX, incluidas las URLs con el id de
# sesión WHEP (que basta para cerrar la sesión de otra persona). Solo se dejan
# sus advertencias; la línea "negociacion cam=..." ya resume lo importante.
logging.getLogger("httpx").setLevel(logging.WARNING)


@asynccontextmanager
async def ciclo_de_vida(aplicacion: FastAPI) -> AsyncIterator[None]:
    """Recursos que viven mientras el servidor esté encendido.

    Se crean los clientes HTTP hacia MediaMTX al arrancar y se cierran al apagar.
    Así las conexiones se reutilizan y no quedan sockets abiertos al detener
    el servicio con systemd.
    """
    config = obtener_configuracion()
    # Dos clientes porque son dos servidores distintos de MediaMTX:
    # WebRTC/WHEP (8889) para el video y la API de control (9997) para el estado.
    async with (
        httpx.AsyncClient(
            base_url=config.mediamtx_webrtc_url, timeout=config.tiempo_espera
        ) as cliente_webrtc,
        httpx.AsyncClient(
            base_url=config.mediamtx_api_url, timeout=config.tiempo_espera
        ) as cliente_api,
        # HLS: LL-HLS retiene cada lista hasta que exista el trozo pedido
        # (bloqueo de lista), así que la espera de lectura es más holgada.
        httpx.AsyncClient(
            base_url=config.mediamtx_hls_url,
            timeout=httpx.Timeout(config.tiempo_espera, read=config.tiempo_espera * 2),
        ) as cliente_hls,
        httpx.AsyncClient(
            base_url=config.mediamtx_playback_url, timeout=config.tiempo_espera
        ) as cliente_playback,
    ):
        aplicacion.state.cliente_mediamtx = cliente_webrtc
        aplicacion.state.cliente_api = cliente_api
        aplicacion.state.cliente_hls = cliente_hls
        aplicacion.state.cliente_playback = cliente_playback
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
    # CSS y JS del mosaico. Ruta absoluta: no depende de la carpeta de arranque.
    estaticos = Path(__file__).resolve().parent / "static"
    aplicacion.mount("/static", StaticFiles(directory=estaticos), name="static")
    # Antes que todo: ninguna ruta protegida se alcanza sin sesión válida.
    aplicacion.middleware("http")(sesion.exigir_sesion)
    aplicacion.include_router(sesion.router)
    aplicacion.include_router(paginas.router)
    aplicacion.include_router(salud.router)
    aplicacion.include_router(whep.router)
    aplicacion.include_router(hls.router)
    aplicacion.include_router(temperatura.router)
    aplicacion.include_router(grabado.router)
    return aplicacion


app = crear_aplicacion()
