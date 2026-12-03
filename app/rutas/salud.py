"""Comprobación de vida del servicio.

Lo consultan systemd, el monitoreo o una persona con ``curl`` para saber si
la aplicación responde. Es deliberadamente simple y no depende de MediaMTX:
"la app está viva" y "las cámaras funcionan" son preguntas distintas
(la segunda la responderá ``/api/camaras``).
"""

from fastapi import APIRouter

router = APIRouter(prefix="/api", tags=["salud"])


@router.get("/salud")
async def salud() -> dict[str, str]:
    """Responde 200 con ``{"estado": "ok"}`` mientras el proceso atienda peticiones."""
    return {"estado": "ok"}
