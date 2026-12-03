"""Pruebas del proxy de señalización WHEP."""

import httpx
import pytest

from tests.conftest import WEBRTC

SDP = {"Content-Type": "application/sdp"}
TRICKLE = {"Content-Type": "application/trickle-ice-sdpfrag"}
SESION = "0f1e2d3c-4b5a-4687-9a8b-7c6d5e4f3a2b"


def test_post_correcto_reescribe_location(cliente, mediamtx):
    mediamtx.post(f"{WEBRTC}/cam1/whep").respond(
        201,
        content=b"v=0 respuesta",
        headers={"Location": f"/cam1/whep/{SESION}", "ETag": '"abc"', "Link": "<stun:x>"},
    )
    respuesta = cliente.post("/api/camaras/cam1/whep", content="v=0 oferta", headers=SDP)

    assert respuesta.status_code == 201
    assert respuesta.content == b"v=0 respuesta"
    # La dirección interna de MediaMTX nunca llega al navegador.
    assert respuesta.headers["location"] == f"/api/camaras/cam1/whep/{SESION}"
    assert respuesta.headers["etag"] == '"abc"'
    assert respuesta.headers["link"] == "<stun:x>"


@pytest.mark.parametrize(
    ("ruta", "cuerpo", "cabeceras", "esperado"),
    [
        ("/api/camaras/cam9/whep", "v=0", SDP, 404),  # fuera de la lista blanca
        ("/api/camaras/cam1/whep", "{}", {"Content-Type": "application/json"}, 415),
        ("/api/camaras/cam1/whep", "", SDP, 413),  # oferta vacía
        ("/api/camaras/cam1/whep", "x" * (64 * 1024 + 1), SDP, 413),  # demasiado grande
    ],
)
def test_post_rechaza_peticiones_invalidas(cliente, ruta, cuerpo, cabeceras, esperado):
    # No se simula ninguna ruta: si el proxy llamara a MediaMTX, respx fallaría.
    assert cliente.post(ruta, content=cuerpo, headers=cabeceras).status_code == esperado


@pytest.mark.parametrize(
    ("respuesta_mediamtx", "esperado"),
    [
        (httpx.Response(400), 400),  # oferta que MediaMTX no entiende
        (httpx.Response(404), 503),  # la cámara no está publicando
        (httpx.Response(500), 502),  # cualquier otra cosa
        (httpx.ConnectError("caído"), 502),
        (httpx.ReadTimeout("lento"), 504),
    ],
)
def test_post_traduce_fallos_de_mediamtx(cliente, mediamtx, respuesta_mediamtx, esperado):
    mediamtx.post(f"{WEBRTC}/cam1/whep").mock(side_effect=[respuesta_mediamtx])
    respuesta = cliente.post("/api/camaras/cam1/whep", content="v=0", headers=SDP)

    assert respuesta.status_code == esperado
    assert "mediamtx" not in respuesta.text.lower()  # sin detalles internos


def test_sesion_que_no_es_uuid_se_rechaza(cliente):
    assert cliente.delete("/api/camaras/cam1/whep/no-es-uuid").status_code == 422


def test_patch_reenvia_fragmento_e_if_match(cliente, mediamtx):
    ruta = mediamtx.patch(f"{WEBRTC}/cam1/whep/{SESION}").respond(204)
    cabeceras = {**TRICKLE, "If-Match": '"abc"'}
    respuesta = cliente.patch(f"/api/camaras/cam1/whep/{SESION}", content="a=x", headers=cabeceras)

    assert respuesta.status_code == 204
    assert ruta.calls.last.request.headers["if-match"] == '"abc"'


def test_patch_con_tipo_incorrecto(cliente):
    ruta = f"/api/camaras/cam1/whep/{SESION}"
    assert cliente.patch(ruta, content="a=x", headers=SDP).status_code == 415


@pytest.mark.parametrize("estado_mediamtx", [200, 404])
def test_delete_es_idempotente(cliente, mediamtx, estado_mediamtx):
    mediamtx.delete(f"{WEBRTC}/cam1/whep/{SESION}").respond(estado_mediamtx)
    assert cliente.delete(f"/api/camaras/cam1/whep/{SESION}").status_code == 204
