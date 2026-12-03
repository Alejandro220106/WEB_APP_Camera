"""Punto de entrada de la aplicación FastAPI.

Se ejecuta con:  ``uvicorn app.main:app --host 0.0.0.0 --port 8080``
"""

from fastapi import FastAPI

from app.rutas import salud


def crear_aplicacion() -> FastAPI:
    """Fábrica de la aplicación.

    Usar una función (en vez de crear la app al importar el módulo) permite
    que las pruebas construyan instancias limpias e independientes.
    """
    aplicacion = FastAPI(
        title="Galerón en vivo",
        version="0.1.0",
        # La documentación interactiva (/docs, /redoc, /openapi.json) se apaga:
        # el sistema no ofrece una API pública y publicarla solo da información
        # gratuita a quien explore la red.
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    aplicacion.include_router(salud.router)
    return aplicacion


app = crear_aplicacion()
