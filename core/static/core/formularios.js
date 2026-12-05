// Ventanas tipo drawer, zona de archivos, validación en vivo, pegado reactivo y filas progresivas.
(function () {
  "use strict";
  var pesos = new Intl.NumberFormat("es-AR", { style: "currency", currency: "ARS", minimumFractionDigits: 2 });

  // <a|button data-abrir="id"> abre ese <dialog> como drawer; sin JavaScript el enlace lleva a la página.
  document.addEventListener("click", function (e) {
    var b = e.target.closest("[data-abrir]");
    if (!b || e.ctrlKey || e.metaKey || e.shiftKey) { return; }
    var d = document.getElementById(b.dataset.abrir);
    if (!d) { return; }
    e.preventDefault();
    if (b.dataset.accion) { // una sola ventana para todas las filas: se completa con los datos de la que se tocó
      var f = d.querySelector("form.campos");
      f.action = b.dataset.accion;
      var de = d.querySelector("[data-de]");
      if (de) { de.textContent = b.dataset.de || ""; }
      Object.keys(b.dataset).forEach(function (k) {
        if (k.indexOf("campo") === 0) {
          var el = f.elements[k.slice(5).toLowerCase()];
          if (el) { el.value = b.dataset[k]; }
        }
      });
      var filtroSel = d.querySelector("[data-filtrar-select]");
      if (filtroSel) { filtroSel.value = ""; filtroSel.dispatchEvent(new Event("input")); }
      actualizarNotaDescartar(d);
    }
    d.showModal();
  });

  // Zona de archivos con quitar archivo individual (DataTransfer)
  function peso(n) {
    return n < 1024 * 1024 ? Math.max(1, Math.round(n / 1024)) + " KB" : (n / 1048576).toFixed(1).replace(".", ",") + " MB";
  }
  function pintarArchivos(input) {
    var zona = input.parentNode;
    var files = Array.from(input.files || []);
    zona.classList.toggle("con-archivos", files.length > 0);
    var lista = zona.querySelector(".elegidos");
    if (!lista) { return; }
    lista.replaceChildren.apply(lista, files.map(function (f, idx) {
      var li = document.createElement("li"), n = document.createElement("span"), t = document.createElement("small");
      n.textContent = f.name;
      t.textContent = peso(f.size);
      li.append(n, t);
      if (typeof DataTransfer !== "undefined") {
        var q = document.createElement("button");
        q.type = "button";
        q.className = "quitar-archivo";
        q.setAttribute("aria-label", "Quitar " + f.name);
        q.textContent = "×";
        q.addEventListener("click", function (ev) {
          ev.preventDefault();
          ev.stopPropagation();
          var dt = new DataTransfer();
          Array.from(input.files).forEach(function (item, j) { if (j !== idx) { dt.items.add(item); } });
          input.files = dt.files;
          pintarArchivos(input);
        });
        li.appendChild(q);
      }
      return li;
    }));
  }
  document.addEventListener("change", function (e) {
    if (e.target.matches(".archivos input")) { pintarArchivos(e.target); }
  });
  ["dragenter", "dragleave", "drop"].forEach(function (tipo) {
    document.addEventListener(tipo, function (e) {
      if (e.target.matches && e.target.matches(".archivos input")) {
        e.target.parentNode.classList.toggle("arrastrando", tipo === "dragenter");
      }
    });
  });

  // Validación y previsualización en vivo de importes (es-AR: 1.234,56 o 1234,56 o 1234.56)
  function parsearImporte(txt) {
    var t = txt.trim().replace(/\s+/g, "");
    if (!t) { return null; }
    if (/^-?\d{1,3}(\.\d{3})+(,\d{1,2})?$/.test(t)) { return Number(t.replace(/\./g, "").replace(",", ".")); }
    if (/^-?\d+(,\d{1,2})?$/.test(t)) { return Number(t.replace(",", ".")); }
    if (/^-?\d+(\.\d{1,2})?$/.test(t)) { return Number(t); }
    return NaN;
  }
  function feedbackDe(input) {
    var fb = input.parentNode && input.parentNode.querySelector(".campo-feedback");
    if (!fb && input.parentNode && input.parentNode.tagName === "LABEL") {
      fb = document.createElement("span");
      fb.className = "campo-feedback";
      fb.setAttribute("aria-live", "polite");
      input.after(fb);
    }
    return fb;
  }
  document.addEventListener("input", function (e) {
    var inp = e.target;
    if (!inp.matches('input[inputmode="decimal"]')) { return; }
    var fb = feedbackDe(inp);
    var v = parsearImporte(inp.value);
    if (v === null) {
      inp.classList.remove("campo-invalido");
      if (fb) { fb.className = "campo-feedback"; fb.textContent = ""; }
    } else if (isNaN(v)) {
      inp.classList.add("campo-invalido");
      if (fb) { fb.className = "campo-feedback err"; fb.textContent = "Usá coma para decimales, ej: 1.234,56"; }
    } else {
      inp.classList.remove("campo-invalido");
      if (fb) { fb.className = "campo-feedback ok"; fb.textContent = "Interpretado: " + pesos.format(v); }
    }
  });

  // Regla viva en Diferencias: si pasa a DESCARTADA, la nota es obligatoria
  function actualizarNotaDescartar(dlg) {
    if (!dlg || dlg.id !== "cambiar-diferencia") { return; }
    var est = dlg.querySelector('select[name="estado"]');
    var nota = dlg.querySelector('textarea[name="nota"]');
    if (!est || !nota) { return; }
    var desc = est.value === "DESCARTADA";
    nota.required = desc;
    var fb = feedbackDe(nota);
    if (desc && !nota.value.trim()) {
      nota.classList.add("campo-invalido");
      if (fb) { fb.className = "campo-feedback err"; fb.textContent = "Explicá por qué se descarta."; }
    } else {
      nota.classList.remove("campo-invalido");
      if (fb) { fb.className = "campo-feedback" + (desc ? " ok" : ""); fb.textContent = desc ? "Listo para descartar." : ""; }
    }
  }
  document.addEventListener("change", function (e) {
    if (e.target.matches('#cambiar-diferencia select[name="estado"]')) {
      actualizarNotaDescartar(e.target.closest("dialog"));
    }
  });
  document.addEventListener("input", function (e) {
    if (e.target.matches('#cambiar-diferencia textarea[name="nota"]')) {
      actualizarNotaDescartar(e.target.closest("dialog"));
    }
  });

  // Filtro en vivo sobre un <select> dentro de un drawer (ej: Asignar paciente)
  document.querySelectorAll("[data-filtrar-select]").forEach(function (inp) {
    var sel = document.getElementById(inp.dataset.filtrarSelect);
    if (!sel) { return; }
    var originales = Array.from(sel.options).map(function (o) { return { value: o.value, text: o.textContent }; });
    function norm(s) { return s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase(); }
    inp.addEventListener("input", function () {
      var q = norm(inp.value.trim()), actual = sel.value;
      sel.replaceChildren();
      originales.forEach(function (o, i) {
        if (i === 0 || !q || norm(o.text).indexOf(q) !== -1) {
          var opt = document.createElement("option");
          opt.value = o.value; opt.textContent = o.text;
          if (o.value === actual) { opt.selected = true; }
          sel.appendChild(opt);
        }
      });
    });
  });

  // Vista previa en vivo al pegar filas de planilla en Pacientes
  document.querySelectorAll("textarea[data-previa-pegado]").forEach(function (ta) {
    var box = document.getElementById(ta.dataset.previaPegado);
    if (!box) { return; }
    var tbody = box.querySelector("tbody"), cnt = box.querySelector("[data-pegado-cuenta]");
    function pintar() {
      var lineas = ta.value.split(/\r?\n/).filter(function (l) { return l.trim() !== ""; });
      box.hidden = lineas.length === 0;
      if (cnt) { cnt.textContent = lineas.length + (lineas.length === 1 ? " fila detectada" : " filas detectadas"); }
      tbody.replaceChildren();
      lineas.slice(0, 40).forEach(function (l) {
        var c = l.split(/\t|;/).map(function (x) { return x.trim(); });
        var tr = document.createElement("tr");
        var ok = Boolean(c[0] && c[1]);
        [c[0] || "—", c[1] || "—", c[2] || "—", c[3] || "—"].forEach(function (v) {
          var td = document.createElement("td"); td.textContent = v; tr.appendChild(td);
        });
        var tdE = document.createElement("td"), sp = document.createElement("span");
        sp.className = "chip " + (!ok ? "vencida-p" : c[2] ? "completo" : "parcial");
        sp.textContent = !ok ? "Faltan datos" : c[2] ? "Lista" : "Sin autoriz.";
        tdE.appendChild(sp); tr.appendChild(tdE);
        tbody.appendChild(tr);
      });
    }
    ta.addEventListener("input", pintar);
    pintar();
  });

  // Filas progresivas en Cargar derivaciones: arranca con 2 filas y revela de a una
  document.querySelectorAll("[data-filas-progresivas]").forEach(function (tabla) {
    var filas = Array.from(tabla.querySelectorAll("tbody tr"));
    if (filas.length <= 2) { return; }
    var visibles = 2;
    filas.forEach(function (tr, i) {
      var usada = tr.querySelector(".errorlist") || Array.from(tr.querySelectorAll("input:not([type=checkbox]), select")).some(function (el) { return el.value && el.value.trim() !== ""; });
      if (usada && i + 1 > visibles) { visibles = i + 1; }
    });
    var btn = document.querySelector("[data-agregar-fila]");
    function sync() {
      filas.forEach(function (tr, i) { tr.classList.toggle("fila-oculta", i >= visibles); });
      if (btn) { btn.hidden = visibles >= filas.length; }
    }
    if (btn) {
      btn.addEventListener("click", function () {
        if (visibles < filas.length) {
          visibles += 1; sync();
          var primero = filas[visibles - 1].querySelector("select, input");
          if (primero) { primero.focus(); }
        }
      });
    }
    sync();
  });

  // <form data-auto>: cada filtro se aplica al elegirlo. Un mes a medio tipear (año 0002) o vacío todavía no.
  document.addEventListener("change", function (e) {
    var c = e.target;
    if (!c.name || !c.form || !c.form.hasAttribute("data-auto")) { return; }
    if (c.type === "month" && !/^(19|20)\d\d-\d\d$/.test(c.value)) { return; }
    c.form.requestSubmit();
  });

  // Presets rápidos de período en Métricas
  document.querySelectorAll("[data-preset-meses]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var form = btn.closest("form");
      if (!form) { return; }
      var desde = form.querySelector('input[name="desde"]');
      var hasta = form.querySelector('input[name="hasta"]');
      if (!desde || !hasta) { return; }
      var base = hasta.value ? new Date(hasta.value + "-01T12:00:00") : new Date();
      var n = btn.dataset.presetMeses;
      var d = new Date(base.getFullYear(), base.getMonth(), 1);
      if (n === "anio") {
        d = new Date(base.getFullYear(), 0, 1);
      } else {
        d.setMonth(d.getMonth() - (Number(n) - 1));
      }
      var ym = function (dt) { return dt.getFullYear() + "-" + String(dt.getMonth() + 1).padStart(2, "0"); };
      desde.value = ym(d);
      hasta.value = ym(base);
      form.requestSubmit ? form.requestSubmit() : form.submit();
    });
  });
})();
