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
 */
(() => {
  "use strict";

  const ESPERA_MINIMA_MS = 1000;
  const ESPERA_MAXIMA_MS = 30000;
  // Si una negociación no llega a "En vivo" en este lapso (ICE colgado, red
  // inestable), se da por fallida y entra al ciclo normal de reintentos.
  const LIMITE_CONEXION_MS = 15000;
  const TEXTOS = { "conectando": "Conectando…", "en-vivo": "En vivo", "sin-senal": "Sin señal" };

  class Recuadro {
    /** @param {HTMLElement} elemento  <section class="camara" data-cam="..."> */
    constructor(elemento) {
      this.cam = elemento.dataset.cam;
      this.video = elemento.querySelector("video");
      this.etiqueta = elemento.querySelector(".camara__estado");
      this.cliente = null;
      this.temporizador = null;
      this.limite = null;
      this.espera = ESPERA_MINIMA_MS;

      // Doble clic: pantalla completa del recuadro (y doble clic de nuevo para salir).
      elemento.addEventListener("dblclick", () => {
        if (document.fullscreenElement) document.exitFullscreen();
        else elemento.requestFullscreen?.();
      });
    }

    async conectar() {
      this.detener();
      this.#mostrar("conectando");
      const cliente = new ClienteWhep(this.cam);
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
  if (!("RTCPeerConnection" in window)) {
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
})();
