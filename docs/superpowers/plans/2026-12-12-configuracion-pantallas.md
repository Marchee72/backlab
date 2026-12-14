# Configuración: pantallas con lo cargado, pastilla de filtros, cajón y cambios retroactivos — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Que cada configuración muestre lo ya cargado (con lo vigente hoy), filtre con la pastilla de la app, edite en el cajón lateral y pida confirmación antes de cambiar meses anteriores («desde hoy» o «corregir un error de carga»).

**Architecture:** Todo sigue siendo el admin de Django vestido como la app. Las listas del admin son las pantallas: columnas vigentes por anotación (`Subquery`), los filtros del admin redibujados como `.pastilla-filtros` con plantillas globales, edición en el cajón por `admin.js`. Los cambios retroactivos se detectan en un módulo puro (`precios/retroactivo.py`) y se frenan en la validación de formularios y formsets del admin hasta que llega la elección del usuario.

**Tech Stack:** Python 3.11, Django 5.2, django-simple-history, pytest + pytest-django; JS sin dependencias en `core/static/core/admin.js`; CSS en `core/static/core/admin.css` reusando `backlab.css`.

**Spec:** `docs/superpowers/specs/2026-12-12-configuracion-pantallas-design.md`

## Global Constraints

- Todo vive en Configuración (`/admin/`); nada en las demás pantallas de la app.
- Todo popup es el cajón lateral (`dialog.ventana` vía `abrirCajon` de `admin.js`); nunca `window.open` real, pestañas ni modales centrados.
- Filtros: una sola `.pastilla-filtros` con segmentos `.seg.seg-campo` (`activo` cuando no está en «Todos») y `.seg.seg-limpiar` al final solo con algún filtro activo. Sin columna `#changelist-filter`, chips ni botón «Filtrar». La búsqueda (`q`) es campo + «Buscar».
- Dinero con `core.templatetags.formatos.pesos` (`$ 1.234,56`, faltante `—`); fechas `dd/mm/aaaa`.
- «Hoy» es `timezone.localdate()`.
- Sin colores nuevos ni sombras; transiciones solo dentro de `@media (prefers-reduced-motion: no-preference)`.
- Textos en español rioplatense (`es-ar`).
- No commitear `core/templates/base.html` (tiene el script local de impeccable live).
- Correr la suite con `.venv/Scripts/python -m pytest -q`.

## Review Focus

1. Guardar el padre (Obra social) sin tocar sus filas internas con fecha pasada no debe pedir confirmación: solo `changed_data` real cuenta (test en Task 6).
2. «Desde hoy» cuando ya existe un registro con `desde` = hoy para la misma clave: se actualiza ese, no falla la restricción única (test en Task 5).
3. Un error común de formulario junto con un cambio retroactivo: se muestran los dos; al corregir el error se vuelve a pedir la confirmación, sin guardar nada antes (test en Task 6).
4. Valores con `desde` futuro no aparecen como «hoy» en las tablas (test en Task 1).
5. Filtrar y después buscar (o al revés) conserva ambos: la `query_string` de cada opción de filtro ya lleva `q` (test en Task 2).

---

### Task 1: Lo vigente en las tablas y filtros por pantalla

**Files:**
- Modify: `precios/admin.py`, `cobranza/admin.py`, `pacientes/admin.py`
- Test: `tests/test_configuracion_listas.py` (nuevo)

**Interfaces:**
- Produces: `ObraSocialAdmin.get_queryset` anota `nbu_hoy: str`, `ub_hoy: Decimal|None`, `ub_desde: date|None`; `RelacionTurnerAdmin.get_queryset` anota `propio_hoy_a: bool` y `costo_hoy: Decimal|None`; `precios.admin.PropioHoyFilter(SimpleListFilter)` con `parameter_name = "propio_hoy"`, opciones `("1", "Sí"), ("0", "No")`.

- [ ] **Step 1: Tests que fallan**

```python
# tests/test_configuracion_listas.py
from datetime import date, timedelta
from decimal import Decimal
from django.urls import reverse
from django.utils import timezone
from precios.models import ValorUB, VersionNBU, VersionNBUObraSocial, CostoDerivacion
from tests.conftest import marcar_propio

def lista(cliente, ruta, **params):
    r = cliente.get(reverse(ruta), params)
    assert r.status_code == 200
    return r.content.decode()

def test_obras_sociales_muestran_lo_vigente_hoy(admin_client, os_prueba):
    hoy = timezone.localdate()
    ValorUB.objects.create(obra_social=os_prueba, valor=Decimal("1250"), desde=date(2026, 11, 1))
    ValorUB.objects.create(obra_social=os_prueba, valor=Decimal("9999"), desde=hoy + timedelta(days=30))
    VersionNBUObraSocial.objects.create(obra_social=os_prueba, version=VersionNBU.objects.create(nombre="NUEVA"), desde=date(2026, 1, 1))
    html = lista(admin_client, "admin:precios_obrasocial_changelist", q="T1")
    assert "$ 1.250,00" in html and "01/11/2026" in html and "NUEVA" in html
    assert "9.999" not in html

def test_obra_social_sin_vigencias_cae_a_la_inicial_y_sin_valor(admin_client, os_prueba):
    html = lista(admin_client, "admin:precios_obrasocial_changelist", q="T1")
    assert "TEST" in html and "—" in html

def test_obras_sociales_no_filtran_por_version_inicial(admin_client, db):
    assert "version_nbu__id__exact" not in lista(admin_client, "admin:precios_obrasocial_changelist")

def test_analisis_propio_hoy_y_costo_manual(admin_client, db):
    r = marcar_propio("0475")
    CostoDerivacion.objects.create(relacion=r, importe=Decimal("830"), desde=date(2026, 1, 1))
    assert "$ 830,00" in lista(admin_client, "admin:precios_relacionturner_changelist", q="0475")
    assert "0475" in lista(admin_client, "admin:precios_relacionturner_changelist", propio_hoy="1")
    assert "0475" not in lista(admin_client, "admin:precios_relacionturner_changelist", propio_hoy="0")

def test_correcciones_filtran_por_fecha_sin_navegacion_por_fecha(admin_client, db):
    html = lista(admin_client, "admin:cobranza_movimiento_changelist")
    assert "fecha__gte" in html and 'class="xfull"' not in html  # sin date_hierarchy
```

- [ ] **Step 2:** `.venv/Scripts/python -m pytest tests/test_configuracion_listas.py -q` → FAIL.

- [ ] **Step 3: Implementar**
  - `ObraSocialAdmin`: `list_display = ('codigo', 'nombre', 'grupo', 'nbu_hoy', 'ub_hoy', 'ub_desde', 'activa')`; `list_filter = ('grupo', 'activa')`. Anotaciones con `Subquery(... .filter(obra_social=OuterRef('pk'), desde__lte=hoy).order_by('-desde').values(campo)[:1])`; `nbu_hoy = Coalesce(Subquery(versión vigente .values('version__nombre')), F('version_nbu__nombre'))`. Columnas con `@admin.display(description=..., ordering=<anotación>)`: «Versión NBU hoy», «Valor U.B. hoy» (`pesos(obj.ub_hoy)`), «Desde» (`date:d/m/Y` o `—`).
  - `RelacionTurnerAdmin`: `propio_hoy` usa la anotación `propio_hoy_a = Coalesce(Subquery(TipoAnalisis vigente .values('propio')), Value(False))` en lugar de consultar por fila; nueva columna «Costo manual hoy» (`costo_hoy`, `pesos`); `list_display = ('codigo_factura', 'propio_hoy', 'codigo_turner', 'componentes', 'costo_manual_hoy', 'nota')`; `list_filter = (PropioHoyFilter,)`.
  - `ExcepcionUBAdmin`: `list_filter = ('obra_social',)`.
  - `MovimientoAdmin`, `PresentacionAdmin`, `DerivacionAdmin`: quitar `date_hierarchy`, agregar `"fecha"` al principio de `list_filter`.

- [ ] **Step 4:** mismo comando → PASS; después `.venv/Scripts/python -m pytest -q` → todo PASS.
- [ ] **Step 5:** `git commit -m "feat(configuracion): lo vigente hoy en las tablas y filtros por pantalla"` (solo los archivos de la tarea).

---

### Task 2: Pastilla de filtros, barra y estados vacíos en todas las listas

**Files:**
- Create: `core/templates/admin/change_list.html`, `core/templates/admin/filter.html`
- Modify: `core/static/core/admin.css`, `core/static/core/admin.js`, `core/admin.py`
- Test: `tests/test_configuracion_listas.py`

**Interfaces:**
- Produces: en cada lista, `<div class="pastilla-filtros">` dentro de `#toolbar` (después del formulario de búsqueda); cada filtro es `<label class="seg seg-campo[ activo]">{título} <select data-ir>` con `<option value="{query_string}">`; `Limpiar` es `<a class="seg seg-limpiar" href="{cl.clear_all_filters_qs}">`.

- [ ] **Step 1: Tests que fallan**

```python
def test_filtros_en_pastilla_sin_columna_lateral(admin_client, db):
    html = lista(admin_client, "admin:precios_obrasocial_changelist")
    assert 'class="pastilla-filtros"' in html and 'id="changelist-filter"' not in html
    assert "seg-limpiar" not in html and "data-ir" in html

def test_limpiar_solo_con_un_filtro_activo_y_conserva_la_busqueda(admin_client, db):
    html = lista(admin_client, "admin:precios_obrasocial_changelist", activa__exact="1", q="PART")
    assert "seg-limpiar" in html and "seg seg-campo activo" in html
    assert "q=PART" in html  # las opciones de los demás filtros llevan la búsqueda

def test_sin_acciones_masivas(admin_client, db):
    html = lista(admin_client, "admin:precios_valorub_changelist")
    assert 'name="action"' not in html and "action-checkbox" not in html

def test_vacios(admin_client, db):
    assert "Todavía no hay nada cargado" in lista(admin_client, "admin:pacientes_derivacion_changelist")
    html = lista(admin_client, "admin:precios_obrasocial_changelist", q="zzzz-no-existe")
    assert "No hay resultados con estos filtros" in html
```

- [ ] **Step 2:** correr → FAIL.
- [ ] **Step 3: Implementar**
  - `change_list.html` extiende `admin/change_list.html`: `{% block filters %}{% endblock %}`; `{% block search %}` = búsqueda + (si `cl.has_filters`) la pastilla con `{% for spec in cl.filter_specs %}{% admin_list_filter cl spec %}{% endfor %}` y Limpiar si `cl.has_active_filters`; `{% block result_list %}`: con `cl.result_count == 0`, `<p class="nota">` con «No hay resultados con estos filtros.» + Limpiar (si hay filtro o `cl.query`) o «Todavía no hay nada cargado.»; si no, `block.super`. Sin barra (`#toolbar`) cuando no hay ni búsqueda ni filtros.
  - `filter.html`: un `<label>` segmento como arriba; `activo` = `not choices.0.selected`.
  - `admin.js`: `change` en `select[data-ir]` → `location.search = valor` (la `query_string` ya empieza con `?`: usar `location.href = valor`).
  - `admin.css`: `#toolbar` como `.filtros` (franja `tibio`, al ras de la tabla), búsqueda y pastilla en una fila que envuelve; en `admin.css` aplicar las reglas `.filtros .pastilla-filtros` también bajo `#toolbar` (selector agrupado, no copiar valores).
  - `core/admin.py`: `admin.site.disable_action("delete_selected")`.
- [ ] **Step 4:** correr el archivo y la suite → PASS.
- [ ] **Step 5:** commit `feat(configuracion): filtros en pastilla y vacíos en las listas`.

---

### Task 3: Editar y borrar en el cajón

**Files:**
- Create: `core/templates/admin/submit_line.html`
- Modify: `core/static/core/admin.js`
- Test: `tests/test_configuracion.py`

**Interfaces:**
- Consumes: `abrirCajon(url, nombre)` de `admin.js`.
- Produces: los nombres de cajón `"nuevo"` y `"editar"` recargan la pantalla al guardar, cambiar o borrar.

- [ ] **Step 1: Test que falla**

```python
def test_el_cajon_de_edicion_permite_borrar(admin_client, os_prueba):
    html = ver(admin_client, reverse("admin:precios_obrasocial_change", args=[os_prueba.pk]) + "?_popup=1")
    assert reverse("admin:precios_obrasocial_delete", args=[os_prueba.pk]) + "?_popup=1" in html
```

- [ ] **Step 2:** correr → FAIL.
- [ ] **Step 3: Implementar**
  - `submit_line.html` extiende el del admin y, con `is_popup and change and has_delete_permission`, agrega el enlace de borrar (`deletelink`, a la derecha del pie) a la URL de borrado con `?_popup=1`.
  - `admin.js`: clic en una fila de `#result_list tbody` (fuera de `input`, `select`, `button`) o en su enlace → `abrirCajon(enlace + "?_popup=1", "editar")`, salvo ctrl/cmd/shift o dentro de un marco; `cursor: pointer` en las filas (en `admin.css`). Envolver `dismissChangeRelatedObjectPopup` y `dismissDeleteRelatedObjectPopup` como hoy `dismissAddRelatedObjectPopup`: si `win.name` es `"nuevo"` o `"editar"`, `location.reload()`; si no, la de Django (puede no existir en la lista: chequear).
- [ ] **Step 4:** correr → PASS. A mano (`runserver`, usuario admin/admin): en Obras sociales, clic en una fila abre el cajón; guardar recarga la tabla; borrar desde el cajón también.
- [ ] **Step 5:** commit `feat(configuracion): editar y borrar en el cajón`.

---

### Task 4: Portada — «Ver», Correcciones y Configuración del laboratorio

**Files:**
- Modify: `core/templates/admin/index.html` (ya tiene «Ver» sin commitear), `core/static/core/admin.js` (ya excluye `.ver`)
- Test: `tests/test_configuracion.py` (ya tiene el assert de «Ver»)

- [ ] **Step 1: Tests que fallan**

```python
def test_portada_agrupa_correcciones(admin_client, db):
    html = ver(admin_client, reverse("admin:index"))
    assert html.count(">Correcciones</h2>") == 1
    for ruta in ("cobranza_movimiento", "pacientes_presentacion", "pacientes_pacientepresentado", "pacientes_derivacion"):
        assert reverse(f"admin:{ruta}_changelist") in html.split(">Correcciones</h2>")[1]

def test_configuracion_del_laboratorio_abre_su_cajon(admin_client, db):
    from core.models import ConfiguracionLaboratorio
    ConfiguracionLaboratorio.objects.get_or_create(pk=1)
    html = ver(admin_client, reverse("admin:index"))
    assert f'class="accion" href="{reverse("admin:core_configuracionlaboratorio_change", args=[1])}"' in html
```

(El assert de «Ver» de `test_indice_con_el_encabezado_y_los_estilos_de_la_app` se ajusta: todas las configuraciones menos Configuración del laboratorio.)

- [ ] **Step 2:** correr → FAIL.
- [ ] **Step 3: Implementar** en `index.html`: secciones de apps salvo `cobranza` y `pacientes`; después una sección «Correcciones» con los modelos de esas dos. Para `m.object_name == "ConfiguracionLaboratorio"`: sin «Ver»; con `m.add_url`, «Agregar»; sin él, «Editar» (`class="accion"`) a su cambio de pk 1 (el cajón lo abre el manejador existente de `.ajustes a.accion`).
- [ ] **Step 4:** correr → PASS.
- [ ] **Step 5:** commit `feat(configuracion): portada con Ver, Correcciones y el laboratorio en el cajón` (incluye los cambios previos de «Ver»; no `base.html`).

---

### Task 5: Detección de cambios retroactivos (módulo puro)

**Files:**
- Create: `precios/retroactivo.py`
- Test: `tests/test_retroactivo.py`

**Interfaces:**
- Produces:
  - `FECHADOS: dict[type[Model], tuple[tuple[str, ...], tuple[str, ...]]]` = `{ValorUB: (("obra_social",), ("valor",)), VersionNBUObraSocial: (("obra_social",), ("version",)), ExcepcionUB: (("obra_social", "codigo_nbu"), ("ub", "precio_fijo")), TipoAnalisis: (("relacion",), ("propio",)), CostoDerivacion: (("relacion",), ("importe",))}` (clave, campos de valor; `nota` no cuenta).
  - `SIN_FECHA: dict[type[Model], tuple[str, ...]]` = `{PracticaNBU: ("ub",), ObraSocial: ("version_nbu",), VersionNBU: ("base",), RelacionTurner: ("codigo_turner", "componentes"), ItemTurner: ("precio",)}`.
  - `@dataclass(frozen=True) Cambio: texto: str; permite_desde_hoy: bool`.
  - `cambio_de_form(form, hoy: date, borrar: bool = False) -> Cambio | None` — `form` es un `ModelForm` válido (o marcado para borrar); los valores viejos se leen de la base (`type(obj)._default_manager.get(pk=...)`), los cambios de `form.changed_data`.
  - `aviso_borrar(obj, hoy: date) -> Cambio | None`.
  - `guardar_desde_hoy(obj, hoy: date) -> Model` — no toca el registro viejo; crea uno con la misma clave, los valores de `obj` y `desde=hoy`, o actualiza el que ya tiene `desde=hoy` para esa clave.

Reglas (de la spec): fechado editado con `desde` viejo < hoy y campos de valor cambiados → si es el vigente hoy de su clave, `permite_desde_hoy=True`, si fue reemplazado, `False`; `desde` cambiado con fecha vieja o nueva < hoy → `False`; alta con `desde` < hoy → `False` («Cambia los números desde {mm/aaaa}»); borrado con `desde` < hoy → `False`; `desde` ≥ hoy → `None`. Sin fecha: algún campo de `SIN_FECHA` en `changed_data`, o borrado → `False` («Esto cambia también los meses anteriores»). Altas sin fecha → `None`. Texto de un cambio de valor: `"{verbose_name del modelo, capitalizado} de {clave}: {viejo} → {nuevo} (vigente desde dd/mm/aaaa)"`, montos con `pesos`.

- [ ] **Step 1: Tests que fallan** (formularios con `modelform_factory(Modelo, fields=...)`, `hoy = date(2026, 12, 12)`):

```python
def test_editar_el_vigente_permite_desde_hoy(os_prueba): # ValorUB desde 01/11/2026 de 1250 a 1400
    c = cambio_de_form(form, HOY)
    assert c.permite_desde_hoy and "$ 1.250,00 → $ 1.400,00" in c.texto and "01/11/2026" in c.texto

def test_editar_uno_reemplazado_solo_corrige(os_prueba): ...  # hay otro desde 01/12 → permite_desde_hoy False
def test_cambiar_la_fecha_es_correccion(os_prueba): ...        # desde 01/11 → 05/11 → permite False
def test_alta_con_fecha_pasada_avisa(os_prueba): ...           # texto contiene "11/2026"
def test_fecha_hoy_o_futura_no_pregunta(os_prueba): ...        # None
def test_solo_la_nota_no_pregunta(os_prueba): ...              # CostoDerivacion cambia nota → None
def test_sin_fecha_avisa(db): ...                              # PracticaNBU ub cambia → "meses anteriores"
def test_alta_sin_fecha_no_pregunta(db): ...                   # ObraSocial nueva → None

def test_guardar_desde_hoy_deja_el_viejo_y_crea_uno(os_prueba):
    v = ValorUB.objects.create(obra_social=os_prueba, valor=Decimal("1250"), desde=date(2026, 11, 1))
    v.valor = Decimal("1400")
    nuevo = guardar_desde_hoy(v, HOY)
    assert ValorUB.objects.get(pk=v.pk).valor == Decimal("1250")
    assert (nuevo.valor, nuevo.desde) == (Decimal("1400"), HOY)
    assert precio_esperado(os_prueba, CODIGO, date(2026, 11, 20)) == ub * Decimal("1250")  # el pasado no cambia

def test_guardar_desde_hoy_con_uno_de_hoy_lo_actualiza(os_prueba):  # Review Focus 2
    ...  # ya existe ValorUB desde HOY → no IntegrityError, queda uno solo de hoy con el valor nuevo
```

- [ ] **Step 2:** `.venv/Scripts/python -m pytest tests/test_retroactivo.py -q` → FAIL.
- [ ] **Step 3:** implementar `precios/retroactivo.py` con las firmas de arriba.
- [ ] **Step 4:** correr → PASS.
- [ ] **Step 5:** commit `feat(precios): detectar cambios que tocan meses anteriores`.

---

### Task 6: Confirmación en el cajón y guardado «desde hoy» / «corregir»

**Files:**
- Create: `precios/admin_retroactivo.py`, `core/templates/admin/change_form.html`, `core/templates/admin/delete_confirmation.html`
- Modify: `precios/admin.py`, `core/static/core/admin.js`, `core/static/core/admin.css`
- Test: `tests/test_retroactivo_admin.py`

**Interfaces:**
- Consumes: todo lo de Task 5.
- Produces:
  - Campo POST `_retro` ∈ `{"desde_hoy", "corregir"}`; sin él, un cambio retroactivo no se guarda.
  - `ConfirmaRetroactivoMixin` (para `ModelAdmin`): `get_form` y `get_formsets_with_inlines` dejan `request` en la clase de form/formset generada (`_request`); `render_change_form` agrega al contexto `cambios_retro: list[Cambio]` y `permite_desde_hoy: bool` (alguno lo permite), y saca de `errors` los de código `"retroactivo"`; `save_model` y `save_formset` aplican `guardar_desde_hoy` a los que lo permiten cuando `_retro == "desde_hoy"` y `obj.save()` al resto, con `obj._change_reason = "desde hoy"` o `"corrección"`; `render_delete_form` agrega `aviso_retro: Cambio | None`.
  - `InlineRetroactivo(admin.TabularInline)`: `formset` con `clean()` que revisa también las filas marcadas para borrar.
  - El form y el formset, sin `_retro` y con `Cambio`, agregan el cambio a `request.cambios_retro` y levantan `ValidationError("Pide confirmación abajo.", code="retroactivo")`.
- Usan el mixin: `ObraSocialAdmin`, `ValorUBAdmin`, `ExcepcionUBAdmin`, `RelacionTurnerAdmin`, `PracticaNBUAdmin`, `VersionNBUAdmin`, `ItemTurnerAdmin`; usan `InlineRetroactivo`: `VersionNBUObraSocialInline`, `ValorUBInline`, `TipoAnalisisInline`, `CostoDerivacionInline`.

- [ ] **Step 1: Tests que fallan** (`admin_client.post` al cambio de `ValorUB` y al de `ObraSocial` con sus filas internas; armar los datos del formset con un helper que lea los campos del GET):

```python
def test_sin_confirmar_no_guarda_y_muestra_el_panel(...):
    r = post(valor=1400)  # ValorUB desde 01/11
    assert r.status_code == 200 and "Antes de guardar" in r.content.decode() and 'value="desde_hoy"' in r.content.decode()
    assert ValorUB.objects.get(pk=v.pk).valor == Decimal("1250")

def test_desde_hoy_crea_uno_nuevo(...):        # _retro=desde_hoy → 302, viejo 1250, nuevo 1400 desde hoy, historial "desde hoy"
def test_corregir_pisa_el_valor(...):          # _retro=corregir → 302, mismo pk con 1400, historial "corrección"
def test_lo_mismo_desde_la_fila_de_obra_social(...)   # inline valores-0-valor
def test_guardar_obra_social_sin_tocar_filas_no_pregunta(...)  # Review Focus 1: cambia solo el nombre → 302 directo
def test_reemplazado_no_ofrece_desde_hoy(...)  # panel sin value="desde_hoy", con _retro hidden "corregir"
def test_error_comun_y_retroactivo_juntos(...)  # Review Focus 3: nombre vacío + valor cambiado → 200, panel y error; nada guardado
def test_practica_nbu_pide_confirmacion(...)   # cambiar ub → panel "meses anteriores"
def test_borrar_con_fecha_pasada_avisa(...)    # GET delete de ValorUB pasado → texto del aviso
```

- [ ] **Step 2:** `.venv/Scripts/python -m pytest tests/test_retroactivo_admin.py -q` → FAIL.
- [ ] **Step 3: Implementar**
  - `change_form.html` extiende el del admin; en `{% block submit_buttons_bottom %}`, con `cambios_retro`: panel `.aviso` titulado «Antes de guardar», un `<li>` por `cambio.texto`; con `permite_desde_hoy`, radios `name="_retro"`: «Vale desde hoy, {hoy dd/mm/aaaa}. Los meses anteriores siguen con el valor anterior.» (marcada, `value="desde_hoy"`) y «Corregir un error de carga. Cambia también los meses anteriores.» (`value="corregir"`); sin él, `<input type="hidden" name="_retro" value="corregir">`; pie con «Confirmar» (`.boton`, `name="_save"`, a la izquierda) y «Volver» (`button type="button" data-volver`, a la derecha). Sin `cambios_retro`, `block.super`.
  - `admin.js`: `[data-volver]` quita el panel (y con él `_retro`) y devuelve el pie normal.
  - `delete_confirmation.html`: con `aviso_retro`, `<p class="aviso">{{ aviso_retro.texto }}</p>` arriba del botón.
  - `admin.css`: panel dentro del cajón sin caja anidada (Drawer-Form Rule): `1px solid var(--tibio-borde)` arriba, fondo `tibio`, radios como `.campos`.
- [ ] **Step 4:** correr el archivo y la suite → PASS.
- [ ] **Step 5:** commit `feat(configuracion): confirmar cambios retroactivos, desde hoy o corrección`.

---

### Task 7: Verificación en el navegador y DESIGN.md

**Files:**
- Modify: `DESIGN.md` (sección Components, renglón «Configuración») y `.impeccable/design-full.md` si repite ese renglón

- [ ] **Step 1:** `runserver` con usuario admin/admin. En escritorio (1440 px) y teléfono (390 px), recorrer: portada (Ver, Agregar, Correcciones, laboratorio); Obras sociales (columnas vigentes, pastilla, búsqueda + filtro, Limpiar, vacío); clic en fila → cajón; cambiar el valor U.B. vigente de PARTICULAR → panel → «Vale desde hoy» → la tabla muestra el nuevo y la fila interna conserva el viejo; repetir con «Corregir»; borrar un valor pasado desde el cajón → aviso.
- [ ] **Step 2:** `"C:/Users/march/.claude/plugins/cache/impeccable/impeccable/4.9.1/skills/impeccable/scripts/impeccable" detect --json core/templates/admin core/static/core/admin.css core/static/core/admin.js` → sin hallazgos nuevos (corregir los que aparezcan).
- [ ] **Step 3:** actualizar el renglón «Configuración» de `DESIGN.md`: las listas son las pantallas, filtros en la pastilla, fila → cajón de edición, confirmación de cambios retroactivos dentro del cajón.
- [ ] **Step 4:** `.venv/Scripts/python -m pytest -q` → todo PASS.
- [ ] **Step 5:** commit `docs(design): Configuración con listas, pastilla y confirmación retroactiva`.
