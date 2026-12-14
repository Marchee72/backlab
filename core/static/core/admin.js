// la primera miga del admin dice «Inicio», que en la app es otra pantalla
const miga = document.querySelector('.breadcrumbs a');
if (miga) miga.textContent = 'Configuración';

// los formularios de la app no llevan dos puntos en las etiquetas
for (const l of document.querySelectorAll('.aligned label, .aligned legend')) {
  const t = l.lastChild;
  if (t && t.nodeType === 3) t.textContent = t.textContent.replace(/:\s*$/, '');
}

// dentro del cajón, un enlace que no es popup no se puede enmarcar: abre en la pantalla completa
if (window.frameElement) document.addEventListener("click", (e) => {
  const a = e.target.closest("a[href]");
  if (a && !a.getAttribute("href").startsWith("#") && !new URL(a.href).searchParams.has("_popup")) a.target = "_top";
});

// Norma: nada de ventanas nuevas. Los popups del admin (agregar, editar, borrar, buscar) abren en el cajón lateral.
const ventanaNativa = window.open.bind(window);
const aMedias = new Map(); // cajones cerrados con un clic afuera y algo escrito: al reabrir, sigue ahí
function abrirCajon(url, nombre) {
  const clave = nombre + " " + url;
  const guardado = aMedias.get(clave);
  if (guardado) {
    aMedias.delete(clave);
    guardado.showModal();
    return guardado.querySelector("iframe").contentWindow;
  }
  const d = document.createElement("dialog");
  d.className = "ventana ancha ventana-admin";
  d.innerHTML = '<div class="ventana-tope"><h2></h2><form method="dialog"><button class="cerrar">Cerrar</button></form></div><iframe></iframe>';
  const marco = d.querySelector("iframe");
  marco.name = nombre; // Django identifica el campo que abrió el popup por el nombre de la ventana
  marco.title = "Formulario";
  let escrito = false;
  marco.addEventListener("load", () => {
    d.querySelector("h2").textContent = (marco.contentDocument.title || "").split(" · ")[0];
    marco.contentDocument.addEventListener("input", () => { escrito = true; });
    marco.classList.add("lista");
  });
  d.addEventListener("close", () => {
    if (d.returnValue === "afuera" && escrito) { d.returnValue = ""; aMedias.set(clave, d); return; }
    setTimeout(() => d.remove(), 300); // deja terminar la salida
  });
  marco.src = url;
  document.body.append(d);
  d.showModal();
  return marco.contentWindow;
}
window.open = (url, nombre, rasgos) => {
  const u = new URL(url, location.href);
  if (u.origin !== location.origin || !u.searchParams.has("_popup")) return ventanaNativa(url, nombre, rasgos);
  return abrirCajon(u.href, nombre);
};

// «Agregar» del índice y de las listas: mismo cajón; al guardar se recarga la pantalla.
document.addEventListener("click", (e) => {
  const a = e.target.closest(".ajustes a.accion:not(.ver), .object-tools a.addlink"); // «Ver» abre la lista en la pantalla
  if (!a || e.ctrlKey || e.metaKey || e.shiftKey || window.frameElement) return;
  e.preventDefault();
  const u = new URL(a.href);
  u.searchParams.set("_popup", "1");
  abrirCajon(u.href, "nuevo");
});
// clic en una fila de la lista: abre el registro en el cajón para editarlo; otro enlace de la fila navega como siempre
document.addEventListener("click", (e) => {
  if (e.ctrlKey || e.metaKey || e.shiftKey || window.frameElement) return;
  if (e.target.closest("input, select, button, label")) return;
  const enlace = e.target.closest("#result_list tbody tr")?.querySelector("th a[href]");
  const otro = e.target.closest("a[href]");
  if (!enlace || (otro && otro !== enlace)) return;
  const u = new URL(enlace.href, location.href);
  if (u.origin !== location.origin) return;
  e.preventDefault();
  u.searchParams.set("_popup", "1");
  abrirCajon(u.href, "editar");
});
const cajonesLista = new Set(["nuevo", "editar"]);
for (const nombre of ["dismissAddRelatedObjectPopup", "dismissChangeRelatedObjectPopup", "dismissDeleteRelatedObjectPopup"]) {
  const original = window[nombre];
  window[nombre] = (win, ...resto) => {
    if (cajonesLista.has(win.name)) location.reload();
    else if (original) original(win, ...resto);
  };
}

// pastilla de filtros en las listas: cada desplegable navega al cambiar
document.addEventListener("change", (e) => {
  const sel = e.target.closest("select[data-ir]");
  if (sel && sel.value) location.href = sel.value;
});

// «Volver» del panel «Antes de guardar»: lo saca (y con él la elección) y devuelve el pie normal para seguir editando
const volver = (panel) => panel.replaceWith(panel.querySelector("template").content);
document.addEventListener("click", (e) => {
  const panel = e.target.closest("[data-volver]")?.closest(".retro");
  if (panel) volver(panel);
});
// editar algo con el panel abierto cambia lo que hay que confirmar: igual que «Volver», al guardar se pregunta de nuevo
document.addEventListener("input", (e) => {
  const panel = !e.target.closest(".retro") && document.querySelector(".retro");
  if (panel) volver(panel);
});
