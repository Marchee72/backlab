// Norma de los cajones: un clic fuera (en el fondo oscurecido) lo cierra.
(function () {
  "use strict";
  function afuera(e) {
    var d = e.target;
    if (!d.matches || !d.matches("dialog.ventana[open]")) { return false; }
    var r = d.getBoundingClientRect();
    return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
  }
  var empezoAfuera = false; // arrastrar una selección desde adentro y soltar afuera no cierra
  document.addEventListener("pointerdown", function (e) { empezoAfuera = afuera(e); });
  document.addEventListener("click", function (e) {
    if (empezoAfuera && afuera(e)) { e.target.close("afuera"); }
  });
})();
