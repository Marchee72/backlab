/* Configuración compartida de gráficos de backlab.
 * Chart.js 4.4.7 (UMD), copiado a ./vendor/chart.umd.min.js desde
 * https://cdn.jsdelivr.net/npm/chart.js@4.4.7/dist/chart.umd.min.js (sin pedidos a terceros en ejecución).
 *
 * Uso: <canvas data-grafico="lineas" data-datos="id-del-json_script" aria-label="..."></canvas>
 * Datos: {etiquetas: [..], urls: [..] (opcional, clic en un punto navega), series: [{nombre, valores, color,
 *   negativo (color de los tramos bajo cero), punteado, aprox: [bool..] (marca "≈" en el tooltip)}]}
 * `color` es el nombre de un token de backlab.css (noche, cobrado, vencido, tinta-suave, accion...).
 *
 * Otros tipos (todos con tooltip en pesos y clic -> tabla filtrada):
 *   columnas:  {etiquetas, urls, marcar (índice del mes actual), series: [{nombre, valores, color}]}
 *   barras:    horizontales, una serie en escala común: {etiquetas, urls, valores, color, rotulos: [texto al final]}
 *   segmentos: un total partido en bloques: {total, partes: [{nombre, valor, color, mezcla (0..1 sobre papel), url}]}
 */
(function () {
  "use strict";
  var moneda = new Intl.NumberFormat("es-AR", { style: "currency", currency: "ARS", minimumFractionDigits: 2 });
  // como el filtro `pesos` de las plantillas: negativos con el signo menos U+2212
  var pesos = { format: function (v) { var t = moneda.format(v); return t.charAt(0) === "-" ? "− " + t.slice(1) : t; } };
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
            backgroundColor: tinta, titleColor: papel, bodyColor: papel, padding: 10, usePointStyle: true,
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

  function fuente(peso) {
    return { family: getComputedStyle(document.body).fontFamily, size: 12, weight: peso || "normal" };
  }

  // color de un token mezclado con el papel: w = 1 es el token puro
  function mezclar(nombre, w) {
    var a = token(nombre), b = token("papel");
    if (w === undefined || w === 1) { return a; }
    var c = [1, 3, 5].map(function (i) {
      return Math.round(parseInt(a.substr(i, 2), 16) * w + parseInt(b.substr(i, 2), 16) * (1 - w));
    });
    return "rgb(" + c.join(",") + ")";
  }

  // tooltip, cursor y clic comunes a las barras
  function comun(d, etiqueta, urlDe) {
    var tinta = token("noche"), papel = token("papel");
    return {
      responsive: true, maintainAspectRatio: false, font: fuente(), color: tinta,
      plugins: {
        legend: { display: false },
        tooltip: {
          backgroundColor: tinta, titleColor: papel, bodyColor: papel, padding: 10, displayColors: true,
          boxPadding: 4, callbacks: { label: etiqueta }
        }
      },
      onHover: function (e, act) { e.native.target.style.cursor = act.length ? "pointer" : "default"; },
      onClick: function (e, act) { if (act.length) { window.location.href = urlDe(act[0]); } }
    };
  }

  function eje(suave, renglon) {
    return { grid: { color: renglon }, border: { display: false },
             ticks: { color: suave, font: fuente(), callback: function (v) { return "$ " + compacto.format(v); } } };
  }

  function columnas(canvas, d) {
    var tinta = token("noche"), suave = token("tinta-suave"), renglon = token("renglon");
    var o = comun(d, function (c) { return " " + c.dataset.label + ": " + pesos.format(c.parsed.y); },
                  function (a) { return d.urls[a.index]; });
    o.interaction = { mode: "index", intersect: false };
    o.plugins.legend = { display: true, position: "bottom",
                         labels: { color: tinta, font: fuente(), boxWidth: 12, boxHeight: 12, padding: 16 } };
    o.scales = {
      x: { grid: { display: false }, border: { color: token("regla") },
           ticks: { maxRotation: 0, autoSkipPadding: 8,
                    font: function (c) { return fuente(c.index === d.marcar ? "bold" : "normal"); },
                    color: function (c) { return c.index === d.marcar ? tinta : suave; } } },
      y: eje(suave, renglon)
    };
    new Chart(canvas, {
      type: "bar",
      data: { labels: d.etiquetas, datasets: d.series.map(function (s) {
        return { label: s.nombre, data: s.valores, backgroundColor: token(s.color), maxBarThickness: 24,
                 borderRadius: 0, categoryPercentage: 0.72, barPercentage: 0.88 };
      }) },
      options: o,
      plugins: [{ // banda de renglón detrás del mes marcado
        id: "marcaMes",
        beforeDatasetsDraw: function (ch) {
          if (d.marcar === undefined || d.marcar === null || d.etiquetas.length < 2) { return; } // un solo mes: nada que distinguir
          var x = ch.scales.x, a = ch.chartArea, paso = x.width / d.etiquetas.length, cx = x.getPixelForValue(d.marcar);
          ch.ctx.save(); ch.ctx.fillStyle = renglon;
          ch.ctx.fillRect(cx - paso / 2, a.top, paso, a.bottom - a.top); ch.ctx.restore();
        }
      }]
    });
  }

  function barras(canvas, d) {
    var tinta = token("noche"), suave = token("tinta-suave");
    var o = comun(d, function (c) { return " " + pesos.format(c.parsed.x) + " · " + d.rotulos[c.dataIndex]; },
                  function (a) { return d.urls[a.index]; });
    o.indexAxis = "y";
    var angosto = canvas.parentNode.clientWidth < 500; // celular: nombres largos recortados (el tooltip y la tabla los traen enteros)
    o.layout = { padding: { right: angosto ? 96 : 112 } };
    o.scales = {
      x: eje(suave, token("renglon")),
      y: { grid: { display: false }, border: { color: token("regla") },
           ticks: { color: tinta, font: fuente("600"), callback: function (v, i) {
             var t = d.etiquetas[i];
             return angosto && t.length > 11 ? t.slice(0, 10) + "…" : t;
           } } }
    };
    new Chart(canvas, {
      type: "bar",
      data: { labels: d.etiquetas, datasets: [{ label: "Facturado", data: d.valores, backgroundColor: token(d.color),
        maxBarThickness: 18, borderRadius: 0 }] },
      options: o,
      plugins: [{ // margen al final de cada barra, en tinta (nunca del color de la serie)
        id: "rotulos",
        afterDatasetsDraw: function (ch) {
          var ctx = ch.ctx;
          ctx.save(); ctx.fillStyle = suave; ctx.textBaseline = "middle";
          ctx.font = "12px " + getComputedStyle(document.body).fontFamily;
          ch.getDatasetMeta(0).data.forEach(function (b, i) { ctx.fillText(d.rotulos[i], b.x + 8, b.y); });
          ctx.restore();
        }
      }]
    });
  }

  function segmentos(canvas, d) {
    var tinta = token("noche"), papel = token("papel");
    var colores = d.partes.map(function (p) { return mezclar(p.color, p.mezcla); });
    var o = comun(d, function (c) {
      var p = d.partes[c.datasetIndex];
      return " " + p.nombre + ": " + pesos.format(p.valor) + " (" + parte(p.valor) + ")";
    }, function (a) { return d.partes[a.datasetIndex].url; });
    function parte(v) { return d.total ? Math.round(v / d.total * 100) + " %" : ""; }
    o.indexAxis = "y";
    o.interaction = { mode: "nearest", intersect: true };
    o.plugins.tooltip.callbacks.title = function () { return ""; };
    o.plugins.legend = { display: true, position: "bottom", align: "start",
                         labels: { color: tinta, font: fuente(), boxWidth: 12, boxHeight: 12, padding: 14 } };
    o.scales = { x: { stacked: true, display: false, max: d.total }, y: { stacked: true, display: false } };
    new Chart(canvas, {
      type: "bar",
      data: { labels: [""], datasets: d.partes.map(function (p, i) {
        return { label: p.nombre, data: [p.valor], backgroundColor: colores[i], barThickness: 28, borderRadius: 0,
                 borderSkipped: false, borderColor: papel, borderWidth: { right: 2 } };
      }) },
      options: o,
      plugins: [{ // la parte de cada bloque adentro, solo si entra con aire
        id: "partes",
        afterDatasetsDraw: function (ch) {
          var ctx = ch.ctx;
          ctx.save(); ctx.textBaseline = "middle"; ctx.font = "600 12px " + getComputedStyle(document.body).fontFamily;
          d.partes.forEach(function (p, i) {
            var b = ch.getDatasetMeta(i).data[0], txt = parte(p.valor);
            if (!b || !txt || ctx.measureText(txt).width + 16 > b.x - b.base) { return; }
            ctx.fillStyle = (p.mezcla || 1) < 0.5 ? tinta : papel;
            ctx.fillText(txt, b.base + 8, b.y);
          });
          ctx.restore();
        }
      }]
    });
  }

  var tipos = { lineas: lineas, columnas: columnas, barras: barras, segmentos: segmentos };
  document.querySelectorAll("canvas[data-grafico]").forEach(function (cv) {
    var datos = JSON.parse(document.getElementById(cv.dataset.datos).textContent);
    tipos[cv.dataset.grafico](cv, datos);
  });
})();
