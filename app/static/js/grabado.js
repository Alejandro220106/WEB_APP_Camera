/**
 * Ver lo grabado: el servidor dice dónde hay video y se reproduce trozo a
 * trozo, hasta la hora en que se tocó el botón (si siguiera, iría siempre atrás).
 */
(() => {
  "use strict";

  const video = document.getElementById("grabado-video");
  const mensaje = document.getElementById("grabado-mensaje");
  const rotulo = document.getElementById("grabado-rotulo");
  const tocar = document.getElementById("grabado-tocar");
  const camaras = [...document.querySelectorAll("#grabado-camaras button")];
  const tiempos = [...document.querySelectorAll("#grabado-tiempos button")];
  let cam = camaras[0].dataset.cam;
  let turno = 0; // cambia al detener o elegir otra cosa: descarta respuestas viejas
  let trozo = null; // {inicio, duracion} que se está viendo
  let limite = 0; // hora (de la Raspberry) en que se tocó el botón

  const marcar = (botones, elegido) => {
    botones.forEach((b) => b.setAttribute("aria-pressed", String(b === elegido)));
  };

  function decir(texto) {
    mensaje.textContent = texto;
    mensaje.hidden = !texto;
  }

  function detener() {
    turno += 1;
    trozo = null;
    tocar.hidden = true;
    rotulo.textContent = "GRABADO";
    video.pause();
    video.removeAttribute("src");
    video.load();
  }

  async function pedir(consulta) {
    const mio = ++turno;
    try {
      const respuesta = await fetch(`/api/camaras/${cam}/grabado?${consulta}`, { cache: "no-store" });
      if (respuesta.status === 401) return location.replace("/login");
      if (!respuesta.ok) throw new Error(`HTTP ${respuesta.status}`);
      const datos = await respuesta.json();
      return mio === turno ? datos : null;
    } catch {
      if (mio === turno) decir("No se puede ver. Revise la conexión.");
      return null;
    }
  }

  function reproducir(datos) {
    trozo = datos;
    decir("");
    rotulo.textContent = `GRABADO de las ${window.horaCR(datos.inicio)}`;
    video.src = `/api/camaras/${cam}/grabado/${datos.inicio}.mp4?duracion=${datos.duracion}`;
    // Algunos iPhone (ahorro de batería) no dejan arrancar solos los videos.
    video.play().catch((error) => { if (error.name === "NotAllowedError") tocar.hidden = false; });
  }

  async function elegir(minutos) {
    detener();
    decir("Buscando…");
    const datos = await pedir(`hace=${minutos * 60}`);
    if (!datos) return;
    if (!datos.disponible) return decir("No hay video de esa hora");
    limite = datos.ahora;
    reproducir(datos);
  }

  video.addEventListener("ended", async () => {
    if (!trozo) return;
    const fin = trozo.inicio + trozo.duracion;
    const datos = fin < limite ? await pedir(`desde=${fin}`) : { disponible: false };
    if (!datos) return;
    if (!datos.disponible || datos.inicio >= limite) return decir(`Ya vio hasta las ${window.horaCR(fin)}`);
    reproducir(datos);
  });
  video.addEventListener("error", () => {
    if (trozo) decir("No se puede ver. Toque el tiempo otra vez.");
  });
  tocar.addEventListener("click", () => { tocar.hidden = true; video.play(); });

  const elegido = () => tiempos.find((b) => b.getAttribute("aria-pressed") === "true");
  camaras.forEach((b) => b.addEventListener("click", () => {
    cam = b.dataset.cam;
    marcar(camaras, b);
    if (elegido()) elegir(Number(elegido().dataset.minutos));
  }));
  tiempos.forEach((b) => b.addEventListener("click", () => {
    marcar(tiempos, b);
    elegir(Number(b.dataset.minutos));
  }));

  /** vistas.js avisa al entrar o salir de la pestaña (o al ocultar la página). */
  window.Grabado = {
    visible(si) {
      if (si || (!trozo && !elegido())) return;
      detener();
      marcar(tiempos, null);
      decir("Escoja hace cuánto");
    },
  };
})();
