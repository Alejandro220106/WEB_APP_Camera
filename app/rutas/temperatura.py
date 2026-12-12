"""Temperatura de las 4 zonas, tal como la publica el servicio galeron-temp.

La app solo lee un archivo JSON. Si falta, está viejo o mal formado responde
``disponible: false``: la página nunca debe mostrar "Todo bien" sin datos reales
del último momento.
"""

import json
import time
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, Response

from app.config import Configuracion, obtener_configuracion

router = APIRouter(prefix="/api", tags=["temperatura"])

VIGENCIA_S = 15  # el servicio escribe cada 2 s


def leer_estado(ruta: Path, ahora: float) -> dict | None:
    """El estado si es reciente y tiene las 4 zonas; si no, None."""
    try:
        estado = json.loads(ruta.read_text(encoding="utf-8"))
        zonas = [
            {
                "zona": int(z["zona"]),
                "temp": None if z["temp"] is None else float(z["temp"]),
                "ventilador": bool(z["ventilador"]),
            }
            for z in estado["zonas"]
        ]
        hora, simulado = float(estado["hora"]), bool(estado["simulado"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if len(zonas) != 4 or not -5 <= ahora - hora <= VIGENCIA_S:
        return None
    return {"hora": hora, "simulado": simulado, "zonas": zonas}


@router.get("/temperatura")
def temperatura(
    respuesta: Response,
    config: Annotated[Configuracion, Depends(obtener_configuracion)],
) -> dict:
    respuesta.headers["Cache-Control"] = "no-store"
    estado = leer_estado(Path(config.estado_temperatura), time.time())
    if estado is None:
        return {"disponible": False, "zonas": []}
    return {"disponible": True, **estado}
