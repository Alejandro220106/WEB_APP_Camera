"""Pruebas de /api/salud, /api/camaras y de lo que NO debe estar expuesto."""

import httpx

from tests.conftest import API


def test_salud_ok_con_mediamtx(cliente, mediamtx):
    mediamtx.get(f"{API}/v3/paths/list").respond(json={"items": [{"name": "cam1", "ready": True}]})
    respuesta = cliente.get("/api/salud")
    assert respuesta.status_code == 200
    assert respuesta.json() == {
        "estado": "ok", "mediamtx": True, "camaras_listas": 1, "camaras_total": 4,
    }


def test_salud_503_sin_mediamtx(cliente, mediamtx):
    mediamtx.get(f"{API}/v3/paths/list").mock(side_effect=httpx.ConnectError("caído"))
    respuesta = cliente.get("/api/salud")
    assert respuesta.status_code == 503
    assert respuesta.json()["estado"] == "degradado"


def test_documentacion_desactivada(cliente):
    for ruta in ("/docs", "/redoc", "/openapi.json"):
        assert cliente.get(ruta).status_code == 404


def test_camaras_con_mediamtx_funcionando(cliente, mediamtx):
    mediamtx.get(f"{API}/v3/paths/list").respond(
        json={
            "items": [
                {"name": "cam1", "ready": True},
                {"name": "cam2", "ready": False},
                # Path ajeno a la lista blanca: jamás debe aparecer en la respuesta.
                {"name": "secreto", "ready": True},
            ]
        }
    )
    datos = cliente.get("/api/camaras").json()

    assert datos["mediamtx"] is True
    estado = {c["id"]: c["transmitiendo"] for c in datos["camaras"]}
    assert estado == {"cam1": True, "cam2": False, "cam3": False, "cam4": False}


def test_camaras_con_mediamtx_caido(cliente, mediamtx):
    mediamtx.get(f"{API}/v3/paths/list").mock(side_effect=httpx.ConnectError("caído"))
    respuesta = cliente.get("/api/camaras")

    # No es un error HTTP: la página necesita poder mostrar "servidor caído".
    assert respuesta.status_code == 200
    datos = respuesta.json()
    assert datos["mediamtx"] is False
    assert not any(c["transmitiendo"] for c in datos["camaras"])


def test_camaras_con_respuesta_malformada(cliente, mediamtx):
    mediamtx.get(f"{API}/v3/paths/list").respond(text="esto no es JSON")
    assert cliente.get("/api/camaras").json()["mediamtx"] is False
