"""Configuración central de la aplicación.

Todo valor que cambie entre entornos (laptop, VM de pruebas, Raspberry Pi real)
se lee de variables de entorno con el prefijo ``GALERON_`` o de un archivo
``.env``. El código nunca lleva direcciones ni credenciales escritas a mano.

Ejemplo: ``GALERON_MEDIAMTX_WEBRTC_URL=http://127.0.0.1:8889``
"""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Configuracion(BaseSettings):
    """Parámetros de ejecución, validados por pydantic al arrancar.

    Si un valor llega con un tipo inválido (por ejemplo un timeout "abc"),
    la aplicación falla al iniciar con un mensaje claro, en lugar de fallar
    más tarde en medio de una transmisión.
    """

    model_config = SettingsConfigDict(
        env_prefix="GALERON_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",  # el .env también trae variables de MediaMTX; se ignoran aquí
    )

    # --- MediaMTX ----------------------------------------------------------------
    # Ambos escuchan SOLO en 127.0.0.1: el navegador nunca habla con MediaMTX
    # directamente para la señalización; siempre pasa por esta aplicación.
    mediamtx_webrtc_url: str = "http://127.0.0.1:8889"
    mediamtx_api_url: str = "http://127.0.0.1:9997"
    # Servidor LL-HLS (acceso desde internet). También solo local.
    mediamtx_hls_url: str = "http://127.0.0.1:8888"

    # Reproducción de lo grabado. También solo local.
    mediamtx_playback_url: str = "http://127.0.0.1:9996"

    # Carpeta temporal de los trozos grabados. Vacío = /tmp del servicio.
    carpeta_clips: str = ""

    # Tiempo máximo (segundos) para esperar a MediaMTX. Si no responde en ese
    # lapso se devuelve un error claro y el navegador reintenta por su cuenta.
    tiempo_espera: float = Field(default=5.0, gt=0, le=30)

    # --- Cámaras -------------------------------------------------------------------
    # Lista blanca: clave = nombre del path en MediaMTX, valor = nombre visible.
    # El proxy WHEP rechaza cualquier path que no esté aquí, así nadie puede
    # usarlo para alcanzar otros recursos de MediaMTX.
    camaras: dict[str, str] = {
        "cam1": "Cámara 1",
        "cam2": "Cámara 2",
        "cam3": "Cámara 3",
        "cam4": "Cámara 4",
    }

    # Archivo que escribe el servicio de temperatura (en RAM, no gasta la microSD).
    estado_temperatura: str = "/run/galeron/estado.json"

    # --- Inicio de sesión (obligatorio al publicar en internet) --------------------
    login_activo: bool = True
    usuario: str = "pollera"
    # Hash bcrypt de la contraseña (ver RASPBERRY.md). Vacío = nadie entra.
    clave_hash: str = ""
    # Secreto para firmar la cookie: 64 caracteres hex (secrets.token_hex(32)).
    secreto_sesion: str = ""
    # Sesión "permanente": 400 días es el máximo que aceptan Chrome y Safari, y la
    # cookie se renueva en cada visita, así que con usarla una vez al año no vence.
    sesion_dias: int = Field(default=400, gt=0, le=400)
    # Secure: la cookie solo viaja por HTTPS (Funnel). En la LAN por http, poner false.
    cookie_segura: bool = True

    # Título que se muestra en el encabezado de la página.
    titulo: str = "Galerón en vivo · Pollera El Gallón"


@lru_cache
def obtener_configuracion() -> Configuracion:
    """Devuelve una única instancia de la configuración (patrón singleton).

    ``lru_cache`` evita releer el .env en cada petición. Se usa además como
    dependencia de FastAPI, lo que permite sustituirla fácilmente en las pruebas
    con ``app.dependency_overrides``.
    """
    return Configuracion()
