// Los rankings recorren toda la historia: se piden después de que la página ya muestra la plata.
const caja = document.querySelector("[data-rankings]");
if (caja) {
  const cuerpo = caja.querySelector(".rankings-cuerpo");
  fetch(caja.dataset.rankings, { redirect: "error" })  // sesión vencida: no pegar el login adentro de la caja
    .then(r => { if (!r.ok) throw new Error(r.status); return r.text(); })
    .then(html => { cuerpo.innerHTML = html; })
    .catch(() => {
      const a = document.createElement("a");
      a.href = caja.dataset.metricas;
      a.textContent = "Ver rankings en Métricas";
      cuerpo.replaceChildren(a);
    })
    .finally(() => caja.removeAttribute("aria-busy"));
}
