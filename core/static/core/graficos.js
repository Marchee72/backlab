/* Configuración compartida de gráficos de backlab.
 * Chart.js 4.4.7 (UMD), copiado a ./vendor/chart.umd.min.js desde
 * https://cdn.jsdelivr.net/npm/chart.js@4.4.7/dist/chart.umd.min.js (sin pedidos a terceros en ejecución).
 *
 * Uso: <canvas data-grafico="lineas" data-datos="id-del-json_script" aria-label="..."></canvas>
 * Datos: {etiquetas: [..], urls: [..] (opcional, clic en un punto navega), series: [{nombre, valores, color,
 *   negativo (color de los tramos bajo cero), punteado, aprox: [bool..] (marca "≈" en el tooltip)}]}
 * `color` es el nombre de un token de backlab.css (noche, cobrado, vencido, tinta-suave, accion...).
 */
(function () {
  "use strict";
  var pesos = new Intl.NumberFormat("es-AR", { style: "currency", currency: "ARS", minimumFractionDigits: 2 });
  var compacto = new Intl.NumberFormat("es-AR", { notation: "compact", maximumFractionDigits: 1 });
  var marcas = ["circle", "rectRot", "triangle"]; // la identidad no depende solo del color

  function token(nombre) {
    return getComputedStyle(document.documentElement).getPropertyValue("--" + nombre).trim();
  }

  function lineas(canvas, d) {
    var tinta = token("noche"), suave = token("tinta-suave"), papel = token("papel");
    var series = d.series.map(function (s, i) {
      var color = token(s.color), rojo = s.negativo ? token(s.negativo) : null;
      return {
        label: s.nombre, data: s.valores, aprox: s.aprox, borderColor: color, backgroundColor: color,
        borderWidth: 2, tension: 0, borderDash: s.punteado ? [6, 4] : [], pointStyle: marcas[i % marcas.length],
        pointRadius: 5, pointHoverRadius: 7, pointBorderColor: papel, pointBorderWidth: 2, pointHitRadius: 14,
        pointBackgroundColor: rojo ? function (c) { return c.parsed && c.parsed.y < 0 ? rojo : color; } : color,
        segment: rojo ? { borderColor: function (c) { return c.p0.parsed.y < 0 || c.p1.parsed.y < 0 ? rojo : color; } } : {}
      };
    });
    new Chart(canvas, {
      type: "line",
      data: { labels: d.etiquetas, datasets: series },
      options: {
        responsive: true, maintainAspectRatio: false, interaction: { mode: "index", intersect: false },
        font: { family: getComputedStyle(document.body).fontFamily, size: 12 },
        color: tinta,
        scales: {
          x: { grid: { display: false }, ticks: { color: suave }, border: { color: token("regla") } },
          y: { grid: { color: token("renglon") }, border: { display: false },
               ticks: { color: suave, callback: function (v) { return "$ " + compacto.format(v); } } }
        },
        plugins: {
          legend: { position: "bottom", labels: { color: tinta, usePointStyle: true, boxWidth: 10, padding: 16 } },
          tooltip: {
            backgroundColor: tinta, titleColor: "#fff", bodyColor: "#fff", padding: 10, usePointStyle: true,
            callbacks: {
              label: function (c) {
                var ap = c.dataset.aprox && c.dataset.aprox[c.dataIndex] ? "≈ " : "";
                return " " + c.dataset.label + ": " + ap + pesos.format(c.parsed.y);
              }
            }
          }
        },
        onHover: function (e, act) { e.native.target.style.cursor = d.urls && act.length ? "pointer" : "default"; },
        onClick: function (e, act) { if (d.urls && act.length) { window.location.href = d.urls[act[0].index]; } }
      }
    });
  }

  var tipos = { lineas: lineas };
  document.querySelectorAll("canvas[data-grafico]").forEach(function (cv) {
    var datos = JSON.parse(document.getElementById(cv.dataset.datos).textContent);
    tipos[cv.dataset.grafico](cv, datos);
  });
})();
