"""Proxy de señalización WHEP entre el navegador y MediaMTX.

WHEP (WebRTC-HTTP Egress Protocol, RFC 9725) negocia una conexión WebRTC con
peticiones HTTP sencillas:

1. ``POST``   el navegador envía su oferta SDP y recibe la respuesta SDP (201).
2. ``PATCH``  intercambio posterior de candidatos ICE (siguiente commit).
3. ``DELETE`` cierre ordenado de la sesión (siguiente commit).

Aquí solo viaja la NEGOCIACIÓN (unos pocos KB de texto). El video fluye
después directamente de MediaMTX al navegador por el puerto ICE 8189, así que
Python nunca toca un solo paquete de video.
"""

import logging
import time
from typing import Annotated
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response

from app.config import Configuracion, obtener_configuracion

router = APIRouter(prefix="/api/camaras", tags=["whep"])
# Registro de la app (va a journald vía systemd). Nunca se registran las ofertas
# SDP: contienen IPs internas y credenciales ICE de la sesión.
registro = logging.getLogger("galeron.whep")

TIPO_SDP = "application/sdp"
# Una oferta SDP real ronda 3–6 KB. 64 KB deja margen de sobra y evita que
# alguien sature la Raspberry Pi enviando cuerpos enormes.
TAMANO_MAXIMO_SDP = 64 * 1024


def validar_camara(
    cam: str, config: Annotated[Configuracion, Depends(obtener_configuracion)]
) -> str:
    """Dependencia: acepta solo cámaras de la lista blanca.

    Sin esta validación el proxy serviría para pedirle a MediaMTX cualquier
    path, incluso rutas que no son cámaras. Se responde 404 (y no 403) para no
    confirmar qué nombres existen.
    """
    if cam not in config.camaras:
        raise HTTPException(status_code=404, detail="Cámara no encontrada")
    return cam


def obtener_cliente(request: Request) -> httpx.AsyncClient:
    """Devuelve el cliente HTTP compartido, creado una sola vez al arrancar (ver main.py).

    Reutilizar el cliente mantiene vivas las conexiones con MediaMTX en vez de
    abrir una nueva en cada petición, lo que en la Raspberry Pi se nota.
    """
    return request.app.state.cliente_mediamtx


async def reenviar(cliente: httpx.AsyncClient, metodo: str, url: str, **kwargs) -> httpx.Response:
    """Envía la petición a MediaMTX y traduce los fallos de red a errores HTTP claros.

    - 504 si MediaMTX tarda más que ``tiempo_espera`` (está saturado o colgado).
    - 502 si no se puede conectar (servicio caído o reiniciándose).
    El detalle técnico de la excepción no se expone al cliente.
    """
    try:
        return await cliente.request(metodo, url, **kwargs)
    except httpx.TimeoutException as error:
        registro.warning("MediaMTX no respondió a tiempo: %s %s", metodo, url)
        raise HTTPException(
            status_code=504, detail="El servidor de video no respondió a tiempo"
        ) from error
    except httpx.HTTPError as error:
        registro.warning("MediaMTX no disponible (%s): %s %s", type(error).__name__, metodo, url)
        raise HTTPException(
            status_code=502, detail="El servidor de video no está disponible"
        ) from error


@router.post("/{cam}/whep", status_code=201)
async def iniciar_sesion(
    request: Request,
    cam: Annotated[str, Depends(validar_camara)],
    cliente: Annotated[httpx.AsyncClient, Depends(obtener_cliente)],
) -> Response:
    """Recibe la oferta SDP del navegador y devuelve la respuesta de MediaMTX."""
    tipo = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if tipo != TIPO_SDP:
        raise HTTPException(status_code=415, detail="Se esperaba Content-Type application/sdp")

    oferta = await request.body()
    if not oferta or len(oferta) > TAMANO_MAXIMO_SDP:
        raise HTTPException(status_code=413, detail="Oferta SDP vacía o demasiado grande")

    inicio = time.perf_counter()
    respuesta = await reenviar(
        cliente, "POST", f"/{cam}/whep", content=oferta, headers={"Content-Type": TIPO_SDP}
    )
    # Una línea por negociación: cámara, resultado de MediaMTX y cuánto tardó.
    # Duraciones altas de forma sostenida indican una Pi saturada o una cámara lenta.
    registro.info(
        "negociacion cam=%s estado=%s duracion_ms=%.0f",
        cam, respuesta.status_code, (time.perf_counter() - inicio) * 1000,
    )
    if respuesta.status_code == 400:
        # MediaMTX no pudo interpretar la oferta: el error es del cliente.
        raise HTTPException(status_code=400, detail="Oferta SDP inválida")
    if respuesta.status_code == 404:
        # La cámara está en la lista blanca pero no está publicando video.
        raise HTTPException(status_code=503, detail="La cámara no está transmitiendo")
    if respuesta.status_code != 201:
        raise HTTPException(status_code=502, detail="Respuesta inesperada del servidor de video")

    # MediaMTX responde "Location: /cam1/whep/<id-de-sesión>". Se reescribe a una
    # ruta de ESTA aplicación para que el navegador no conozca la dirección interna.
    sesion = respuesta.headers.get("location", "").rstrip("/").rsplit("/", 1)[-1]
    cabeceras = {"Location": f"/api/camaras/{cam}/whep/{sesion}"}
    # ETag, Accept-Patch y Link (servidores ICE) los necesita el cliente WHEP.
    for nombre in ("etag", "accept-patch", "link"):
        if nombre in respuesta.headers:
            cabeceras[nombre.title()] = respuesta.headers[nombre]

    return Response(
        content=respuesta.content, status_code=201, media_type=TIPO_SDP, headers=cabeceras
    )


TIPO_TRICKLE = "application/trickle-ice-sdpfrag"


def validar_sesion(sesion: UUID) -> str:
    """Dependencia: el id de sesión debe ser un UUID (así los genera MediaMTX).

    FastAPI convierte y valida el parámetro como ``UUID`` y responde 422 si no
    lo es. Con eso es imposible colar ``../`` u otros caminos hacia rutas
    internas de MediaMTX a través del proxy.
    """
    return str(sesion)


@router.patch("/{cam}/whep/{sesion}", status_code=204)
async def actualizar_sesion(
    request: Request,
    cam: Annotated[str, Depends(validar_camara)],
    sesion: Annotated[str, Depends(validar_sesion)],
    cliente: Annotated[httpx.AsyncClient, Depends(obtener_cliente)],
) -> Response:
    """Reenvía los candidatos ICE que el navegador descubre después de la oferta.

    Es el "trickle ICE": en lugar de esperar a conocer todas sus direcciones,
    el navegador manda la oferta enseguida y luego va agregando candidatos,
    lo que acorta el tiempo hasta ver la primera imagen.
    """
    tipo = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if tipo != TIPO_TRICKLE:
        raise HTTPException(status_code=415, detail=f"Se esperaba Content-Type {TIPO_TRICKLE}")

    fragmento = await request.body()
    if len(fragmento) > TAMANO_MAXIMO_SDP:
        raise HTTPException(status_code=413, detail="Fragmento ICE demasiado grande")

    cabeceras = {"Content-Type": TIPO_TRICKLE}
    # If-Match ata el fragmento a la sesión correcta (protege contra reinicios de ICE).
    if "if-match" in request.headers:
        cabeceras["If-Match"] = request.headers["if-match"]

    respuesta = await reenviar(
        cliente, "PATCH", f"/{cam}/whep/{sesion}", content=fragmento, headers=cabeceras
    )
    if respuesta.status_code == 400:
        # MediaMTX valida el fragmento antes de buscar la sesión.
        raise HTTPException(status_code=400, detail="Fragmento ICE inválido")
    if respuesta.status_code == 404:
        raise HTTPException(status_code=404, detail="La sesión ya no existe")
    if respuesta.status_code >= 400:
        raise HTTPException(status_code=502, detail="No se pudo actualizar la sesión")
    return Response(status_code=204)


@router.delete("/{cam}/whep/{sesion}", status_code=204)
async def cerrar_sesion(
    cam: Annotated[str, Depends(validar_camara)],
    sesion: Annotated[str, Depends(validar_sesion)],
    cliente: Annotated[httpx.AsyncClient, Depends(obtener_cliente)],
) -> Response:
    """Cierra la sesión en MediaMTX en cuanto el navegador deja de mirar.

    Si no se cerrara, MediaMTX mantendría la conexión hasta agotar su propio
    tiempo de espera, gastando ancho de banda y CPU de la Raspberry Pi.
    Una sesión inexistente (404) se trata como éxito: el objetivo, que la
    sesión no exista, ya se cumple (operación idempotente).
    """
    respuesta = await reenviar(cliente, "DELETE", f"/{cam}/whep/{sesion}")
    if respuesta.status_code >= 400 and respuesta.status_code != 404:
        raise HTTPException(status_code=502, detail="No se pudo cerrar la sesión")
    return Response(status_code=204)
