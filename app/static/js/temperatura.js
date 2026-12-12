/**
 * Temperatura y aviso principal. Regla de oro: verde "Todo bien" solo con un
 * dato reciente de las 4 zonas; ante cualquier duda, gris "Sin datos".
 */
(() => {
  "use strict";

  const CADA_MS = 5000;
  const VENCE_MS = 12000; // sin una respuesta buena en este lapso: sin datos
  const hora = new Intl.DateTimeFormat("es-CR", {
    timeZone: "America/Costa_Rica", hour: "numeric", minute: "2-digit", hour12: true,
  });
  window.horaCR = (segundos) => hora.format(new Date(segundos * 1000));

  const aviso = document.getElementById("aviso");
  let recibido = 0; // reloj del celular al recibir el último dato bueno
  let ultimaHora = null; // hora del dato según la Raspberry

  function pintar(datos) {
    const zonas = datos?.zonas ?? [];
    const fallas = zonas.filter((z) => z.temp === null);
    const calor = zonas.filter((z) => z.temp !== null && z.temp > 28);
    const nombres = (lista) => (lista.length > 1 ? "Zonas " : "Zona ") + lista.map((z) => z.zona).join(", ");

    let clase = "bien", texto = "Todo bien";
    if (!datos) {
      clase = "sin-datos";
      texto = ultimaHora ? `Sin datos. Último: ${window.horaCR(ultimaHora)}` : "Sin datos de temperatura";
    } else if (fallas.length || calor.length) {
      clase = fallas.length ? "falla" : "calor";
      texto = [
        calor.length && `${nombres(calor)}: hace calor`,
        fallas.length && `${nombres(fallas)}: falla el sensor`,
      ].filter(Boolean).join("\n");
    }
    if (datos?.simulado) texto += "\n(Datos de prueba)";
    aviso.className = `aviso ${clase}`;
    document.getElementById("aviso-texto").textContent = texto;
    document.getElementById("marca").hidden = clase === "bien";
    document.getElementById("nota-prueba").hidden = !datos?.simulado;
    document.getElementById("hora-dato").textContent = datos ? window.horaCR(datos.hora) : "Sin datos";

    document.querySelectorAll(".zona").forEach((tarjeta, i) => {
      const z = zonas[i];
      const tipo = !z ? "sin-datos" : z.temp === null ? "falla" : z.temp > 28 ? "calor" : "normal";
      tarjeta.className = `zona ${tipo}`;
      tarjeta.querySelector(".zona__estado").textContent = {
        "sin-datos": "Sin datos", falla: "Falla el sensor", calor: "Hace calor", normal: "Normal",
      }[tipo];
      tarjeta.querySelector(".zona__ventilador").textContent =
        z ? `Ventilador ${z.ventilador ? "encendido" : "apagado"}` : "";
      tarjeta.querySelector(".zona__temp").textContent =
        !z || z.temp === null ? "--" : `${Math.round(z.temp)}°`;
    });
  }

  const vigente = () => Date.now() - recibido < VENCE_MS;

  async function consultar() {
    if (document.hidden) return;
    const corte = new AbortController();
    const limite = setTimeout(() => corte.abort(), 4000);
    try {
      const respuesta = await fetch("/api/temperatura", { signal: corte.signal, cache: "no-store" });
      // La sesión dejó de valer: sin esto la página quedaría muda para siempre.
      if (respuesta.status === 401) return location.replace("/login");
      const datos = await respuesta.json();
      if (!respuesta.ok || !datos.disponible) return pintar(null);
      recibido = Date.now();
      ultimaHora = datos.hora;
      pintar(datos);
    } catch {
      if (!vigente()) pintar(null);
    } finally {
      clearTimeout(limite);
    }
  }

  // Al volver a la página no se muestra lo anterior como si fuera actual.
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) return;
    if (!vigente()) pintar(null);
    consultar();
  });
  setInterval(() => { if (recibido && !vigente()) pintar(null); }, 1000);
  setInterval(consultar, CADA_MS);
  consultar();
})();
