// «Volver»: recuerda las pantallas visitadas en esta pestaña. Cambiar un filtro no suma un paso.
const ruta = paso => paso.split('?')[0];
function recordar(evento) {
  const cabeza = document.querySelector('.membrete');
  if (!cabeza) return;  // ventanas emergentes del admin
  if (!cabeza.querySelector('.menu')) return sessionStorage.removeItem('recorrido');  // sin sesión no queda rastro
  const aca = location.pathname, consulta = cabeza.dataset.metodo === 'GET';
  let pasos = JSON.parse(sessionStorage.getItem('recorrido') || '[]');
  const volviendo = evento.persisted || sessionStorage.getItem('volviendo')
    || performance.getEntriesByType('navigation')[0]?.type === 'back_forward';
  sessionStorage.removeItem('volviendo');
  if (consulta) {  // el resultado de un envío no es un lugar al que se pueda volver
    const i = volviendo ? pasos.map(ruta).lastIndexOf(aca) : -1;
    if (i >= 0) pasos.length = i;
    else if (pasos.length && ruta(pasos.at(-1)) === aca) pasos.pop();
    pasos.push(aca + location.search);
    pasos = pasos.slice(-30);
    sessionStorage.setItem('recorrido', JSON.stringify(pasos));
  }
  const caja = document.querySelector('.atras');
  const antes = pasos.at(consulta ? -2 : -1);
  if (!caja || !antes) return;
  const enlace = caja.querySelector('a');
  enlace.href = antes;
  enlace.onclick = e => { if (!(e.ctrlKey || e.metaKey || e.shiftKey)) sessionStorage.setItem('volviendo', '1'); };
  caja.hidden = false;
}
// Corre ya, antes del primer dibujado: si «Volver» apareciera después, la pantalla saltaría.
recordar({});
addEventListener('pageshow', evento => { if (evento.persisted) recordar(evento); });
