/* Gráficos interactivos de backlab (Chart.js 4.4.7 vendoreado, sin CDN).
 * Soporta: lineas, barras (horizontales/verticales/apiladas/switch de métricas), dispersion y dona.
 * Incluye cross-filtering con tablas.js (al tocar una barra/punto/porción filtra la tabla asociada).
 */
(function () {
  "use strict";
  var pesos = new Intl.NumberFormat("es-AR", { style: "currency", currency: "ARS", minimumFractionDigits: 2 });
  var entero = new Intl.NumberFormat("es-AR", { maximumFractionDigits: 0 });
  var compacto = new Intl.NumberFormat("es-AR", { notation: "compact", maximumFractionDigits: 1 });
  var marcas = ["circle", "rectRot", "triangle"];
  var quieto = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var instancias = [];

  function token(nombre) {
    if (!nombre) { return ""; }
    if (nombre.charAt(0) === "#") { return nombre; }
    return getComputedStyle(document.documentElement).getPropertyValue("--" + nombre).trim() || nombre;
  }

  function formatear(v, tipo) {
    if (v === null || v === undefined || isNaN(v)) { return "—"; }
    if (tipo === "pct") { return Number(v).toFixed(1).replace(".", ",") + " %"; }
    if (tipo === "dias") { return Number(v).toFixed(1).replace(".", ",") + " días"; }
    if (tipo === "numero") { return entero.format(v); }
    return pesos.format(v);
  }

  function tickFmt(v, tipo) {
    if (tipo === "pct") { return v + " %"; }
    if (tipo === "dias") { return v + " d"; }
    if (tipo === "numero") { return compacto.format(v); }
    return "$ " + compacto.format(v);
  }

  function atenuar(hex) {
    return hex ? "color-mix(in srgb, " + hex + " 26%, #E8E6E1)" : "#DCD9D2";
  }

  function resolverColorCanvas(cssColor) {
    if (!cssColor || cssColor.indexOf("color-mix") === -1) { return cssColor; }
    return "#DCD9D2"; // Chart.js canvas necesita color sólido compatible con todos los navegadores
  }

  function baseOpciones() {
    return {
      responsive: true,
      maintainAspectRatio: false,
      font: { family: getComputedStyle(document.body).fontFamily, size: 12 },
      color: token("tinta")
    };
  }

  function lineas(canvas, d) {
    var tinta = token("tinta"), suave = token("tinta-suave"), papel = token("papel");
    var fmt = d.formato || "pesos";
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
    var paso = Math.min(70, 420 / Math.max(1, d.etiquetas.length));
    new Chart(canvas, {
      type: "line",
      data: { labels: d.etiquetas, datasets: series },
      options: Object.assign(baseOpciones(), {
        animation: quieto ? false : { duration: 620, easing: "easeOutQuart",
          delay: function (c) { return c.type === "data" && c.mode === "default" ? 100 + c.dataIndex * paso : 0; } },
        interaction: { mode: "index", intersect: false },
        scales: {
          x: { grid: { display: false }, ticks: { color: suave }, border: { color: token("regla") } },
          y: { grid: { color: token("linea") }, border: { display: false },
               ticks: { color: suave, callback: function (v) { return tickFmt(v, fmt); } } }
        },
        plugins: {
          legend: { position: "bottom", labels: { color: tinta, usePointStyle: true, boxWidth: 10, padding: 14 } },
          tooltip: {
            backgroundColor: tinta, titleColor: papel, bodyColor: papel, padding: 10, usePointStyle: true,
            callbacks: {
              label: function (c) {
                var ap = c.dataset.aprox && c.dataset.aprox[c.dataIndex] ? "≈ " : "";
                return " " + c.dataset.label + ": " + ap + formatear(c.parsed.y, fmt);
              }
            }
          }
        },
        onHover: function (e, act) { e.native.target.style.cursor = d.urls && act.length ? "pointer" : "default"; },
        onClick: function (e, act) { if (d.urls && act.length) { window.location.href = d.urls[act[0].index]; } }
      })
    });
  }

  function barras(canvas, d) {
    var tinta = token("tinta"), suave = token("tinta-suave"), papel = token("papel");
    var horiz = Boolean(d.horizontal);
    var apilado = Boolean(d.apilado);
    var tablaId = d.tabla || null;
    var seleccionado = null;
    var modoIdx = 0;

    function modoActual() {
      return d.modos ? d.modos[modoIdx] : d;
    }

    function coloresDataset(s, claves, fmt) {
      var base = token(s.color || "resalte");
      var neg = s.negativo ? token(s.negativo) : null;
      return s.valores.map(function (v, idx) {
        var clave = claves ? claves[idx] : (modoActual().etiquetas || d.etiquetas)[idx];
        var dim = seleccionado && clave !== seleccionado;
        if (dim) { return resolverColorCanvas(atenuar(base)); }
        if (s.colores && s.colores[idx]) { return token(s.colores[idx]); }
        if (neg && v !== null && v < 0) { return neg; }
        return base;
      });
    }

    function construirData() {
      var m = modoActual();
      var etiquetas = m.etiquetas || d.etiquetas || [];
      var claves = m.claves || d.claves || etiquetas;
      var fmt = m.formato || d.formato || "pesos";
      var srcSeries = m.series || [{
        nombre: m.etiqueta || m.nombre || "Valor",
        valores: m.valores || [],
        color: m.color || "resalte",
        negativo: m.negativo || null,
        colores: m.colores || null,
        aprox: m.aprox || null
      }];
      return {
        labels: etiquetas,
        datasets: srcSeries.map(function (s) {
          return {
            label: s.nombre,
            data: s.valores,
            aprox: s.aprox,
            backgroundColor: coloresDataset(s, claves, fmt),
            borderRadius: 6,
            borderSkipped: false,
            maxBarThickness: 28
          };
        })
      };
    }

    var ejeVal = horiz ? "x" : "y";
    var ejeCat = horiz ? "y" : "x";
    var scales = {};
    scales[ejeVal] = {
      stacked: apilado,
      grid: { color: token("linea") },
      border: { display: false },
      ticks: { color: suave, callback: function (v) { return tickFmt(v, modoActual().formato || d.formato || "pesos"); } }
    };
    scales[ejeCat] = {
      stacked: apilado,
      grid: { display: false },
      border: { color: token("regla") },
      ticks: { color: tinta, autoSkip: false }
    };

    var chart = new Chart(canvas, {
      type: "bar",
      data: construirData(),
      options: Object.assign(baseOpciones(), {
        indexAxis: horiz ? "y" : "x",
        animation: quieto ? false : { duration: 480, easing: "easeOutQuart" },
        scales: scales,
        plugins: {
          legend: {
            display: Boolean((modoActual().series && modoActual().series.length > 1) || d.leyenda),
            position: "bottom",
            labels: { color: tinta, boxWidth: 12, padding: 14 }
          },
          tooltip: {
            backgroundColor: tinta, titleColor: papel, bodyColor: papel, padding: 10,
            callbacks: {
              label: function (c) {
                var fmt = modoActual().formato || d.formato || "pesos";
                var ap = c.dataset.aprox && c.dataset.aprox[c.dataIndex] ? "≈ " : "";
                var val = horiz ? c.parsed.x : c.parsed.y;
                return " " + c.dataset.label + ": " + ap + formatear(val, fmt);
              }
            }
          }
        },
        onHover: function (e, act) {
          e.native.target.style.cursor = (tablaId || d.urls) && act.length ? "pointer" : "default";
        },
        onClick: function (e, act) {
          if (!act.length) { return; }
          var idx = act[0].index;
          if (d.urls && d.urls[idx]) { window.location.href = d.urls[idx]; return; }
          if (tablaId && window.BacklabTablas) {
            var m = modoActual();
            var claves = m.claves || d.claves || m.etiquetas || d.etiquetas;
            var etiquetas = m.etiquetas || d.etiquetas;
            var clave = claves[idx];
            var activo = window.BacklabTablas.filtrar(tablaId, clave, etiquetas[idx]);
            seleccionado = activo ? clave : null;
            chart.data = construirData();
            chart.update();
          }
        }
      })
    });

    // Switch de métricas si existen botones [data-switch-para="id-canvas"]
    if (d.modos && canvas.id) {
      var sw = document.querySelector('[data-switch-para="' + canvas.id + '"]');
      if (sw) {
        sw.querySelectorAll("button[data-modo]").forEach(function (btn, i) {
          btn.addEventListener("click", function () {
            sw.querySelectorAll("button").forEach(function (x) { x.classList.remove("activo"); });
            btn.classList.add("activo");
            modoIdx = i;
            chart.data = construirData();
            chart.update();
          });
        });
      }
    }

    if (tablaId) {
      instancias.push({
        tabla: tablaId,
        limpiar: function () {
          seleccionado = null;
          chart.data = construirData();
          chart.update();
        }
      });
    }
  }

  function dispersion(canvas, d) {
    var tinta = token("tinta"), suave = token("tinta-suave"), papel = token("papel");
    var tablaId = d.tabla || null;
    var seleccionado = null;

    function buildDatasets() {
      return d.series.map(function (s) {
        var c = token(s.color || "resalte");
        return {
          label: s.nombre,
          data: s.puntos,
          pointRadius: s.puntos.map(function (p) { return seleccionado && p.clave === seleccionado ? 10 : 7; }),
          pointHoverRadius: 9,
          pointBorderColor: papel,
          pointBorderWidth: 2,
          backgroundColor: s.puntos.map(function (p) {
            return seleccionado && p.clave !== seleccionado ? "#DCD9D2" : c;
          })
        };
      });
    }

    var chart = new Chart(canvas, {
      type: "scatter",
      data: { datasets: buildDatasets() },
      options: Object.assign(baseOpciones(), {
        animation: quieto ? false : { duration: 480, easing: "easeOutQuart" },
        scales: {
          x: {
            title: { display: Boolean(d.eje_x), text: d.eje_x || "", color: suave },
            grid: { color: token("linea") },
            ticks: { color: suave, callback: function (v) { return tickFmt(v, d.formato_x || "dias"); } }
          },
          y: {
            title: { display: Boolean(d.eje_y), text: d.eje_y || "", color: suave },
            min: d.y_min !== undefined ? d.y_min : 0,
            max: d.y_max !== undefined ? d.y_max : undefined,
            grid: { color: token("linea") },
            ticks: { color: suave, callback: function (v) { return tickFmt(v, d.formato_y || "pct"); } }
          }
        },
        plugins: {
          legend: { position: "bottom", labels: { color: tinta, usePointStyle: true, padding: 14 } },
          tooltip: {
            backgroundColor: tinta, titleColor: papel, bodyColor: papel, padding: 10,
            callbacks: {
              label: function (c) {
                var p = c.raw;
                return " " + p.etiqueta + ": " + formatear(p.x, d.formato_x || "dias") + " · " + formatear(p.y, d.formato_y || "pct");
              }
            }
          }
        },
        onHover: function (e, act) { e.native.target.style.cursor = tablaId && act.length ? "pointer" : "default"; },
        onClick: function (e, act) {
          if (!tablaId || !act.length || !window.BacklabTablas) { return; }
          var el = act[0];
          var p = chart.data.datasets[el.datasetIndex].data[el.index];
          var activo = window.BacklabTablas.filtrar(tablaId, p.clave || p.etiqueta, p.etiqueta);
          seleccionado = activo ? (p.clave || p.etiqueta) : null;
          chart.data.datasets = buildDatasets();
          chart.update();
        }
      })
    });

    if (tablaId) {
      instancias.push({
        tabla: tablaId,
        limpiar: function () {
          seleccionado = null;
          chart.data.datasets = buildDatasets();
          chart.update();
        }
      });
    }
  }

  function dona(canvas, d) {
    var tinta = token("tinta"), papel = token("papel");
    var tablaId = d.tabla || null;
    var seleccionado = null;
    var paletaDefecto = ["resalte", "acento", "tinta", "cobrado", "titulo", "tinta-suave", "gris"];
    var fmt = d.formato || "pesos";

    function colores() {
      var claves = d.claves || d.etiquetas;
      return d.etiquetas.map(function (_, i) {
        var c = token((d.colores && d.colores[i]) || paletaDefecto[i % paletaDefecto.length]);
        return seleccionado && claves[i] !== seleccionado ? "#DCD9D2" : c;
      });
    }

    var chart = new Chart(canvas, {
      type: "doughnut",
      data: {
        labels: d.etiquetas,
        datasets: [{ data: d.valores, backgroundColor: colores(), borderWidth: 2, borderColor: "#fff" }]
      },
      options: Object.assign(baseOpciones(), {
        cutout: "60%",
        animation: quieto ? false : { duration: 520, easing: "easeOutQuart" },
        plugins: {
          legend: { position: "right", labels: { color: tinta, boxWidth: 11, padding: 12 } },
          tooltip: {
            backgroundColor: tinta, titleColor: papel, bodyColor: papel, padding: 10,
            callbacks: {
              label: function (c) {
                var total = c.dataset.data.reduce(function (a, b) { return a + (b || 0); }, 0);
                var pct = total ? " (" + ((c.parsed / total) * 100).toFixed(1).replace(".", ",") + " %)" : "";
                return " " + c.label + ": " + formatear(c.parsed, fmt) + pct;
              }
            }
          }
        },
        onHover: function (e, act) { e.native.target.style.cursor = tablaId && act.length ? "pointer" : "default"; },
        onClick: function (e, act) {
          if (!tablaId || !act.length || !window.BacklabTablas) { return; }
          var idx = act[0].index;
          var claves = d.claves || d.etiquetas;
          var clave = claves[idx];
          if (!clave) { return; }
          var activo = window.BacklabTablas.filtrar(tablaId, clave, d.etiquetas[idx]);
          seleccionado = activo ? clave : null;
          chart.data.datasets[0].backgroundColor = colores();
          chart.update();
        }
      })
    });

    if (tablaId) {
      instancias.push({
        tabla: tablaId,
        limpiar: function () {
          seleccionado = null;
          chart.data.datasets[0].backgroundColor = colores();
          chart.update();
        }
      });
    }
  }

  document.addEventListener("backlab:filtro-limpio", function (e) {
    var id = e.detail && e.detail.tabla;
    instancias.forEach(function (inst) { if (!id || inst.tabla === id) { inst.limpiar(); } });
  });

  var tipos = { lineas: lineas, barras: barras, dispersion: dispersion, dona: dona };
  document.querySelectorAll("canvas[data-grafico]").forEach(function (cv) {
    var script = document.getElementById(cv.dataset.datos);
    if (!script || !tipos[cv.dataset.grafico]) { return; }
    var datos = JSON.parse(script.textContent);
    tipos[cv.dataset.grafico](cv, datos);
  });
})();
