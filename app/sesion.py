"""Inicio de sesión: protege TODA la app cuando se publica en internet.

Diseño (sin dependencias extra más allá de bcrypt):
- Un solo usuario de la pollera, definido en el .env. La contraseña nunca se
  guarda en claro: solo su hash bcrypt (ver RASPBERRY.md).
- La sesión es una cookie firmada con HMAC-SHA256: "usuario|vence|firma".
  Sin base de datos: si alguien altera la cookie, la firma deja de coincidir.
- Límite de intentos por IP contra ataques de fuerza bruta.
Libres sin sesión: /api/salud (Uptime Kuma), /login y los estáticos.
"""

import hashlib
import hmac
import secrets
import time
from urllib.parse import parse_qs

import bcrypt
from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response

from app.config import obtener_configuracion

COOKIE = "galeron_sesion"
RUTAS_LIBRES = ("/api/salud", "/login", "/static/")
MAX_FALLOS, BLOQUEO_S = 5, 15 * 60

router = APIRouter(tags=["sesion"])
# IP → (fallos consecutivos, momento hasta el que queda bloqueada).
# En memoria: un reinicio la limpia, aceptable para un solo servidor.
_intentos: dict[str, tuple[int, float]] = {}
# Si el .env no trae secreto, se genera uno al arrancar (las sesiones se
# pierden al reiniciar el servicio, pero nunca queda un secreto por defecto).
_secreto_temporal = secrets.token_hex(32)


def _secreto() -> bytes:
    return (obtener_configuracion().secreto_sesion or _secreto_temporal).encode()


def _firmar(texto: str) -> str:
    return hmac.new(_secreto(), texto.encode(), hashlib.sha256).hexdigest()


def poner_cookie(respuesta: Response, usuario: str) -> Response:
    """Entrega (o renueva) la cookie firmada con vencimiento a ``sesion_dias``."""
    config = obtener_configuracion()
    segundos = config.sesion_dias * 86400
    datos = f"{usuario}|{int(time.time()) + segundos}"
    respuesta.set_cookie(
        COOKIE,
        f"{datos}|{_firmar(datos)}",
        max_age=segundos,
        httponly=True,
        secure=config.cookie_segura,
        samesite="lax",
    )
    return respuesta


def sesion_valida(valor: str | None) -> bool:
    """Firma correcta (comparación en tiempo constante) y sin vencer."""
    try:
        usuario, vence, firma = (valor or "").rsplit("|", 2)
        firma_ok = hmac.compare_digest(firma, _firmar(f"{usuario}|{vence}"))
        return firma_ok and int(vence) > time.time()
    except ValueError:
        return False


def ip_cliente(request: Request) -> str:
    """IP real del visitante. Tailscale Funnel entrega las peticiones desde
    127.0.0.1 con X-Forwarded-For; solo en ese caso se confía en la cabecera
    (si no, cualquiera podría inventarse una IP y saltarse el límite)."""
    directa = request.client.host if request.client else "?"
    reenviada = request.headers.get("x-forwarded-for", "")
    if directa == "127.0.0.1" and reenviada:
        return reenviada.split(",")[0].strip()
    return directa


async def exigir_sesion(request: Request, siguiente):
    """Middleware: sin sesión válida, la página redirige al login y la API da 401."""
    config = obtener_configuracion()
    ruta = request.url.path
    if not config.login_activo or ruta.startswith(RUTAS_LIBRES):
        return await siguiente(request)
    if sesion_valida(request.cookies.get(COOKIE)):
        respuesta = await siguiente(request)
        # Renovación deslizante: cada vez que se abre la página el plazo vuelve
        # a contar desde hoy. Solo en "/" (no en cada trozo de video).
        if ruta == "/":
            poner_cookie(respuesta, request.cookies[COOKIE].rsplit("|", 2)[0])
        return respuesta
    if ruta.startswith("/api/"):
        return JSONResponse({"detail": "Inicie sesión"}, status_code=401)
    return RedirectResponse("/login", status_code=303)


ERRORES = {
    "1": "Usuario o contraseña incorrectos.",
    "bloqueado": "Demasiados intentos. Espere 15 minutos.",
}


@router.get("/login", response_class=HTMLResponse)
async def pantalla_login(request: Request, error: str = "") -> Response:
    """Formulario de acceso. El error llega por la URL solo como clave fija:
    nunca se muestra texto arbitrario recibido del usuario."""
    from app.rutas.paginas import plantillas  # import local: evita un ciclo

    # Con sesión vigente, "atrás" no debe volver a pedir la contraseña.
    if sesion_valida(request.cookies.get(COOKIE)):
        return RedirectResponse("/", status_code=303)

    contexto = {"titulo": obtener_configuracion().titulo, "error": ERRORES.get(error)}
    return plantillas.TemplateResponse(
        request, "login.html", contexto, headers={"Cache-Control": "no-store"}
    )


@router.post("/login")
async def iniciar_sesion(request: Request) -> Response:
    """Valida usuario y contraseña (formulario HTML) y entrega la cookie."""
    config, ip, ahora = obtener_configuracion(), ip_cliente(request), time.time()
    fallos, hasta = _intentos.get(ip, (0, 0.0))
    if hasta > ahora:
        return RedirectResponse("/login?error=bloqueado", status_code=303)

    # Formulario simple (application/x-www-form-urlencoded) sin python-multipart.
    campos = parse_qs((await request.body())[:4096].decode(errors="replace"))
    usuario = campos.get("usuario", [""])[0]
    clave = campos.get("clave", [""])[0].encode()[:72]  # bcrypt usa máx. 72 bytes
    usuario_ok = hmac.compare_digest(usuario, config.usuario)
    # Se verifica bcrypt aunque el usuario falle: mismo tiempo de respuesta,
    # así no se puede adivinar qué usuarios existen midiendo la demora.
    hash_guardado = (config.clave_hash or "$2b$12$" + "x" * 53).encode()
    try:
        clave_ok = bcrypt.checkpw(clave, hash_guardado)
    except ValueError:
        clave_ok = False

    if not (usuario_ok and clave_ok and config.clave_hash):
        fallos += 1
        _intentos[ip] = (fallos, ahora + BLOQUEO_S if fallos >= MAX_FALLOS else 0.0)
        return RedirectResponse("/login?error=1", status_code=303)

    _intentos.pop(ip, None)
    return poner_cookie(RedirectResponse("/", status_code=303), usuario)


@router.post("/logout")
async def cerrar_sesion() -> Response:
    respuesta = RedirectResponse("/login", status_code=303)
    respuesta.delete_cookie(COOKIE)
    return respuesta
