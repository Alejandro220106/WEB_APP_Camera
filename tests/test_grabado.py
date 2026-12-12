"""Pruebas de la búsqueda de video grabado."""

import time
from datetime import UTC, datetime

from app.rutas.grabado import buscar_trozo
from tests.conftest import PLAYBACK


def test_busca_trozo_saltando_huecos():
    tramos = [(100.5, 130.0), (200.0, 400.0)]
    assert buscar_trozo(tramos, 110, 1000) == (110, 20)
    assert buscar_trozo(tramos, 130, 1000) == (200, 60)
    assert buscar_trozo(tramos, 50, 1000) == (101, 29)
    assert buscar_trozo(tramos, 390, 396) is None  # lo último aún se escribe


def test_hace_con_y_sin_video(cliente, mediamtx):
    inicio = datetime.fromtimestamp(time.time() - 600, UTC).isoformat()
    tramos = [{"start": inicio, "duration": 590}]
    mediamtx.get(f"{PLAYBACK}/list").respond(200, json=tramos)
    datos = cliente.get("/api/camaras/cam1/grabado?hace=300").json()
    assert datos["disponible"] is True
    assert datos["duracion"] == 60
    # Solo hay 10 minutos grabados: "hace 45" no debe mostrar otra hora.
    assert cliente.get("/api/camaras/cam1/grabado?hace=2700").json()["disponible"] is False


def test_entradas_invalidas_y_sin_grabacion(cliente, mediamtx):
    mediamtx.get(f"{PLAYBACK}/list").respond(404, json={"error": "no recording segments found"})
    assert cliente.get("/api/camaras/cam1/grabado?hace=300").json()["disponible"] is False
    assert cliente.get("/api/camaras/cam1/grabado").status_code == 422
    assert cliente.get("/api/camaras/cam1/grabado?hace=nan").status_code == 422
    assert cliente.get("/api/camaras/cam9/grabado?hace=300").status_code == 404
