/**
 * Zoom de detalle sobre la cámara ampliada (pellizco, arrastre y doble toque).
 *
 * El zoom es digital: escala el <video> con CSS (transform) sobre la imagen que
 * ya llega, así que no pide más video a la Raspberry Pi ni gasta más datos.
 * Solo actúa sobre la cámara ampliada; en el mosaico el dedo desliza la página.
 *
 * - Dos dedos: acercar o alejar (de 1× a 4×), centrado entre los dedos.
 * - Un dedo con zoom: mover la imagen sin salirse de sus bordes.
 * - Doble toque: 2× en ese punto; otro doble toque vuelve a 1×.
 */
(() => {
  "use strict";

  const ESCALA_MAXIMA = 4;
  const DOBLE_TOQUE_MS = 300;
  const punteros = new Map(); // id → {x, y}: dedos apoyados ahora mismo
  let video = null;
  let escala = 1, x = 0, y = 0; // transformación actual (origen arriba a la izquierda)
  let pellizco = null; // {distancia, escala, cx, cy} al empezar a pellizcar
  let ultimoToque = 0;

  /** Mantiene la imagen dentro del recuadro: nunca se ve "fondo" al arrastrar. */
  function aplicar() {
    escala = Math.min(Math.max(escala, 1), ESCALA_MAXIMA);
    // El video mide lo mismo que su recuadro (100 % × 100 %) antes de escalar.
    const { width: ancho, height: alto } = video.parentElement.getBoundingClientRect();
    x = Math.min(0, Math.max(x, ancho - ancho * escala));
    y = Math.min(0, Math.max(y, alto - alto * escala));
    video.style.transform = escala === 1 ? "" : `translate(${x}px, ${y}px) scale(${escala})`;
  }

  /** Acerca o aleja manteniendo fijo el punto (px, py) de la pantalla. */
  function escalarEn(nueva, px, py) {
    const caja = video.parentElement.getBoundingClientRect();
    const lx = px - caja.left, ly = py - caja.top;
    const factor = Math.min(Math.max(nueva, 1), ESCALA_MAXIMA) / escala;
    x = lx - (lx - x) * factor;
    y = ly - (ly - y) * factor;
    escala *= factor;
    aplicar();
  }

  function reiniciar() {
    punteros.clear();
    pellizco = null;
    escala = 1; x = 0; y = 0;
    if (video) video.style.transform = "";
  }

  const mosaico = document.querySelector(".mosaico");

  mosaico.addEventListener("pointerdown", (e) => {
    const nuevo = e.target.closest(".camara--ampliada")?.querySelector("video");
    if (!nuevo) return;
    if (nuevo !== video) { reiniciar(); video = nuevo; }
    punteros.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (punteros.size === 2) {
      const [a, b] = [...punteros.values()];
      pellizco = { distancia: Math.hypot(a.x - b.x, a.y - b.y), escala };
    }
  });

  mosaico.addEventListener("pointermove", (e) => {
    const previo = punteros.get(e.pointerId);
    if (!previo || !video) return;
    const actual = { x: e.clientX, y: e.clientY };
    punteros.set(e.pointerId, actual);
    if (pellizco && punteros.size === 2) {
      const [a, b] = [...punteros.values()];
      const objetivo = pellizco.escala * (Math.hypot(a.x - b.x, a.y - b.y) / pellizco.distancia);
      escalarEn(objetivo, (a.x + b.x) / 2, (a.y + b.y) / 2);
    } else if (punteros.size === 1 && escala > 1) {
      x += actual.x - previo.x;
      y += actual.y - previo.y;
      aplicar();
    }
  });

  const soltar = (e) => {
    if (!punteros.delete(e.pointerId)) return;
    if (punteros.size < 2) pellizco = null;
    if (e.type !== "pointerup" || punteros.size) return;
    const ahora = performance.now();
    if (ahora - ultimoToque < DOBLE_TOQUE_MS) {
      escala > 1 ? reiniciar() : escalarEn(2, e.clientX, e.clientY);
      ultimoToque = 0;
    } else {
      ultimoToque = ahora;
    }
  };
  mosaico.addEventListener("pointerup", soltar);
  mosaico.addEventListener("pointercancel", soltar);

  // mosaico.js lo llama al volver a las 4: la próxima cámara abre sin zoom.
  window.zoomCamara = { reiniciar };
})();
