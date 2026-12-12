"""Pruebas de /api/temperatura."""

import json
import time

import pytest

from app.config import obtener_configuracion

ZONAS = [{"zona": i, "temp": 26.0, "ventilador": False} for i in range(1, 5)]


@pytest.fixture
def estado(tmp_path, monkeypatch, cliente):
    archivo = tmp_path / "estado.json"
    monkeypatch.setenv("GALERON_ESTADO_TEMPERATURA", str(archivo))
    obtener_configuracion.cache_clear()
    return archivo


def pedir(cliente):
    return cliente.get("/api/temperatura").json()


def test_estado_reciente(cliente, estado):
    estado.write_text(json.dumps({"hora": time.time(), "simulado": True, "zonas": ZONAS}))
    datos = pedir(cliente)
    assert datos["disponible"] is True
    assert datos["simulado"] is True
    assert len(datos["zonas"]) == 4


def test_sin_archivo_viejo_o_roto_no_hay_datos(cliente, estado):
    assert pedir(cliente)["disponible"] is False
    viejo = {"hora": time.time() - 60, "simulado": True, "zonas": ZONAS}
    estado.write_text(json.dumps(viejo))
    assert pedir(cliente)["disponible"] is False
    estado.write_text("{roto")
    assert pedir(cliente)["disponible"] is False
