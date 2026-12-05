/**
 * Mosaico de cámaras: conecta cada recuadro, lo mantiene vivo y lo reconecta.
 *
 * Decisiones de diseño:
 * - Cada cámara es independiente: si una falla, las demás siguen en vivo.
 * - Reconexión con espera exponencial (1, 2, 4… hasta 30 s) + un margen
 *   aleatorio ("jitter"): tras un corte de luz, las 4 cámaras no golpean al
 *   servidor en el mismo instante.
 * - Con la pestaña oculta se cierran las sesiones: nadie está mirando, así que
 *   no tiene sentido gastar ancho de banda de la Raspberry Pi ni de la red.
 * - Clic en una cámara → vista ampliada; "Ver las 4", Esc o "atrás" → mosaico.
 * - Transporte: en la LAN (http) WebRTC, ~0.2 s de atraso; por internet
 *   (Tailscale Funnel, siempre https) LL-HLS, ~1–3 s, porque WebRTC no pasa
 *   por el túnel. Ambos clientes tienen la misma interfaz.
 */
(() => {
  "use strict";

  const ESPERA_MINIMA_MS = 1000;
  const ESPERA_MAXIMA_MS = 30000;
  // Si una negociación no llega a "En vivo" en este lapso (ICE colgado, red
  // inestable), se da por fallida y entra al ciclo normal de reintentos.
  const LIMITE_CONEXION_MS = 15000;
  // "?hls=1" fuerza HLS dentro de la LAN: sirve para probar y diagnosticar.
  const USAR_HLS =
    location.protocol === "https:" || new URLSearchParams(location.search).get("hls") === "1";
  const Cliente = USAR_HLS ? window.ClienteHls : ClienteWhep;
  const TEXTOS = { "conectando": "Conectando…", "en-vivo": "En vivo", "sin-senal": "Sin señal" };

  class Recuadro {
    /** @param {HTMLElement} elemento  <section class="camara" data-cam="..."> */
    constructor(elemento) {
      this.elemento = elemento;
      this.cam = elemento.dataset.cam;
      this.video = elemento.querySelector("video");
      this.etiqueta = elemento.querySelector(".camara__estado");
      this.cliente = null;
      this.temporizador = null;
      this.limite = null;
      this.espera = ESPERA_MINIMA_MS;
    }

    async conectar() {
      this.detener();
      this.#mostrar("conectando");
      const cliente = new Cliente(this.cam);
      this.cliente = cliente;

      this.limite = setTimeout(() => {
        if (this.cliente === cliente) this.#programarReintento();
      }, LIMITE_CONEXION_MS);

      cliente.addEventListener("conectado", () => {
        clearTimeout(this.limite);
        this.espera = ESPERA_MINIMA_MS; // conexión sana: se reinicia la espera
        this.#mostrar("en-vivo");
      });
      // Los eventos de un cliente ya reemplazado se ignoran: evita que una
      // sesión vieja dispare reintentos sobre la conexión nueva.
      cliente.addEventListener("desconectado", () => {
        if (this.cliente === cliente) this.#programarReintento();
      });

      try {
        await cliente.conectar(this.video);
      } catch (error) {
        console.warn(`[${this.cam}]`, error.message);
        if (this.cliente === cliente) this.#programarReintento();
      }
    }

    /** Cierra la sesión y cancela cualquier reintento pendiente. */
    detener() {
      clearTimeout(this.limite);
      clearTimeout(this.temporizador);
      this.temporizador = null;
      this.cliente?.cerrar();
      this.cliente = null;
    }

    #programarReintento() {
      clearTimeout(this.limite);
      if (this.temporizador) return; // ya hay uno en camino
      this.cliente?.cerrar();
      this.cliente = null;
      this.#mostrar("sin-senal");

      const margen = Math.random() * 0.3 * this.espera; // hasta +30 % de jitter
      this.temporizador = setTimeout(() => {
        this.temporizador = null;
        this.conectar();
      }, this.espera + margen);
      this.espera = Math.min(this.espera * 2, ESPERA_MAXIMA_MS);
    }

    #mostrar(estado) {
      this.etiqueta.dataset.estado = estado;
      this.etiqueta.textContent = TEXTOS[estado];
    }
  }

  // --- Reloj del encabezado (hora de Costa Rica, independiente del equipo) ----
  const reloj = document.getElementById("reloj");
  const formatoHora = new Intl.DateTimeFormat("es-CR", {
    timeZone: "America/Costa_Rica",
    hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false,
  });
  const actualizarReloj = () => { reloj.textContent = formatoHora.format(new Date()); };
  actualizarReloj();
  setInterval(actualizarReloj, 1000);

  // --- Arranque ---------------------------------------------------------------
  if (!USAR_HLS && !("RTCPeerConnection" in window)) {
    document.querySelectorAll(".camara__estado").forEach((e) => {
      e.dataset.estado = "sin-senal";
      e.textContent = "Navegador sin WebRTC";
    });
    return;
  }

  const recuadros = [...document.querySelectorAll(".camara")].map((e) => new Recuadro(e));
  recuadros.forEach((r) => r.conectar());

  // Pestaña oculta → cerrar sesiones; visible otra vez → reconectar.
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) recuadros.forEach((r) => r.detener());
    else recuadros.forEach((r) => { r.espera = ESPERA_MINIMA_MS; r.conectar(); });
  });

  // Al cerrar o recargar la página se liberan las sesiones en MediaMTX.
  window.addEventListener("pagehide", () => recuadros.forEach((r) => r.detener()));

  // --- Vista ampliada ---------------------------------------------------------
  // Es solo un cambio de clases CSS: no se cierra ni se abre ninguna conexión,
  // así que entrar y salir es instantáneo. Cada ampliación agrega una entrada al
  // historial: el botón "atrás" del celular (o del mouse) regresa al mosaico en
  // lugar de sacar al usuario de la página.
  const mosaico = document.querySelector(".mosaico");
  const botonVolver = document.getElementById("volver");

  /** Dibuja el estado: la cámara `cam` ampliada, o el mosaico si no existe. */
  const mostrar = (cam) => {
    const elegido = recuadros.find((r) => r.cam === cam);
    const anterior = recuadros.find((r) => r.elemento.classList.contains("camara--ampliada"));
    const tenianFoco = document.activeElement === botonVolver;

    mosaico.classList.toggle("mosaico--ampliado", Boolean(elegido));
    recuadros.forEach((r) => r.elemento.classList.toggle("camara--ampliada", r === elegido));
    botonVolver.hidden = !elegido;
    if (!elegido) window.zoomCamara?.reiniciar();

    // Quien usa teclado no pierde su lugar: al volver, el foco regresa a la
    // cámara que estaba ampliada (si no, saltaría al inicio de la página).
    if (!elegido && tenianFoco) anterior?.elemento.focus();
  };

  const ampliar = (cam) => {
    if (mosaico.classList.contains("mosaico--ampliado")) return; // ya hay una
    history.pushState({ cam }, "");
    mostrar(cam);
    botonVolver.focus(); // con teclado, Enter o Esc regresan de inmediato
    pantallaCompleta();
  };

  /**
   * En celular: pantalla completa y giro a horizontal, para ver la cámara lo
   * más grande posible. Se pone en pantalla completa el MOSAICO (no la cámara)
   * para que el botón "Ver las 4" siga visible encima del video.
   * Android (Chrome, Brave) lo permite tras un toque; iPhone no deja girar ni
   * poner una sección en pantalla completa: ahí se queda la vista ampliada.
   */
  const pantallaCompleta = async () => {
    if (!matchMedia("(pointer: coarse)").matches || !mosaico.requestFullscreen) return;
    try {
      await mosaico.requestFullscreen({ navigationUI: "hide" });
      await screen.orientation?.lock?.("landscape");
    } catch {
      /* sin permiso o no soportado: la vista ampliada normal ya basta */
    }
  };

  // Salir de la pantalla completa (botón atrás de Android, gesto del sistema)
  // equivale a "Ver las 4".
  document.addEventListener("fullscreenchange", () => {
    if (!document.fullscreenElement && !botonVolver.hidden) {
      screen.orientation?.unlock?.();
      volver();
    }
  });

  const volver = () => {
    // Primero se sale de la pantalla completa; "fullscreenchange" vuelve a llamar.
    if (document.fullscreenElement) {
      document.exitFullscreen();
      return;
    }
    // Si la entrada la creó ampliar(), retroceder la quita y "popstate" redibuja.
    if (history.state?.cam) history.back();
    else mostrar(null);
  };

  mosaico.addEventListener("click", (evento) => {
    const seccion = evento.target.closest(".camara");
    if (seccion) ampliar(seccion.dataset.cam);
  });
  mosaico.addEventListener("keydown", (evento) => {
    const seccion = evento.target.closest(".camara");
    if (seccion && (evento.key === "Enter" || evento.key === " ")) {
      evento.preventDefault(); // la barra espaciadora no debe desplazar la página
      ampliar(seccion.dataset.cam);
    }
  });
  botonVolver.addEventListener("click", volver);
  document.addEventListener("keydown", (evento) => {
    if (evento.key === "Escape" && !botonVolver.hidden) volver();
  });
  window.addEventListener("popstate", () => mostrar(history.state?.cam));
  mostrar(history.state?.cam); // al recargar, se conserva la cámara ampliada
})();
