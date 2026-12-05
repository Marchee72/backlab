/* Tablas largas: virtual scroll a 60fps, thead/tfoot fijos, ordenamiento, búsqueda con «/» y cross-filtering. Sin dependencias. */
(function () {
  "use strict";
  var MINIMO = 6;          // con menos filas se ve todo de un vistazo
  var UMBRAL_ALTO = 12;    // desde acá se fija alto máximo + thead/tfoot sticky
  var UMBRAL_VIRTUAL = 25; // desde acá se virtualiza el DOM (solo filas visibles + margen)
  var MARGEN = 5;          // filas extra arriba y abajo para scroll fluido
  var registro = {};
  var primerBuscador = null;

  function norm(s) {
    return String(s || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").trim().toLowerCase();
  }

  // «-$ 1.234,56», «≈ 35,2 %», «dd/mm/aaaa», «mm/aaaa» o texto
  function clave(celda) {
    var t = celda ? celda.textContent.trim() : "";
    var f = t.match(/^(?:(\d\d)\/)?(\d\d)\/(\d{4})/);
    if (f) { return Number(f[3] + f[2] + (f[1] || "00")); }
    var n = t.replace(/[$≈%\s]|días/g, "");
    if (/^-?\d{1,3}(\.\d{3})*(,\d+)?$|^-?\d+(,\d+)?$/.test(n)) { return Number(n.replace(/\./g, "").replace(",", ".")); }
    return t === "—" ? "" : t.toLowerCase();
  }

  function comparar(a, b) {
    if (a === "" || b === "") { return (a === "") - (b === ""); }
    if (typeof a === "number" && typeof b === "number") { return a - b; }
    return String(a).localeCompare(String(b), "es", { numeric: true });
  }

  function textoFila(fila) {
    return norm(Array.from(fila.cells).filter(function (c) { return !c.querySelector("form"); })
      .map(function (c) { return c.textContent; }).join(" "));
  }

  function crearSpacer(cols) {
    var tr = document.createElement("tr");
    tr.className = "v-spacer";
    tr.setAttribute("aria-hidden", "true");
    var td = document.createElement("td");
    td.colSpan = cols;
    tr.appendChild(td);
    return tr;
  }

  document.querySelectorAll(".tabla-scroll > table").forEach(function (tabla) {
    if (tabla.closest(".documento")) { return; } // grilla editable de derivaciones: no virtualizar ni buscar
    var cuerpo = tabla.tBodies[0];
    if (!cuerpo || !tabla.tHead || cuerpo.querySelector("[rowspan], [colspan]")) { return; }
    var todas = Array.from(cuerpo.rows);
    var totalInicial = todas.length;
    var esCross = Boolean(tabla.dataset.tabla);
    if (totalInicial < MINIMO && !esCross) { return; }

    var caja = tabla.parentNode;
    var cols = tabla.tHead.rows[0].cells.length;
    var esDetalleGrafico = Boolean(tabla.closest("details.ver-datos"));
    var colFiltro = tabla.dataset.colFiltro !== undefined ? Number(tabla.dataset.colFiltro) : null;

    var textos = todas.map(textoFila);
    var clavesCol = colFiltro !== null ? todas.map(function (f) {
      return f.cells[colFiltro] ? norm(f.cells[colFiltro].textContent) : "";
    }) : null;
    var orden = todas.map(function (_, i) { return i; });
    var activas = orden.slice();
    var consulta = "";
    var filtroExt = null; // { valor, etiqueta }
    var virtual = !esDetalleGrafico && totalInicial >= UMBRAL_VIRTUAL;
    var altoFila = 42;

    // Medir altura real de fila y bloquear anchos mínimos de columna antes de virtualizar
    if (virtual) {
      var muestra = todas.slice(0, Math.min(12, totalInicial));
      var sumH = muestra.reduce(function (s, tr) { return s + (tr.getBoundingClientRect().height || 42); }, 0);
      if (sumH > 0) { altoFila = Math.max(36, Math.round(sumH / muestra.length)); }
      Array.from(tabla.tHead.rows[0].cells).forEach(function (th) {
        var w = Math.ceil(th.getBoundingClientRect().width);
        if (w > 0) { th.style.minWidth = w + "px"; }
      });
    }

    var spArriba = crearSpacer(cols);
    var spAbajo = crearSpacer(cols);
    var ultimoRango = [-1, -1];
    var rafId = 0;

    // Pie de tabla con conteo vivo y pill de filtro de gráfico
    var pie = null, pieInfo = null, pieBadge = null, pieChipWrap = null;
    if (!esDetalleGrafico && (totalInicial >= MINIMO || esCross)) {
      if (totalInicial >= UMBRAL_ALTO) { caja.classList.add("virtual"); }
      caja.classList.add("con-pie");
      pie = document.createElement("div");
      pie.className = "tabla-pie";
      var izq = document.createElement("div");
      izq.className = "tabla-pie-izq";
      pieInfo = document.createElement("span");
      pieInfo.setAttribute("role", "status");
      pieChipWrap = document.createElement("span");
      izq.append(pieInfo, pieChipWrap);
      pieBadge = document.createElement("span");
      pie.append(izq, pieBadge);
      caja.after(pie);
    }

    function actualizarPie(ini, fin) {
      if (!pieInfo) { return; }
      var n = activas.length;
      if (n === 0) {
        pieInfo.textContent = "Sin coincidencias (de " + totalInicial.toLocaleString("es-AR") + " filas)";
      } else if (virtual && n >= UMBRAL_VIRTUAL) {
        pieInfo.textContent = "Filas " + (ini + 1).toLocaleString("es-AR") + "–" + fin.toLocaleString("es-AR") + " de " + n.toLocaleString("es-AR") +
          (n < totalInicial ? " (filtradas de " + totalInicial.toLocaleString("es-AR") + ")" : "");
      } else {
        pieInfo.textContent = n.toLocaleString("es-AR") + (n === 1 ? " fila" : " filas") +
          (n < totalInicial ? " de " + totalInicial.toLocaleString("es-AR") : "");
      }
      if (pieBadge) {
        if (virtual && n >= UMBRAL_VIRTUAL) {
          pieBadge.className = "v-badge";
          pieBadge.textContent = "Vista fluida · " + Math.max(0, fin - ini) + " en pantalla";
        } else {
          pieBadge.className = "";
          pieBadge.textContent = "";
        }
      }
      if (pieChipWrap) {
        pieChipWrap.replaceChildren();
        if (filtroExt) {
          var pill = document.createElement("span");
          pill.className = "filtro-activo-pill";
          pill.append(document.createTextNode("Gráfico: " + filtroExt.etiqueta + " "));
          var btnX = document.createElement("button");
          btnX.type = "button";
          btnX.setAttribute("aria-label", "Quitar filtro del gráfico");
          btnX.textContent = "×";
          btnX.addEventListener("click", function () {
            var id = tabla.dataset.tabla;
            limpiarFiltroExterno();
            document.dispatchEvent(new CustomEvent("backlab:filtro-limpio", { detail: { tabla: id } }));
          });
          pill.appendChild(btnX);
          pieChipWrap.appendChild(pill);
        }
      }
    }

    function pintarVentana(forzar) {
      var n = activas.length;
      if (!virtual || n < UMBRAL_VIRTUAL) {
        var frag = document.createDocumentFragment();
        for (var k = 0; k < n; k++) { frag.appendChild(todas[activas[k]]); }
        cuerpo.replaceChildren(frag);
        ultimoRango = [0, n];
        actualizarPie(0, n);
        return;
      }
      var top = caja.scrollTop;
      var altoVis = caja.clientHeight || 480;
      var ini = Math.max(0, Math.floor(top / altoFila) - MARGEN);
      var fin = Math.min(n, Math.ceil((top + altoVis) / altoFila) + MARGEN);
      if (!forzar && ini === ultimoRango[0] && fin === ultimoRango[1]) { return; }
      ultimoRango = [ini, fin];
      spArriba.firstChild.style.height = (ini * altoFila) + "px";
      spAbajo.firstChild.style.height = ((n - fin) * altoFila) + "px";
      var fragV = document.createDocumentFragment();
      if (ini > 0) { fragV.appendChild(spArriba); }
      for (var j = ini; j < fin; j++) { fragV.appendChild(todas[activas[j]]); }
      if (fin < n) { fragV.appendChild(spAbajo); }
      cuerpo.replaceChildren(fragV);
      actualizarPie(ini, fin);
    }

    function recalcular() {
      var q = norm(consulta);
      var fVal = filtroExt ? norm(filtroExt.valor) : "";
      activas = orden.filter(function (idx) {
        if (fVal) {
          if (clavesCol) {
            if (clavesCol[idx] !== fVal) { return false; }
          } else if (textos[idx].indexOf(fVal) === -1) {
            return false;
          }
        }
        if (q && textos[idx].indexOf(q) === -1) { return false; }
        return true;
      });
      if (tabla.tFoot) { tabla.tFoot.hidden = Boolean(q || fVal); }
      caja.scrollTop = 0;
      pintarVentana(true);
    }

    if (virtual) {
      caja.addEventListener("scroll", function () {
        if (rafId) { return; }
        rafId = requestAnimationFrame(function () {
          rafId = 0;
          pintarVentana(false);
        });
      }, { passive: true });
    }

    // Ordenamiento por encabezado
    if (totalInicial >= MINIMO) {
      Array.from(tabla.tHead.rows[0].cells).forEach(function (th, i) {
        if (!th.textContent.trim() || th.hasAttribute("data-sin-orden") || (todas[0] && todas[0].cells[i] && todas[0].cells[i].querySelector("form"))) { return; }
        var boton = document.createElement("button");
        boton.type = "button";
        while (th.firstChild) { boton.appendChild(th.firstChild); }
        th.appendChild(boton);
        boton.addEventListener("click", function () {
          var sube = th.getAttribute("aria-sort") !== "ascending";
          Array.from(th.parentNode.cells).forEach(function (c) { c.removeAttribute("aria-sort"); });
          th.setAttribute("aria-sort", sube ? "ascending" : "descending");
          var pares = orden.map(function (idx) { return [clave(todas[idx].cells[i]), idx]; });
          pares.sort(function (a, b) {
            if (a[0] === "" || b[0] === "") { return comparar(a[0], b[0]); }
            return (sube ? 1 : -1) * comparar(a[0], b[0]);
          });
          orden = pares.map(function (p) { return p[1]; });
          recalcular();
        });
      });
    }

    // Buscador con atajo «/» integrado en .filtros o en una cabecera unificada (nunca dos barras --tibio seguidas)
    if (!esDetalleGrafico && totalInicial >= MINIMO) {
      var barra = document.createElement("div");
      barra.className = "buscar";
      var wrap = document.createElement("span");
      wrap.className = "buscar-campo";
      var campo = document.createElement("input");
      campo.type = "search";
      campo.placeholder = "Buscar en la tabla";
      campo.setAttribute("aria-label", "Buscar en la tabla");
      var kbd = document.createElement("kbd");
      kbd.className = "buscar-atajo";
      kbd.setAttribute("aria-hidden", "true");
      kbd.textContent = "/";
      wrap.append(campo, kbd);
      barra.append(wrap);
      if (!primerBuscador) { primerBuscador = campo; }

      var antes = caja.previousElementSibling;
      if (antes && antes.matches(".filtros") && !antes.querySelector(".buscar")) {
        antes.appendChild(barra);
      } else {
        var cabeza = document.createElement("div");
        cabeza.className = "cabeza-tabla";
        caja.before(cabeza);
        if (antes && antes.matches("h2, h3")) {
          cabeza.appendChild(antes);
        } else if (tabla.dataset.titulo) {
          var h = document.createElement("h2");
          h.textContent = tabla.dataset.titulo;
          cabeza.appendChild(h);
        }
        cabeza.appendChild(barra);
      }

      campo.addEventListener("input", function () {
        consulta = campo.value;
        recalcular();
      });
      campo.addEventListener("keydown", function (e) {
        if (e.key === "Enter") { e.preventDefault(); }
        if (e.key === "Escape") {
          if (campo.value) { campo.value = ""; consulta = ""; recalcular(); }
          campo.blur();
        }
      });
    }

    function aplicarFiltroExterno(valor, etiqueta) {
      if (!valor || (filtroExt && norm(filtroExt.valor) === norm(valor))) {
        filtroExt = null;
      } else {
        filtroExt = { valor: valor, etiqueta: etiqueta || valor };
      }
      recalcular();
      return Boolean(filtroExt);
    }
    function limpiarFiltroExterno() {
      filtroExt = null;
      recalcular();
    }

    if (tabla.dataset.tabla) {
      registro[tabla.dataset.tabla] = {
        filtrar: aplicarFiltroExterno,
        limpiar: limpiarFiltroExterno,
        activo: function () { return filtroExt ? filtroExt.valor : null; }
      };
    }

    pintarVentana(true);
  });

  // Atajo global «/» para saltar al buscador de la tabla principal
  document.addEventListener("keydown", function (e) {
    if (e.key !== "/" || e.ctrlKey || e.metaKey || e.altKey || !primerBuscador) { return; }
    var tag = document.activeElement && document.activeElement.tagName;
    if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || (document.activeElement && document.activeElement.isContentEditable)) { return; }
    e.preventDefault();
    primerBuscador.focus();
    primerBuscador.select();
  });

  window.BacklabTablas = {
    filtrar: function (id, valor, etiqueta) {
      return registro[id] ? registro[id].filtrar(valor, etiqueta) : false;
    },
    limpiar: function (id) {
      if (registro[id]) { registro[id].limpiar(); }
    }
  };
})();
