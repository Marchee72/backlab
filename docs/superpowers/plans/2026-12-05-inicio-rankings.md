# Inicio: rankings, último mes y accesos — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Sumar al Inicio la línea del último mes facturado, el bloque "Ir a" y una caja de rankings de análisis (toda la historia) que se carga aparte.

**Architecture:** La hoja de plata no se toca salvo una línea al pie, que sale de los `estados` que ya se leen (cero consultas nuevas). Los rankings los calcula `core/inicio.py` con `metricas.calculos` y los sirve una ruta nueva como fragmento HTML; el Inicio lo pide con `fetch` después de cargar. Las pestañas son radios + CSS, sin JS.

**Tech Stack:** Django 5.2, plantillas de Django, CSS en `core/static/core/backlab.css`, un JS chico sin dependencias, pytest-django.

**Spec:** `docs/superpowers/specs/2026-12-05-inicio-rankings-design.md`

## Global Constraints

- La hoja de plata (total, avance, Cobrado / Debitado / Falta cobrar, "Ver mes por mes") queda como está; solo se agrega la línea del último mes al pie.
- Rankings: toda la historia = desde el primer `periodo` de factura no histórica hasta el último; cálculos solo con `metricas.calculos.filas` + `por_analisis` (mismos números que Métricas).
- Top 5 por pestaña. Pestañas y textos: «Más pedidos», «Más rentables», «Menos rentables»; encabezado «desde octubre 2026» (mes en minúscula, como `|date:"F Y"|lower`).
- Análisis sin costo (`ganancia_total is None`) fuera de las pestañas de rentabilidad; costo aproximado con «≈ » delante del importe, como en `metricas/analisis.html`.
- Sin Chart.js en el Inicio (`"<canvas" not in html` sigue valiendo).
- Pesos con el filtro `pesos:0`; negativos salen «-$ …» del filtro, no se arman a mano.
- Cada commit termina con la línea `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`; se agregan solo los archivos de la tarea (el árbol tiene otros cambios sin commitear del usuario).
- Textos de estado: «Calculando…», «Todavía no hay análisis cargados», «Ver rankings en Métricas» (si falla el pedido), «Ningún análisis con costo cargado» (pestaña de rentabilidad vacía).

## Review Focus

1. **Sesión vencida mientras el Inicio está abierto:** el `fetch` recibe un redirect al login; no debe pegar la página de login dentro de la caja. Se pide con `redirect: "error"` y cae al enlace «Ver rankings en Métricas» (Task 3, chequeo manual).
2. **Base con solo facturas históricas del Excel:** sin renglones, los rankings dicen «Todavía no hay análisis cargados» y la línea del último mes no aparece (Task 1 y Task 2, tests).
3. **Hay renglones pero ninguno con costo:** «Más pedidos» se llena y las dos de rentabilidad dicen «Ningún análisis con costo cargado» en vez de quedar vacías (Task 2, test).
4. **«Menos rentables» con negativos:** la barra se mide por el valor absoluto y va en `--vencido`; los positivos en `--cobrado` (Task 2, test sobre `largo` y `negativo`).
5. **Descripciones largas en el celular:** se cortan con elipsis en una línea, sin scroll horizontal (Task 3, chequeo manual a 375 px).

---

### Task 1: Línea del último mes y bloque «Ir a»

**Files:**
- Modify: `core/inicio.py` (`plata_por_periodo`)
- Modify: `core/templates/core/inicio.html`
- Modify: `core/static/core/backlab.css` (sección `/* inicio … */`)
- Test: `tests/test_inicio.py`

**Interfaces:**
- Produces: `plata_por_periodo(...)["ultimo_mes"]`: `Fila | None` (nombre `"Octubre 2026"`, `facturado` = suma de `Factura.total` de todas las facturas, históricas incluidas, cuyo `periodo` es el último `periodo` de una factura **no histórica**; `None` si no hay no históricas).

- [ ] **Step 1: Tests que fallan** en `tests/test_inicio.py`:

```python
def test_ultimo_mes_facturado(factura):
    factura(date(2026, 9, 1), "100")
    factura(date(2026, 10, 1), "400")
    factura(date(2026, 10, 1), "50", historica=True)  # del mismo mes, suma
    factura(date(2026, 11, 1), "999", historica=True)  # el mes lo marcan las no históricas
    u = plata()["ultimo_mes"]
    assert (u.nombre, u.facturado) == ("Octubre 2026", 450)


def test_sin_ultimo_mes_si_todo_es_historico(admin_client, factura):
    factura(date(2025, 3, 1), "100", historica=True)
    assert plata()["ultimo_mes"] is None
    assert "Último mes facturado" not in admin_client.get("/").content.decode()
```

y cambiar `test_inicio_accesos_y_diferencias`: en lugar de `"1 grupo de diferencias sin resolver"` asertar `"Ir a" in html`, `'class="cuenta"' in html` con el número `1` dentro (ver Step 3), `f'href="{reverse("metricas:analisis")}"' in html` y `"Último mes facturado" in html and "octubre 2026" in html`. Agregar:

```python
def test_ir_a_sin_diferencias_no_muestra_cuenta(admin_client, db):
    html = admin_client.get("/").content.decode()
    assert f'href="{reverse("control:diferencias")}"' in html and 'class="cuenta"' not in html
```

- [ ] **Step 2: Correr y ver que fallan.** `pytest tests/test_inicio.py -v -m "not lento"` → FAIL (`KeyError: 'ultimo_mes'`, faltan los enlaces).

- [ ] **Step 3: Implementar.**
  - En `plata_por_periodo`, con los `estados` ya leídos: `ultimo_mes = _fila(f"{MONTHS[m].capitalize()} {a}", pares_del_mes, suma=True)` o `None`. Sin consultas nuevas.
  - En `inicio.html`, al pie de la hoja (después del `dialog`, dentro de `{% if plata %}`): `{% if plata.ultimo_mes %}<p class="ultimo-mes"><span class="nota">Último mes facturado, {{ plata.ultimo_mes.nombre|lower }}:</span> <b>{{ plata.ultimo_mes.facturado|pesos:0 }}</b></p>{% endif %}`.
  - En `.cargar`, reemplazar el botón suelto de presupuesto y el `a.pendiente` por un `<nav aria-labelledby="ir-titulo">` con `<h2 id="ir-titulo">Ir a</h2>` y tres `a.carga-fila` (sin ícono de subir): Diferencias → `control:diferencias` con `<span class="cuenta">{{ grupos_diferencias }}</span>` solo si hay; Rentabilidad de análisis → `metricas:analisis`; Armar presupuesto → `precios:presupuesto`.
  - CSS: `.ultimo-mes` con borde superior `var(--linea)`, mismo inset que `.partes`; `.cuenta` como pastilla blanca con texto `var(--accion)`. Borrar las reglas `.pendiente*` y `.cargar a.suelto*` que quedan sin uso.

- [ ] **Step 4: Correr.** `pytest tests/test_inicio.py -v` → PASS (incluido el lento, con el tope de 14 consultas intacto).

- [ ] **Step 5: Commit.**

```bash
git add core/inicio.py core/templates/core/inicio.html core/static/core/backlab.css tests/test_inicio.py
git commit -m "feat(core): inicio con último mes facturado y accesos «Ir a»"
```

---

### Task 2: Rankings como fragmento en su propia ruta

**Files:**
- Modify: `core/inicio.py` (nueva `rankings_inicio`)
- Modify: `core/views.py` (nueva vista), `core/urls.py`
- Create: `core/templates/core/_rankings.html`
- Test: `tests/test_inicio.py`

**Interfaces:**
- Produces:
  - `@dataclass Puesto(codigo: str, descripcion: str, valor: Decimal | int, largo: int, aproximado: bool, negativo: bool)`, donde `largo` = `int(100 * abs(valor) / max(abs(v) del top))`.
  - `rankings_inicio() -> dict | None`: `None` si no hay renglones de facturas no históricas; si no `{"desde": date, "pedidos": [Puesto], "rentables": [Puesto], "menos": [Puesto], "url_pedidos": str, "url_analisis": str}`. Rango: primer `periodo` no histórico → fin del último mes. `pedidos` = `analisis_mas_pedidos(fs)[:5]` con `valor=cantidad`; `rentables` = con ganancia, orden desc, `[:5]`; `menos` = con ganancia, orden asc, `[:5]`. URLs = `reverse("metricas:rankings")` y `reverse("metricas:analisis")` + `?desde=aaaa-mm&hasta=aaaa-mm`.
  - Ruta `core:inicio_rankings` en `inicio/rankings` → vista `rankings(request)` que renderiza `core/_rankings.html` con `{"r": rankings_inicio()}`.
- Fragmento: un `<fieldset class="pestanas">` con tres `input type="radio" name="ranking"` (el primero `checked`) + `label`, y tres `<ol>` de puestos (código · descripción, barra `<span class="barra-r{% if p.negativo %} neg{% endif %}" style="width: {{ p.largo }}%">`, valor). Encabezado «desde {{ r.desde|date:"F Y"|lower }}» y «Ver todo» que apunta a `url_pedidos` en la primera pestaña y a `url_analisis` en las otras dos.

- [ ] **Step 1: Tests que fallan.**

```python
def test_rankings_vacio(admin_client, factura):
    factura(date(2025, 3, 1), "100", historica=True)
    r = admin_client.get(reverse("core:inicio_rankings"))
    assert "Todavía no hay análisis cargados" in r.content.decode() and "<html" not in r.content.decode()


def test_rankings_piden_login(client, db):
    assert client.get(reverse("core:inicio_rankings")).status_code == 302


@pytest.mark.lento
def test_rankings_iguales_a_metricas(admin_client, db_octubre):
    from metricas.calculos import analisis_mas_pedidos, filas
    fs = filas(date(2026, 10, 1), date(2026, 10, 31))
    r = rankings_inicio()
    assert r["desde"] == date(2026, 10, 1)
    assert [p.codigo for p in r["pedidos"]] == [a.codigo for a in analisis_mas_pedidos(fs)[:5]]
    gan = analisis_mas_pedidos(fs, "ganancia")
    assert [p.codigo for p in r["rentables"]] == [a.codigo for a in gan[:5]]
    con = sorted((a for a in gan if a.ganancia_total is not None), key=lambda a: a.ganancia_total)
    assert [p.codigo for p in r["menos"]] == [a.codigo for a in con[:5]]
    assert r["menos"][0].negativo and r["menos"][0].largo == 100  # el que más pierde define la escala
    assert all(0 <= p.largo <= 100 for k in ("pedidos", "rentables", "menos") for p in r[k])
    html = admin_client.get(reverse("core:inicio_rankings")).content.decode()
    assert "desde octubre 2026" in html
    assert ("≈" in html) == any(p.aproximado for k in ("rentables", "menos") for p in r[k])
    assert f'{reverse("metricas:rankings")}?desde=2026-10&amp;hasta=2026-10' in html
```

Y para el punto 3 de Review Focus, un test rápido con renglones sin costo: crear una factura no histórica con dos `Prestacion` de un código sin precio Turner ni costo (p. ej. `"9999"`), y asertar que `rankings_inicio()["pedidos"]` tiene ese código, `rentables == menos == []`, y que el fragmento dice «Ningún análisis con costo cargado» dos veces. Si `costos_turner` le asigna costo a cualquier código, usar `monkeypatch` sobre `metricas.calculos.costos_turner` para devolver costo `None`.

- [ ] **Step 2: Correr y ver que fallan.** `pytest tests/test_inicio.py -v -k rankings` → FAIL (`NoReverseMatch: inicio_rankings`).

- [ ] **Step 3: Implementar** `Puesto`, `rankings_inicio`, la vista, la ruta y `_rankings.html` según Interfaces. Reusar `_url_facturas`-style con `urlencode`.

- [ ] **Step 4: Correr.** `pytest tests/test_inicio.py tests/test_metricas.py -v` → PASS.

- [ ] **Step 5: Commit.**

```bash
git add core/inicio.py core/views.py core/urls.py core/templates/core/_rankings.html tests/test_inicio.py
git commit -m "feat(core): rankings de análisis del inicio en su propia ruta"
```

---

### Task 3: La caja en el Inicio, carga diferida, pestañas y celular

**Files:**
- Modify: `core/templates/core/inicio.html`
- Create: `core/static/core/inicio.js`
- Modify: `core/static/core/backlab.css`
- Modify: `.impeccable/surfaces/core-templates-core-inicio-html.md`
- Test: `tests/test_inicio.py`

**Interfaces:**
- Consumes: ruta `core:inicio_rankings` y el fragmento de Task 2.

- [ ] **Step 1: Test que falla.** En `test_inicio_accesos_y_diferencias` asertar `f'data-rankings="{reverse("core:inicio_rankings")}"' in html`, `"Calculando…" in html`, `"inicio.js" in html` y que sigue `"<canvas" not in html`. En `test_inicio_vacio` (sin facturas), asertar que la caja **no** está (`"data-rankings" not in html`).

- [ ] **Step 2: Correr.** `pytest tests/test_inicio.py -v -m "not lento"` → FAIL.

- [ ] **Step 3: Implementar.**
  - `inicio.html`: dentro de `{% if plata %}`, después de la hoja, `<section class="rankings" aria-labelledby="rankings-titulo" aria-busy="true" data-rankings="{% url 'core:inicio_rankings' %}"><h2 id="rankings-titulo">Análisis</h2><p class="nota">Calculando…</p></section>`; `{% block scripts %}<script src="{% static 'core/inicio.js' %}" defer></script>{% endblock %}`.
  - `inicio.js`: busca `[data-rankings]`, hace `fetch(url, {redirect: "error", headers: {"X-Requested-With": "fetch"}})`; si `ok`, reemplaza el contenido por el texto recibido y quita `aria-busy`; si falla (error de red, redirect, status ≠ 200), pone `<a href="/metricas/rankings/">Ver rankings en Métricas</a>` (usar `reverse` vía otro `data-` atributo, no hardcodear).
  - CSS: área nueva en la grilla: desktop `"cargar hoja" "cargar rankings"`, ≤860px `"hoja" "rankings" "cargar"`. La caja `.rankings` con el mismo blanco, borde y radio que `.hoja`. Pestañas: radios visualmente ocultos (`.oculto`), `label` como pastillas (`--gris` / la activa `--resalte-suave` + `--titulo`), `:focus-visible` en el label del radio enfocado, y `input:nth-of-type(n):checked ~ ol:nth-of-type(n)` para mostrar la lista. Filas: descripción con `text-overflow: ellipsis`, barra `--resalte` (pedidos), `--cobrado`, `.neg` en `--vencido`.
  - Superficie impeccable: THESIS → «La cifra y cuánto ya entró; qué análisis mueven el laboratorio; las cargas y los accesos a un toque». Sacar «Charts … left Inicio» de Decisions y anotar «rankings top 5 con barras CSS, cargados aparte; sin Chart.js».

- [ ] **Step 4: Correr.** `pytest -m "not lento"` y `pytest tests/test_inicio.py` → PASS.

- [ ] **Step 5: Verificar en el navegador** (skill `run`): `python manage.py runserver` con datos de octubre cargados, entrar como admin/admin. Chequear: la caja pasa de «Calculando…» a la lista; las tres pestañas cambian con clic y con flechas del teclado; «Ver todo» abre Métricas con el mismo rango; a 375 px el orden es hoja → rankings → cargar y no hay scroll horizontal; con la sesión cerrada en otra pestaña, recargar la caja muestra «Ver rankings en Métricas» y no el login.

- [ ] **Step 6: Commit.**

```bash
git add core/templates/core/inicio.html core/static/core/inicio.js core/static/core/backlab.css .impeccable/surfaces/core-templates-core-inicio-html.md tests/test_inicio.py
git commit -m "feat(core): caja de rankings en el inicio, cargada aparte con pestañas"
```
