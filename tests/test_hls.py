"""Pruebas del proxy HLS: lista blanca, nombres de archivo y errores de MediaMTX."""

import httpx
import pytest

from tests.conftest import HLS


def test_entrega_lista_y_reenvia_parametros_llhls(cliente, mediamtx):
    ruta = mediamtx.get(f"{HLS}/cam1/index.m3u8").respond(200, text="#EXTM3U\n")
    r = cliente.get("/api/camaras/cam1/hls/index.m3u8?_HLS_msn=5&_HLS_part=2&otro=x")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/vnd.apple.mpegurl")
    assert r.headers["cache-control"] == "no-store"
    # Solo pasan los parámetros de LL-HLS; "otro" se descarta.
    assert dict(ruta.calls.last.request.url.params) == {
        "_HLS_msn": "5",
        "_HLS_part": "2",
        "cookieCheck": "1",
    }


def test_entrega_trozo_mp4(cliente, mediamtx):
    mediamtx.get(f"{HLS}/cam2/abc_part3.mp4").respond(200, content=b"\x00\x01")
    r = cliente.get("/api/camaras/cam2/hls/abc_part3.mp4")
    assert r.status_code == 200 and r.content == b"\x00\x01"
    assert r.headers["content-type"] == "video/mp4"


@pytest.mark.parametrize(
    "url",
    [
        "/api/camaras/cam9/hls/index.m3u8",  # cámara fuera de la lista blanca
        "/api/camaras/cam1/hls/index.html",  # extensión no permitida
        "/api/camaras/cam1/hls/..%2Fsecreto.m3u8",  # intento de salir de la carpeta
        "/api/camaras/cam1/hls/a.b.mp4",  # punto extra
    ],
)
def test_rechaza_rutas_no_permitidas(cliente, mediamtx, url):
    assert cliente.get(url).status_code == 404
    assert not mediamtx.calls  # nunca se llegó a MediaMTX


def test_camara_sin_transmision_da_404(cliente, mediamtx):
    mediamtx.get(f"{HLS}/cam3/index.m3u8").respond(404)
    assert cliente.get("/api/camaras/cam3/hls/index.m3u8").status_code == 404


def test_mediamtx_caido_da_502_y_lento_504(cliente, mediamtx):
    mediamtx.get(f"{HLS}/cam1/index.m3u8").mock(side_effect=httpx.ConnectError("caído"))
    assert cliente.get("/api/camaras/cam1/hls/index.m3u8").status_code == 502
    mediamtx.get(f"{HLS}/cam1/index.m3u8").mock(side_effect=httpx.ReadTimeout("lento"))
    assert cliente.get("/api/camaras/cam1/hls/index.m3u8").status_code == 504
