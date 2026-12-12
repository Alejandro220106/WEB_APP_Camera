"""Fixtures compartidas por todas las pruebas.

Las pruebas NO necesitan la VM ni MediaMTX: ``respx`` intercepta las llamadas
de httpx y responde lo que cada prueba le indique. Así corren en milisegundos
y siempre dan el mismo resultado, en cualquier máquina.
"""

import pytest
import respx
from fastapi.testclient import TestClient

from app.config import obtener_configuracion
from app.main import crear_aplicacion

WEBRTC = "http://mediamtx-falso:8889"
API = "http://mediamtx-falso:9997"
HLS = "http://mediamtx-falso:8888"
PLAYBACK = "http://mediamtx-falso:9996"


@pytest.fixture
def mediamtx(monkeypatch):
    """MediaMTX simulado. Cada prueba define qué responde cada ruta."""
    monkeypatch.setenv("GALERON_MEDIAMTX_WEBRTC_URL", WEBRTC)
    monkeypatch.setenv("GALERON_MEDIAMTX_API_URL", API)
    monkeypatch.setenv("GALERON_MEDIAMTX_HLS_URL", HLS)
    monkeypatch.setenv("GALERON_MEDIAMTX_PLAYBACK_URL", PLAYBACK)
    # Las pruebas del proxy no tratan del login (ver test_sesion.py).
    monkeypatch.setenv("GALERON_LOGIN_ACTIVO", "false")
    # La configuración está en caché (lru_cache): se limpia para que lea
    # las variables de esta prueba y no las de una anterior.
    obtener_configuracion.cache_clear()
    with respx.mock(assert_all_called=False) as simulador:
        yield simulador
    obtener_configuracion.cache_clear()


@pytest.fixture
def cliente(mediamtx):
    """Cliente HTTP contra una instancia limpia de la app (con su ciclo de vida)."""
    with TestClient(crear_aplicacion()) as cliente_prueba:
        yield cliente_prueba
