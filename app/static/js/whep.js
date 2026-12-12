/**
 * Cliente WHEP mínimo (RFC 9725) para ver una cámara en vivo.
 *
 * Flujo:
 *   1. Se crea un RTCPeerConnection que SOLO recibe (recvonly) video y audio.
 *   2. POST de la oferta SDP al proxy FastAPI → respuesta SDP + Location de la sesión.
 *   3. Los candidatos ICE que aparecen después se mandan con PATCH ("trickle ICE").
 *   4. cerrar() envía DELETE para liberar la sesión en MediaMTX.
 *
 * La clase no toca la página: avisa con eventos ("conectado", "desconectado",
 * "error") y quien la usa (mosaico.js) decide qué mostrar.
 */
class ClienteWhep extends EventTarget {
  /** @param {string} cam  Id de la cámara (cam1..cam4). */
  constructor(cam) {
    super();
    this.urlInicio = `/api/camaras/${encodeURIComponent(cam)}/whep`;
    this.pc = null;
    this.urlSesion = null;   // ruta de la sesión que devuelve el proxy en Location
    this.etag = null;
    this.oferta = null;      // datos de la oferta, necesarios para armar los PATCH
    this.pendientes = [];    // candidatos ICE descubiertos antes de tener la sesión
  }

  /** Inicia la negociación y entrega el MediaStream al <video>. */
  async conectar(video) {
    this.video = video;
    this.pc = new RTCPeerConnection();
    this.pc.addTransceiver("video", { direction: "recvonly" });
    this.pc.addTransceiver("audio", { direction: "recvonly" });

    this.pc.ontrack = (evento) => { video.srcObject = evento.streams[0]; };
    this.pc.onicecandidate = (evento) => {
      if (evento.candidate) this.#encolarCandidato(evento.candidate);
    };
    this.pc.onconnectionstatechange = () => {
      const estado = this.pc?.connectionState;
      if (estado === "connected") this.#avisar("conectado");
      if (estado === "failed" || estado === "disconnected") this.#avisar("desconectado");
    };

    const oferta = await this.pc.createOffer();
    if (this.cerrado) return; // cerraron mientras se preparaba la oferta
    await this.pc.setLocalDescription(oferta);
    if (this.cerrado) return;
    this.oferta = ClienteWhep.#leerOferta(oferta.sdp);

    const respuesta = await fetch(this.urlInicio, {
      method: "POST",
      headers: { "Content-Type": "application/sdp" },
      body: oferta.sdp,
    });
    if (this.cerrado) {
      // La sesión se creó cuando ya nadie la quería: se borra en el servidor.
      const url = respuesta.status === 201 && respuesta.headers.get("Location");
      if (url) fetch(url, { method: "DELETE", keepalive: true }).catch(() => {});
      return;
    }
    if (respuesta.status !== 201) {
      throw new Error(`La negociación falló (HTTP ${respuesta.status})`);
    }
    this.urlSesion = respuesta.headers.get("Location");
    this.etag = respuesta.headers.get("ETag");
    const sdp = await respuesta.text();
    if (this.cerrado) return; // cerrar() ya mandó el DELETE
    await this.pc.setRemoteDescription({ type: "answer", sdp });

    // Candidatos que llegaron mientras esperábamos la respuesta del POST.
    this.#enviarCandidatos();
  }

  /** Cierra la sesión. keepalive: el DELETE sale aunque la pestaña se esté cerrando. */
  cerrar() {
    this.cerrado = true;
    // Sin esto queda el último cuadro en pantalla y parece video en vivo.
    if (this.video) this.video.srcObject = null;
    if (this.urlSesion) {
      fetch(this.urlSesion, { method: "DELETE", keepalive: true }).catch(() => {});
    }
    this.pc?.close();
    this.pc = null;
    this.urlSesion = null;
  }

  #encolarCandidato(candidato) {
    this.pendientes.push(candidato);
    if (this.urlSesion) this.#enviarCandidatos();
  }

  /** Envía los candidatos pendientes en un fragmento SDP (formato trickle-ice-sdpfrag). */
  async #enviarCandidatos() {
    if (!this.pendientes.length || !this.oferta) return;
    const candidatos = this.pendientes.splice(0);
    const cabeceras = { "Content-Type": "application/trickle-ice-sdpfrag" };
    if (this.etag) cabeceras["If-Match"] = this.etag;
    try {
      const respuesta = await fetch(this.urlSesion, {
        method: "PATCH",
        headers: cabeceras,
        body: this.#fragmento(candidatos),
      });
      if (!respuesta.ok) throw new Error(`HTTP ${respuesta.status}`);
    } catch (error) {
      // No es fatal: MediaMTX suele conectar con los candidatos de la oferta.
      this.#avisar("error", error);
    }
  }

  /** Arma el fragmento: credenciales ICE + candidatos agrupados por m-line. */
  #fragmento(candidatos) {
    let texto = `a=ice-ufrag:${this.oferta.ufrag}\r\na=ice-pwd:${this.oferta.pwd}\r\n`;
    this.oferta.medias.forEach((media, indice) => {
      const propios = candidatos.filter((c) => c.sdpMLineIndex === indice);
      if (!propios.length) return;
      texto += `m=${media.linea}\r\na=mid:${media.mid}\r\n`;
      propios.forEach((c) => { texto += `a=${c.candidate}\r\n`; });
    });
    return texto;
  }

  /** Extrae de la oferta lo necesario para el trickle ICE. */
  static #leerOferta(sdp) {
    const datos = { ufrag: "", pwd: "", medias: [] };
    for (const linea of sdp.split("\r\n")) {
      if (linea.startsWith("m=")) datos.medias.push({ linea: linea.slice(2), mid: "" });
      else if (linea.startsWith("a=mid:")) datos.medias.at(-1).mid = linea.slice(6);
      else if (linea.startsWith("a=ice-ufrag:") && !datos.ufrag) datos.ufrag = linea.slice(12);
      else if (linea.startsWith("a=ice-pwd:") && !datos.pwd) datos.pwd = linea.slice(10);
    }
    return datos;
  }

  #avisar(tipo, detalle = null) {
    this.dispatchEvent(new CustomEvent(tipo, { detail: detalle }));
  }
}
