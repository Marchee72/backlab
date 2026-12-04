// Un formulario POST se envía una sola vez: un doble clic no duplica lo cargado a mano.
// El primer envío sigue su curso normal (con el name/value del botón que se tocó); los siguientes se descartan.
document.addEventListener("submit", function (e) {
  var f = e.target;
  if (e.defaultPrevented || f.method !== "post") return;
  if (f.dataset.enviado) e.preventDefault();
  else f.dataset.enviado = "1";
});
// Al volver con «Atrás» (bfcache) el formulario se puede enviar de nuevo.
window.addEventListener("pageshow", function () {
  document.querySelectorAll("form[data-enviado]").forEach(function (f) { delete f.dataset.enviado; });
});
