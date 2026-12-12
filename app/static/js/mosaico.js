/**
 * Mosaico de cámaras: conecta cada recuadro, lo mantiene vivo y lo reconecta.
 *
 * Decisiones de diseño:
 * - Cada cámara es independiente: si una falla, las demás siguen en vivo.
 * - Reconexión con espera exponencial (1, 2, 4… hasta 30 s) + un margen
 *   aleatorio ("jitter"): tras un corte de luz, las 4 cámaras no golpean al
 *   servidor en el mismo instante.
 * - Solo se conectan las cámaras que se están viendo; vistas.js decide cuáles.
 * - Un vigilante reconecta si la imagen deja de avanzar: nunca se muestra una
 *   imagen vieja como si fuera en vivo.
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
  const CONGELADA_MS = 8000;
  const TEXTOS = {
    "conectando": "Conectando…", "en-vivo": "En vivo",
    "sin-senal": "Sin señal", "detenida": "Imagen detenida",
  };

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
      this.activa = false;
      this.marca = null; // última señal de avance de la imagen
      this.avance = 0;
    }

    activar(si) {
      if (si === this.activa) return; // no se corta lo que ya está bien
      this.activa = si;
      this.espera = ESPERA_MINIMA_MS;
      if (si) this.conectar();
      else this.detener();
    }

    /** Si "En vivo" pero sin cuadros nuevos durante 8 s, se reconecta. */
    vigilar(ahora) {
      // Un video oculto puede no contar cuadros: ahí no se juzga.
      if (this.etiqueta.dataset.estado !== "en-vivo" || !this.video.offsetParent) {
        this.avance = ahora;
        return;
      }
      const cuadros = this.video.getVideoPlaybackQuality?.().totalVideoFrames;
      const marca = cuadros || this.video.currentTime;
      if (marca !== this.marca) {
        this.marca = marca;
        this.avance = ahora;
      } else if (ahora - this.avance > CONGELADA_MS) {
        this.#programarReintento("detenida");
      }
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

    #programarReintento(motivo = "sin-senal") {
      clearTimeout(this.limite);
      if (this.temporizador) return; // ya hay uno en camino
      this.cliente?.cerrar();
      this.cliente = null;
      this.#mostrar(motivo);

      const margen = Math.random() * 0.3 * this.espera; // hasta +30 % de jitter
      this.temporizador = setTimeout(() => {
        this.temporizador = null;
        this.conectar();
      }, this.espera + margen);
      this.espera = Math.min(this.espera * 2, ESPERA_MAXIMA_MS);
    }

    #mostrar(estado) {
      this.etiqueta.dataset.estado = estado;
      this.elemento.dataset.estado = estado; // el CSS tapa el video si no es en vivo
      this.etiqueta.textContent = TEXTOS[estado];
    }
  }

  // --- Arranque ---------------------------------------------------------------
  const sinWebRtc = !USAR_HLS && !("RTCPeerConnection" in window);
  const recuadros = [...document.querySelectorAll(".camara")].map((e) => new Recuadro(e));
  if (sinWebRtc) {
    document.querySelectorAll(".camara__estado").forEach((e) => {
      e.dataset.estado = "sin-senal";
      e.textContent = "Navegador sin WebRTC";
    });
  }
  setInterval(() => recuadros.forEach((r) => r.vigilar(Date.now())), 2000);
  window.addEventListener("pagehide", () => recuadros.forEach((r) => r.activar(false)));

  /** vistas.js indica qué cámaras deben estar conectadas. */
  window.Mosaico = {
    activar(camaras) {
      if (!sinWebRtc) recuadros.forEach((r) => r.activar(camaras.includes(r.cam)));
    },
  };
})();
