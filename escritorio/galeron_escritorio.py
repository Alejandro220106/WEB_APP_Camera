"""App de escritorio "Galerón en vivo".

Es una ventana nativa (WebView2, el motor de Edge) que muestra el mosaico que
sirve la Raspberry Pi. No duplica lógica: video, reconexión y estados son los
mismos de la página web. Lo propio de esta app es:
  - comprobar el servidor ANTES de abrirlo y explicar el problema si no responde;
  - recordar la dirección del servidor;
  - F11 / --pantalla-completa para un monitor dedicado.

Uso:  python escritorio/galeron_escritorio.py [--pantalla-completa]
"""

import html
import sys
import urllib.error
import urllib.request

import webview
from config import cargar_servidor, guardar_servidor, normalizar_servidor
from instancia_unica import asegurar_instancia_unica

TITULO = "Galerón en vivo · Pollera El Gallón"

# Se inyecta en cada página cargada: F11 alterna pantalla completa y se quita el
# menú contextual (es una app, no un navegador).
JS_COMPORTAMIENTO = """
document.addEventListener("keydown", (e) => {
  if (e.key === "F11") { e.preventDefault(); window.pywebview.api.alternar_pantalla_completa(); }
});
document.addEventListener("contextmenu", (e) => e.preventDefault());
"""

PAGINA_ERROR = """<!doctype html><html lang="es"><meta charset="utf-8">
<body style="margin:0;height:100vh;display:grid;place-items:center;background:#0e1116;
             color:#e6e9ef;font-family:system-ui,'Segoe UI',sans-serif">
<main style="width:min(480px,90vw)">
  <h1 style="font-size:20px">No se pudo conectar con las cámaras</h1>
  <p style="color:#9aa3b2">{motivo}</p>
  <label for="srv" style="font-size:14px">Dirección del servidor</label>
  <input id="srv" value="{servidor}" style="display:block;width:100%;margin:8px 0 16px;
         padding:8px;font-size:15px;background:#171b22;color:#e6e9ef;border:1px solid #2a303b">
  <button onclick="conectar()" style="padding:8px 16px;font-size:15px">Guardar y reintentar</button>
  <p id="msg" role="status" style="color:#f5a524;min-height:1.5em"></p>
</main>
<script>
async function conectar() {{
  document.getElementById("msg").textContent = "Conectando…";
  const error = await window.pywebview.api.conectar(document.getElementById("srv").value);
  if (error) document.getElementById("msg").textContent = error;
}}
</script></body></html>"""


def comprobar_servidor(servidor: str) -> str | None:
    """Consulta /api/salud. Devuelve None si responde, o el motivo del fallo en español.

    Un 503 (MediaMTX caído) se acepta: la app SÍ está y la página misma mostrará
    "Sin señal" y reconectará sola cuando MediaMTX vuelva.
    """
    try:
        with urllib.request.urlopen(f"{servidor}/api/salud", timeout=5):  # noqa: S310
            return None
    except urllib.error.HTTPError as error:
        return None if error.code == 503 else f"El servidor respondió con error {error.code}."
    except (urllib.error.URLError, TimeoutError, OSError):
        return f"No se encontró el servidor en {servidor}. ¿Está encendida la Raspberry Pi y "\
               "este equipo está en la red de la pollera o en Tailscale?"


class Api:
    """Funciones de Python que la página puede llamar con window.pywebview.api.*"""

    def __init__(self) -> None:
        # Con "_" delante: pywebview NO expone (ni recorre) atributos privados hacia JS.
        self._ventana: webview.Window | None = None

    def conectar(self, texto: str) -> str | None:
        """Valida, comprueba y, si todo está bien, guarda y abre el mosaico."""
        try:
            servidor = normalizar_servidor(texto)
        except ValueError as error:
            return str(error)
        if motivo := comprobar_servidor(servidor):
            return motivo
        guardar_servidor(servidor)
        self._ventana.load_url(f"{servidor}/")
        return None

    def alternar_pantalla_completa(self) -> None:
        self._ventana.toggle_fullscreen()


def pagina_error(servidor: str, motivo: str) -> str:
    """Página de error con los textos escapados (nunca se inyecta HTML del usuario)."""
    return PAGINA_ERROR.format(motivo=html.escape(motivo), servidor=html.escape(servidor))


def main() -> None:
    # Antes de todo: si ya hay una ventana abierta, se trae al frente y se sale.
    asegurar_instancia_unica(TITULO)
    servidor = cargar_servidor()
    api = Api()
    motivo = comprobar_servidor(servidor)
    ventana = webview.create_window(
        TITULO,
        url=f"{servidor}/" if motivo is None else None,
        html=pagina_error(servidor, motivo) if motivo else None,
        js_api=api,
        width=1280,
        height=720,
        min_size=(640, 400),
        background_color="#0e1116",  # sin destello blanco al abrir
        fullscreen="--pantalla-completa" in sys.argv,
    )
    api._ventana = ventana
    ventana.events.loaded += lambda: ventana.evaluate_js(JS_COMPORTAMIENTO)
    # debug=False: sin herramientas de desarrollador.
    # private_mode=True: no guarda cookies ni caché entre ejecuciones.
    webview.start(debug=False, private_mode=True)


if __name__ == "__main__":
    main()
