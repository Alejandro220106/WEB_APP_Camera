"""Páginas HTML que ve el usuario (por ahora, solo el mosaico de cámaras)."""

from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from app.config import Configuracion, obtener_configuracion

# Ruta absoluta: funciona igual sin importar desde qué carpeta se lance uvicorn.
plantillas = Jinja2Templates(directory=Path(__file__).resolve().parent.parent / "templates")

router = APIRouter(tags=["paginas"])


@router.get("/", response_class=HTMLResponse)
async def mosaico(
    request: Request,
    config: Annotated[Configuracion, Depends(obtener_configuracion)],
) -> HTMLResponse:
    """Mosaico 2×2 con las cámaras de la lista blanca.

    Jinja2 escapa automáticamente los valores (autoescape), así que un nombre
    de cámara con caracteres especiales nunca puede inyectar HTML.
    """
    return plantillas.TemplateResponse(
        request,
        "index.html",
        {"titulo": config.titulo, "camaras": config.camaras, "login_activo": config.login_activo},
    )
