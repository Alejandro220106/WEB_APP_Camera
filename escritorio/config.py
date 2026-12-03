"""Configuración persistente de la app de escritorio.

La dirección del servidor se guarda en ``%APPDATA%\\GaleronEnVivo\\config.json``
(carpeta del usuario, no junto al .exe): así el ejecutable puede vivir en
"Archivos de programa" sin permisos de escritura y cada usuario de Windows
tiene su propia configuración.
"""

import json
import os
from pathlib import Path
from urllib.parse import urlsplit

# Por defecto, la VM de pruebas (puerto 8080 redirigido por VirtualBox).
SERVIDOR_POR_DEFECTO = "http://127.0.0.1:8080"

CARPETA = Path(os.environ.get("APPDATA", Path.home())) / "GaleronEnVivo"
ARCHIVO = CARPETA / "config.json"


def normalizar_servidor(texto: str) -> str:
    """Valida y limpia la dirección escrita por el usuario.

    Acepta ``192.168.10.2:8080`` (agrega ``http://``) y quita la barra final.
    Lanza ``ValueError`` con un mensaje en español si no es una dirección
    http/https válida: nunca se carga un esquema como ``file://``.
    """
    texto = texto.strip().rstrip("/")
    if "://" not in texto:
        texto = f"http://{texto}"
    partes = urlsplit(texto)
    if partes.scheme not in ("http", "https") or not partes.hostname:
        raise ValueError("Escriba una dirección como http://192.168.10.2:8080")
    if partes.path or partes.query or partes.fragment:
        raise ValueError("Escriba solo la dirección del servidor, sin rutas")
    try:
        partes.port  # noqa: B018 — fuerza la validación del puerto
    except ValueError as error:
        raise ValueError("El puerto no es válido") from error
    return texto


def cargar_servidor() -> str:
    """Devuelve el servidor guardado, o el de la VM si no hay (o está dañado)."""
    try:
        datos = json.loads(ARCHIVO.read_text(encoding="utf-8"))
        return normalizar_servidor(datos["servidor"])
    except (OSError, ValueError, KeyError, TypeError):
        return SERVIDOR_POR_DEFECTO


def guardar_servidor(servidor: str) -> None:
    """Guarda el servidor ya validado para las próximas ejecuciones."""
    CARPETA.mkdir(parents=True, exist_ok=True)
    ARCHIVO.write_text(json.dumps({"servidor": servidor}, indent=2), encoding="utf-8")
