"""Pruebas del login: protección de rutas, cookie firmada y límite de intentos."""

import bcrypt
import pytest

from app import sesion

FORM = {"Content-Type": "application/x-www-form-urlencoded"}


@pytest.fixture
def con_login(monkeypatch, mediamtx):
    monkeypatch.setenv("GALERON_LOGIN_ACTIVO", "true")
    monkeypatch.setenv("GALERON_COOKIE_SEGURA", "false")  # TestClient usa http
    monkeypatch.setenv("GALERON_CLAVE_HASH", bcrypt.hashpw(b"gallina", bcrypt.gensalt(4)).decode())
    sesion._intentos.clear()


def entrar(cliente, clave="gallina"):
    return cliente.post(
        "/login", content=f"usuario=pollera&clave={clave}", headers=FORM, follow_redirects=False
    )


def test_sin_sesion_redirige_y_api_da_401(con_login, cliente):
    assert cliente.get("/", follow_redirects=False).headers["location"] == "/login"
    assert cliente.get("/api/camaras").status_code == 401
    assert cliente.get("/api/camaras/cam1/hls/index.m3u8").status_code == 401
    # Una cookie inventada o alterada no sirve: la firma HMAC no coincide.
    cliente.cookies.set(sesion.COOKIE, "pollera|9999999999|firmafalsa")
    assert cliente.get("/api/camaras").status_code == 401


def test_salud_queda_libre(con_login, cliente, mediamtx):
    mediamtx.get(url__regex=".*").respond(200, json={"items": []})
    assert cliente.get("/api/salud").status_code != 401


def test_login_correcto_da_cookie_httponly(con_login, cliente):
    r = entrar(cliente)
    assert r.headers["location"] == "/"
    assert "httponly" in r.headers["set-cookie"].lower()
    assert cliente.get("/", follow_redirects=False).status_code == 200


def test_bloqueo_tras_cinco_fallos(con_login, cliente):
    for _ in range(5):
        assert entrar(cliente, "mala").headers["location"] == "/login?error=1"
    # Ni la contraseña correcta entra durante el bloqueo.
    assert entrar(cliente).headers["location"] == "/login?error=bloqueado"


def test_sesion_permanente_se_renueva_en_cada_visita(con_login, cliente):
    entrar(cliente)
    r = cliente.get("/", follow_redirects=False)
    assert r.status_code == 200
    assert "max-age=34560000" in r.headers["set-cookie"].lower()  # 400 días


def test_pantalla_login_muestra_solo_errores_conocidos(con_login, cliente):
    assert "incorrectos" in cliente.get("/login?error=1").text
    assert "<script>x" not in cliente.get("/login?error=<script>x").text


def test_login_con_sesion_vigente_va_directo(con_login, cliente):
    assert cliente.get("/login").headers["cache-control"] == "no-store"
    entrar(cliente)
    assert cliente.get("/login", follow_redirects=False).headers["location"] == "/"
