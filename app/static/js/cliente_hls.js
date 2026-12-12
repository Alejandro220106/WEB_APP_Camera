/**
 * Cliente HLS: alternativa a ClienteWhep para el acceso desde internet.
 *
 * Por Tailscale Funnel solo pasa HTTPS, así que fuera de la LAN el video llega
 * como LL-HLS a través del proxy de la app (/api/camaras/{cam}/hls/...).
 * Expone la MISMA interfaz que ClienteWhep (conectar, cerrar y los eventos
 * "conectado"/"desconectado"), así el mosaico no necesita saber cuál usa.
 *
 * - iPhone/Safari reproducen HLS de forma nativa.
 * - El resto (Chrome en Android, Firefox, PC) usa hls.js, que se descarga una
 *   sola vez y solo si hace falta. La integridad (SRI) garantiza que el archivo
 *   del CDN es exactamente el revisado: si alguien lo altera, el navegador
 *   se niega a ejecutarlo.
 */
(() => {
  "use strict";

  const HLSJS_URL = "https://cdn.jsdelivr.net/npm/hls.js@1.7.4/dist/hls.min.js";
  const HLSJS_SRI = "sha384-p9vgU/7IYJWd3I4STrtqxqR/2cAQlhIX7D/HrTnIMEjjcUox165b7se7sxmm3zDg";
  let cargaHlsJs = null; // promesa compartida: las 4 cámaras esperan la misma descarga

  function cargarHlsJs() {
    cargaHlsJs ??= new Promise((resolver, rechazar) => {
      const script = document.createElement("script");
      script.src = HLSJS_URL;
      script.integrity = HLSJS_SRI;
      script.crossOrigin = "anonymous";
      script.onload = () => resolver(window.Hls);
      script.onerror = () => { cargaHlsJs = null; rechazar(new Error("No se pudo cargar hls.js")); };
      document.head.append(script);
    });
    return cargaHlsJs;
  }

  class ClienteHls extends EventTarget {
    constructor(cam) {
      super();
      this.url = `/api/camaras/${encodeURIComponent(cam)}/hls/index.m3u8`;
      this.hls = null;
      this.video = null;
      this.cerrado = false; // cerrar() puede llegar mientras conectar() espera
      this.alReproducir = () => this.dispatchEvent(new Event("conectado"));
      this.alFallar = () => this.dispatchEvent(new Event("desconectado"));
    }

    async conectar(video) {
      this.video = video;
      video.addEventListener("playing", this.alReproducir);
      video.addEventListener("error", this.alFallar);

      if (video.canPlayType("application/vnd.apple.mpegurl")) {
        video.src = this.url; // Safari: HLS nativo, sin librerías
      } else {
        const Hls = await cargarHlsJs();
        // Si cerraron mientras se descargaba la librería, no se crea el reproductor:
        // nadie tendría ya una referencia para detenerlo y seguiría bajando video.
        if (this.cerrado) return;
        if (!Hls.isSupported()) throw new Error("Navegador sin soporte de video HLS");
        this.hls = new Hls({
          lowLatencyMode: true,      // usa los trozos de 200 ms de LL-HLS
          liveSyncDurationCount: 1,  // quedarse a 1 segmento del borde en vivo
          liveMaxLatencyDurationCount: 3, // más atrás que eso: salta al vivo
          maxLiveSyncPlaybackRate: 1.2, // si se atrasa poco, acelera para alcanzarlo
          backBufferLength: 10,      // no acumular video viejo en la memoria del celular
        });
        // Solo los errores "fatales" cortan la sesión; los demás hls.js los
        // resuelve solo (reintenta el trozo). El mosaico se encarga de reconectar.
        this.hls.on(Hls.Events.ERROR, (_, datos) => { if (datos.fatal) this.alFallar(); });
        this.hls.loadSource(this.url);
        this.hls.attachMedia(video);
      }
      // Sin await: con hls.js la promesa de play() puede quedar pendiente un buen rato.
      video.play().catch(() => {}); // autoplay silenciado: permitido en móviles
    }

    cerrar() {
      this.cerrado = true;
      this.hls?.destroy();
      this.hls = null;
      if (this.video) {
        this.video.removeEventListener("playing", this.alReproducir);
        this.video.removeEventListener("error", this.alFallar);
        this.video.removeAttribute("src");
        this.video.load(); // suelta la conexión y la memoria del reproductor
      }
    }
  }

  window.ClienteHls = ClienteHls;
})();
