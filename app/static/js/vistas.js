/**
 * Navegación: pestañas, cámara ampliada y qué cámaras van conectadas.
 *
 * Es el ÚNICO que toca el historial. Sobre "Cámaras" hay como máximo una
 * entrada, así el botón atrás del celular siempre regresa a las cámaras.
 */
(() => {
  "use strict";

  const INICIO = { vista: "camaras", cam: null };
  // Celular: se muestran 2 cámaras. PC y .exe (ratón, ventana ancha): las 4.
  const esCelular = matchMedia(
    "(pointer: coarse) and (max-width: 900px), (pointer: coarse) and (max-height: 500px), (max-width: 600px)",
  );
  const mosaico = document.querySelector(".mosaico");
  const secciones = [...document.querySelectorAll(".camara")];
  const botonVolver = document.getElementById("volver");
  const botonPar = document.getElementById("par");
  let par = 0; // 0 → cámaras 1 y 2; 1 → cámaras 3 y 4

  const estado = () => (history.state?.vista ? history.state : INICIO);

  /** Dibuja la pantalla según el historial y conecta solo lo visible. */
  function sincronizar() {
    const { vista, cam } = estado();
    const celular = esCelular.matches;
    document.body.dataset.vista = vista;
    document.body.classList.toggle("celular", celular);
    document.body.classList.toggle("ampliada", Boolean(cam));
    document.querySelectorAll(".vista").forEach((v) => { v.hidden = v.id !== `vista-${vista}`; });
    document.querySelectorAll("[data-ir]").forEach((b) => {
      if (b.dataset.ir === vista) b.setAttribute("aria-current", "page");
      else b.removeAttribute("aria-current");
    });

    mosaico.classList.toggle("mosaico--ampliado", Boolean(cam));
    botonVolver.hidden = !cam;
    botonPar.hidden = !celular;
    botonPar.textContent = par ? "Ver cámaras 1 y 2" : "Ver cámaras 3 y 4";
    const visibles = [];
    secciones.forEach((s, i) => {
      const enPar = !celular || Math.floor(i / 2) === par;
      s.classList.toggle("camara--oculta", !enPar);
      s.classList.toggle("camara--ampliada", s.dataset.cam === cam);
      if (enPar || s.dataset.cam === cam) visibles.push(s.dataset.cam);
    });
    if (!cam) window.zoomCamara?.reiniciar();

    const activas = vista === "camaras" && !document.hidden;
    window.Mosaico.activar(activas ? visibles : []);
    window.Grabado.visible(vista === "grabado" && !document.hidden);
  }

  function irA(vista) {
    const actual = estado().vista;
    if (vista === actual) return;
    if (vista === "camaras") return history.back(); // popstate redibuja
    const nuevo = { vista, cam: null };
    if (actual === "camaras") history.pushState(nuevo, "");
    else history.replaceState(nuevo, "");
    sincronizar();
  }

  /** En Android, además: pantalla completa y giro. iPhone no lo permite. */
  async function pantallaCompleta() {
    if (!matchMedia("(pointer: coarse)").matches || !mosaico.requestFullscreen) return;
    try {
      await mosaico.requestFullscreen({ navigationUI: "hide" });
      await screen.orientation?.lock?.("landscape");
    } catch {
      /* sin soporte: la vista ampliada normal ya basta */
    }
  }

  function ampliar(cam) {
    if (estado().cam) return;
    history.pushState({ vista: "camaras", cam }, "");
    sincronizar();
    pantallaCompleta();
  }

  function volver() {
    if (document.fullscreenElement) return document.exitFullscreen(); // sigue abajo
    if (estado().cam) history.back();
  }

  document.addEventListener("fullscreenchange", () => {
    if (!document.fullscreenElement && estado().cam) {
      screen.orientation?.unlock?.();
      history.back();
    }
  });
  const abrir = (evento) => {
    const seccion = evento.target.closest(".camara");
    if (seccion) ampliar(seccion.dataset.cam);
  };
  mosaico.addEventListener("click", abrir);
  mosaico.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " ") { e.preventDefault(); abrir(e); }
  });
  botonVolver.addEventListener("click", (e) => { e.stopPropagation(); volver(); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") volver(); });
  botonPar.addEventListener("click", () => { par = 1 - par; sincronizar(); });
  document.querySelectorAll("[data-ir]").forEach((b) => {
    b.addEventListener("click", () => irA(b.dataset.ir));
  });
  document.getElementById("ver-vivo").addEventListener("click", () => irA("camaras"));
  window.addEventListener("popstate", sincronizar);
  document.addEventListener("visibilitychange", sincronizar);
  esCelular.addEventListener("change", sincronizar);
  window.addEventListener("pageshow", sincronizar);
  sincronizar();
})();
