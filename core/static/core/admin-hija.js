// Pantalla del admin abierta dentro del cajón: para Django, la página que la contiene es la que «abrió la ventana».
if (window.frameElement && window.parent !== window) {
  window.opener = window.parent;
  window.close = () => window.frameElement && window.frameElement.closest("dialog").close();
}
