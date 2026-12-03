# Backoffice del laboratorio — Plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Aplicación web Django que reemplaza los Excel del laboratorio: lee facturas `.TXT`, recibos y nomencladores PDF del CTB/Turner, calcula el precio esperado de cada prestación, sigue la cobranza, cruza pacientes y derivaciones, y muestra las métricas de margen.

**Architecture:** Un proyecto Django (`backlab`) con apps por responsabilidad: `core` (login, base, archivos subidos, utilidades), `precios` (NBU, obras sociales, valores U.B., excepciones, Turner), `cobranza` (facturas, prestaciones, recibos, movimientos), `control` (diferencias), `pacientes` (presentados y derivaciones), `metricas` (cálculos y pantallas). Los lectores de archivos son funciones puras (bytes → dataclasses) sin base de datos; los servicios de carga los persisten en una transacción. La configuración se edita en el admin de Django con `django-simple-history`.

**Tech Stack:** Python 3.11, Django 5.2, PostgreSQL en producción (SQLite en desarrollo y tests vía `DATABASE_URL`), `dj-database-url`, `django-simple-history`, `pdfplumber`, `openpyxl`, `whitenoise`, `gunicorn`, `pytest` + `pytest-django`. Front: plantillas Django, CSS propio (`core/static/core/backlab.css`, mundo visual "Recetario") y Chart.js por CDN. Fuente: Public Sans (Google Fonts).

**Spec:** `docs/superpowers/specs/2026-12-03-backoffice-laboratorio-design.md` (leerla entera antes de empezar; las secciones se citan como §N).

**Convenciones de comandos:** Windows + Git Bash. El entorno virtual se crea en `.venv`; todos los comandos asumen `source .venv/Scripts/activate`. Archivos de prueba reales en `assets/` (no modificarlos).

## Global Constraints

- Interfaz en castellano; `LANGUAGE_CODE = "es-ar"`, `TIME_ZONE = "America/Argentina/Buenos_Aires"`, `USE_TZ = True`.
- Montos: `Decimal`, `DecimalField(max_digits=14, decimal_places=2)`. U.B.: `DecimalField(max_digits=10, decimal_places=4)` (existen 11,25 y 34,6875).
- Formato de moneda en pantalla: `$ 1.234,56`; negativos `-$ 1.234,56`. Fechas `dd/mm/aaaa`.
- Código de factura (4 dígitos) → NBU: `"66" + codigo` (`0475` → `660475`).
- Tolerancia de comparación de montos: ±$1 (`settings.BACKLAB_TOLERANCIA = Decimal("1.00")`).
- `settings.BACKLAB_DIAS_RECLAMO = 60`, `BACKLAB_DIAS_AVISO_RECLAMO = 15`, `BACKLAB_DIAS_FACTURA_VIEJA = 120`, `BACKLAB_IVA = Decimal("0.21")`.
- Toda vista requiere login (sin roles). Todo modelo de configuración de precios lleva `HistoricalRecords()`.
- Un archivo que no se puede leer se rechaza entero con mensaje claro; nunca se persiste a medias (`transaction.atomic`).
- Subir dos veces el mismo archivo no duplica nada.
- Identidad de factura = `(numero, profesional_codigo)`. Identidad de recibo = `(fecha, profesional_codigo)`.
- Ninguna diferencia detectada se borra sola: si deja de detectarse pasa a RESUELTA con nota automática.
- Toda clave de diferencia termina en `:` (ej. `TOTAL:{id}:`), y `cerrar_obsoletas` solo acepta prefijos que terminan en `:` (evita que `TOTAL:1` cierre `TOTAL:12`).
- Los datos de pacientes son sensibles: nunca se loguean ni se envían a servicios externos.
- **Mundo visual "Recetario"** (elegido por el usuario; brief y contrato de dirección en `.impeccable/surfaces/core-templates-core-inicio-html.md`, boceto `.impeccable/mocks/decision/assigned-r1.html`): membrete azul noche `#14243B` con logo y nombre configurables y menú con conteos; fondo `#FBFCFE`; tinta `#14243B`; renglones `#E4ECF4`/`#C9D6E3`; violeta de sello `#5B3FA8` solo para estado que cambió y fecha límite de reclamo; verde `#0F6E4E` cobrado; rojo `#B3261E` vencido/pérdida; azul de acción `#1E5BB8` solo en lo clickeable; Public Sans con `font-variant-numeric: tabular-nums`; jerarquía por escala (una cifra grande por bloque). Todas las pantallas usan estos tokens desde `backlab.css`; ninguna trae su propia paleta. Contraste AA. Toda tarea con UI lee `PRODUCT.md` y ese brief antes de maquetar.
- El producto se llama **backlab**. Nombre y logo del laboratorio son configurables (`core.ConfiguracionLaboratorio`, Task 1); nunca hard-codeados.
- Yaco y Cande lo usan también desde el celular: Inicio, Facturas, detalle de factura, Diferencias y Resumen de métricas se tienen que poder usar a 360 px de ancho sin scroll horizontal de página (las tablas anchas scrollean dentro de su contenedor). Contexto de producto: `PRODUCT.md`.

## Review Focus

1. **Archivo con formato inesperado** (un PDF subido como factura, un `.TXT` truncado, otro encoding): se rechaza con mensaje en castellano y no se guarda nada. → Task 7 `test_archivo_invalido_no_guarda_nada`, Task 10 `test_recibo_invalido_no_guarda_nada`.
2. **Factura de una obra social no dada de alta**: la vista previa avisa "obra social 99999 desconocida" y permite crearla con la versión NBU por defecto (2016); no explota. → Task 7 `test_obra_social_desconocida`.
3. **Prestación sin precio calculable** (código fuera del NBU, o fecha anterior al primer valor U.B.): se guarda con esperado vacío y genera diferencia `SIN_PRECIO`, no error. → Task 7 `test_prestacion_sin_precio`.
4. **Recibo que llega antes que su factura** (o remito mal escrito): el movimiento se guarda sin factura con diferencia `REMITO_SIN_FACTURA`; al cargar luego la factura se vincula y la diferencia pasa a RESUELTA. → Task 10 `test_recibo_antes_que_factura`.
5. **Reemplazar una factura que ya tiene pagos**: los movimientos y los estados de las diferencias que siguen vigentes se conservan. → Task 7 `test_reemplazo_conserva_movimientos_y_estados`.

---

## Estructura de archivos

```
requirements.txt
pytest.ini
manage.py
backlab/            settings.py, urls.py, wsgi.py
core/               models.py (ArchivoSubido), errores.py (ArchivoInvalido), views.py (inicio), templatetags/formatos.py (pesos),
                    exportar.py (xlsx), templates/base.html, templates/registration/login.html
precios/            models.py, admin.py, servicios.py (precio esperado), turner.py (costo),
                    lectores/nbu_pdf.py, lectores/turner_pdf.py,
                    management/commands/cargar_nbu.py, cargar_datos_iniciales.py,
                    views.py (carga Turner, presupuesto particulares), templates/precios/
cobranza/           models.py, lectores/factura_txt.py, lectores/recibo_pdf.py,
                    cargas.py (cargar_factura, cargar_recibos), estados.py (saldo/estado),
                    views.py, templates/cobranza/
                    management/commands/importar_excel_historico.py
control/            models.py (Diferencia), registro.py (registrar, cerrar_obsoletas), views.py, templates/control/
pacientes/          models.py, cruce.py, views.py, templates/pacientes/
metricas/           calculos.py, views.py, templates/metricas/
tests/              conftest.py, test_<app>_*.py
```

---

### Task 1: Proyecto base, login y formato de pesos

**Files:**
- Create: `requirements.txt`, `pytest.ini`, `manage.py`, `backlab/settings.py`, `backlab/urls.py`, `backlab/wsgi.py`, `core/` (app), `core/templatetags/formatos.py`, `core/static/core/backlab.css` (tokens del mundo Recetario como variables CSS, membrete, menú colapsable, tablas, sellos `.sello`, cifras `.cifra-grande`, contenedor `.tabla-scroll`), `core/templates/base.html`, `core/templates/registration/login.html`, `core/templates/core/inicio.html`, `.gitignore`
- Test: `tests/test_core.py`

**Interfaces:**
- Note: el Inicio de esta tarea es provisorio (título y nombre del laboratorio); el definitivo es Task 17b. `base.html` y `backlab.css` ya van en el mundo Recetario (membrete azul noche, menú) siguiendo Global Constraints.
- Produces: `core.ConfiguracionLaboratorio` (una sola fila, `ConfiguracionLaboratorio.actual()` la crea si no existe: `nombre: CharField default "Laboratorio"`, `logo: BinaryField null`, `logo_tipo: CharField` (`image/svg+xml`, `image/png`)) editable en el admin con un campo de archivo; el logo se guarda en la base (no depende de almacenamiento de archivos del hosting) y se sirve en `/logo` (vista `core:logo`, 404 si no hay) con `Content-Security-Policy: default-src 'none'; style-src 'unsafe-inline'` y `X-Content-Type-Options: nosniff` (un SVG subido puede traer scripts). Context processor `core.context.laboratorio` con `laboratorio.nombre` y si hay logo. `core.templatetags.formatos.pesos(valor: Decimal | None) -> str`; plantilla `base.html` (título "backlab · {nombre}", logo del laboratorio en la cabecera si existe, menú colapsable en pantallas angostas) con bloques `titulo` y `contenido` y menú (Inicio, Facturas, Recibos, Diferencias, Pacientes, Derivaciones, Métricas, Presupuesto, Configuración→`/admin/`); URL `inicio` en `/`; settings `BACKLAB_*` de Global Constraints.

- [ ] **Step 1:** `git init`; `.gitignore` con `.venv/`, `db.sqlite3`, `__pycache__/`, `staticfiles/`. `python -m venv .venv`. `requirements.txt`: `Django>=5.2,<5.3`, `dj-database-url`, `django-simple-history`, `pdfplumber`, `openpyxl`, `whitenoise`, `gunicorn`, `psycopg[binary]`, `pytest`, `pytest-django`. `pip install -r requirements.txt`. `django-admin startproject backlab .`; `python manage.py startapp core`.
- [ ] **Step 2: Tests que fallan** en `tests/test_core.py`:

```python
def test_login_requerido(client):
    r = client.get("/")
    assert r.status_code == 302 and "/accounts/login/" in r["Location"]

def test_inicio_logueado(admin_client):
    assert admin_client.get("/").status_code == 200

def test_logo_configurable(admin_client, db):
    assert admin_client.get("/logo").status_code == 404
    c = ConfiguracionLaboratorio.actual(); c.nombre = "Laboratorio MB"
    c.logo = b"<svg xmlns='http://www.w3.org/2000/svg'/>"; c.logo_tipo = "image/svg+xml"; c.save()
    r = admin_client.get("/logo")
    assert r.status_code == 200 and r["Content-Type"] == "image/svg+xml"
    assert "Laboratorio MB" in admin_client.get("/").content.decode()

@pytest.mark.parametrize("valor,esperado", [
    (Decimal("1234.56"), "$ 1.234,56"), (Decimal("-1234.5"), "-$ 1.234,50"),
    (Decimal("0"), "$ 0,00"), (None, "—"), (Decimal("3548350"), "$ 3.548.350,00"),
])
def test_pesos(valor, esperado):
    assert pesos(valor) == esperado
```

- [ ] **Step 3:** `pytest tests/test_core.py -v` → FAIL.
- [ ] **Step 4:** Settings: `DATABASES = {"default": dj_database_url.config(default="sqlite:///db.sqlite3")}`, `SECRET_KEY`/`DEBUG`/`ALLOWED_HOSTS` desde variables de entorno (defaults de desarrollo), `LOGIN_URL`, `LoginRequiredMiddleware` (Django 5.1+), `simple_history` en apps y su middleware, constantes `BACKLAB_*`. `pytest.ini`: `DJANGO_SETTINGS_MODULE = backlab.settings`, `testpaths = tests`. URLs: `admin/`, `accounts/` (`django.contrib.auth.urls`), `""` → inicio. `pesos` no depende del locale (formateo propio).
- [ ] **Step 5:** `pytest tests/test_core.py -v` → PASS.
- [ ] **Step 6:** `git add -A && git commit -m "feat: proyecto base con login y formato de pesos"`

---

### Task 2: Modelos de precios con historial

**Files:**
- Create: `precios/` (app), `precios/models.py`, `precios/admin.py`
- Test: `tests/test_precios_modelos.py`

**Interfaces:**
- Produces (todos con `history = HistoricalRecords()`):
  - `VersionNBU(nombre: CharField unique, base: FK self null)` — `"2012"`, `"2016"`, `"2023"`, `"2024"` (base `"2023"`).
  - `PracticaNBU(version FK, codigo: CharField(6), descripcion, ub: Decimal)` — `unique_together (version, codigo)`.
  - `ObraSocial(codigo: CharField unique` (como en la factura: `"1713"`, `"60000"`)`, nombre, grupo: CharField, version_nbu FK, regla_autorizacion: choices IGUAL|ULTIMOS6 default IGUAL, activa: bool)`.
  - `ValorUB(obra_social FK, valor: Decimal, desde: date)` — unique `(obra_social, desde)`.
  - `ExcepcionUB(obra_social FK, codigo_nbu: CharField(6), ub: Decimal null, precio_fijo: Decimal null, desde: date, nota)` — `CheckConstraint`: exactamente uno de `ub`/`precio_fijo` no nulo.
  - Admin con `SimpleHistoryAdmin` para los cinco; `PracticaNBU` editable inline en la versión con búsqueda por código/descripción.

- [ ] **Step 1: Tests que fallan:**

```python
def test_excepcion_requiere_ub_o_precio_fijo(db, os_prueba):
    with pytest.raises(IntegrityError):
        ExcepcionUB.objects.create(obra_social=os_prueba, codigo_nbu="660475", desde=date(2026,1,1))

def test_excepcion_no_admite_ambos(db, os_prueba): ...  # ub=5 y precio_fijo=100 → IntegrityError

def test_cambio_de_valor_queda_en_historial(db, os_prueba):
    v = ValorUB.objects.create(obra_social=os_prueba, valor=Decimal("1446"), desde=date(2026,1,1))
    v.valor = Decimal("1497"); v.save()
    assert [h.valor for h in v.history.all()] == [Decimal("1497"), Decimal("1446")]
```

(`os_prueba`: fixture en `tests/conftest.py` que crea versión `"TEST"` y obra social `"T1"`.)

- [ ] **Step 2:** `pytest tests/test_precios_modelos.py -v` → FAIL.
- [ ] **Step 3:** Modelos, migraciones (`makemigrations precios`), admin.
- [ ] **Step 4:** → PASS.
- [ ] **Step 5:** Commit `feat(precios): modelos de NBU, obras sociales, valores U.B. y excepciones con historial`.

---

### Task 3: Cálculo del precio esperado

**Files:**
- Create: `precios/servicios.py`
- Test: `tests/test_precios_servicios.py`

**Interfaces:**
- Consumes: modelos de Task 2.
- Produces:
  - `ub_de(os: ObraSocial, codigo_nbu: str, fecha: date) -> Decimal | None` — excepción con `ub` y mayor `desde <= fecha`; si no, `PracticaNBU` de `os.version_nbu`, y si no está, de su `base` (recursivo).
  - `valor_ub(os: ObraSocial, fecha: date) -> Decimal | None` — `ValorUB` con mayor `desde <= fecha`.
  - `precio_esperado(os: ObraSocial, codigo_nbu: str, fecha: date) -> Decimal | None` — si hay excepción vigente con `precio_fijo`, ese; si no `ub × valor` redondeado a 2 decimales (`ROUND_HALF_UP`); `None` si falta algún factor. La excepción vigente es la de mayor `desde <= fecha`, sea de `ub` o de `precio_fijo`.

- [ ] **Step 1: Tests que fallan** (datos propios del test, versión `"TEST"` con base `"TESTBASE"`):

```python
def test_precio_ub_por_valor(db, os_prueba):  # 660475 = 3 UB, valor 1446 → 4338.00
def test_valor_segun_fecha_de_prestacion(db, os_prueba):
    # valores 700 desde 2026-01-01 y 750 desde 2026-08-01; 660192 = 2 UB
    assert precio_esperado(os, "660192", date(2026,7,31)) == Decimal("1400.00")
    assert precio_esperado(os, "660192", date(2026,8,1)) == Decimal("1500.00")
def test_excepcion_ub_pisa_version(db, os_prueba):  # versión 3 UB, excepción 5 UB → 5 × valor
def test_excepcion_rige_desde_su_fecha(db, os_prueba):  # antes de `desde` usa la versión
def test_precio_fijo(db, os_prueba):  # excepción precio_fijo=48978.75 → 48978.75 sin importar valor
def test_busca_en_version_base(db, os_prueba):  # código solo en TESTBASE → lo encuentra
def test_sin_datos_devuelve_none(db, os_prueba):  # código inexistente → None; fecha previa al primer valor → None
def test_redondeo(db, os_prueba):  # 1,5 UB × 1414.41 = 2121.615 → Decimal("2121.62") (ROUND_HALF_UP)
```

Nota: la factura de Avalian trae colesterol total (1,5 U.B.) a `2121.61`; el CTB trunca o redondea distinto. Con la tolerancia de ±$1 no importa; el test solo fija ROUND_HALF_UP.

- [ ] **Step 2:** → FAIL. **Step 3:** implementar. **Step 4:** → PASS.
- [ ] **Step 5:** Commit `feat(precios): cálculo de precio esperado por obra social y fecha`.

---

### Task 4: Lector de NBU en PDF y comando de carga

**Files:**
- Create: `core/errores.py`, `precios/lectores/__init__.py`, `precios/lectores/nbu_pdf.py`, `precios/management/commands/cargar_nbu.py`
- Test: `tests/test_lector_nbu.py`

**Interfaces:**
- Produces:
  - `ArchivoInvalido(Exception)` en `core/errores.py` (lo reusan todos los lectores; el mensaje es el que ve el usuario).
  - `leer_nbu_pdf(contenido: bytes) -> dict[str, tuple[str, Decimal]]` — código de 6 dígitos → (descripción, U.B.).
  - Comando `cargar_nbu <nombre> <ruta_pdf> [--base <nombre>]`: crea/actualiza `VersionNBU` y reemplaza sus `PracticaNBU`.

Reglas de lectura (los tres PDF tienen formatos distintos):
- Renglón válido: empieza con `66\d{4}` o con `\d{4}` (este último → `"66" + código`, formato del 2023) y **termina** en un número con coma decimal (`6,0`, `17,50`, `1.234,00`). La U.B. es ese último número (en el 2023 la última columna es "nov-23").
- Renglones que terminan en `-` (sin valor) o sin número final se ignoran.
- Si un código aparece varias veces, vale la primera (la segunda parte del PDF repite códigos como descripciones).
- Descripción: el texto entre el código y las marcas finales (`U`, `N`, `(#)`, `PMO`, `PE`); si queda vacío, el renglón anterior.
- Si el PDF no tiene ningún renglón válido → `ArchivoInvalido("No se encontraron prácticas del NBU en el archivo")`.

- [ ] **Step 1: Tests que fallan** (leen los PDF reales; marcar `@pytest.mark.lento`):

```python
@pytest.mark.parametrize("archivo,minimo", [
    ("N.B.U.-_Version_2.012.pdf", 390), ("NBU-Version-2012-Act.-2016.pdf", 1260), ("NBU2012 ACT. 2023.pdf", 1390)])
def test_cantidad_de_practicas(archivo, minimo):
    assert len(leer_nbu_pdf(leer_asset(archivo))) >= minimo

@pytest.mark.parametrize("archivo,codigo,ub", [
    ("NBU-Version-2012-Act.-2016.pdf", "660475", Decimal("3")),
    ("NBU-Version-2012-Act.-2016.pdf", "660837", Decimal("9")),
    ("NBU-Version-2012-Act.-2016.pdf", "660865", Decimal("9")),
    ("NBU-Version-2012-Act.-2016.pdf", "668298", Decimal("11")),
    ("NBU2012 ACT. 2023.pdf", "660001", Decimal("6")),
    ("NBU2012 ACT. 2023.pdf", "660475", Decimal("5")),
    ("NBU2012 ACT. 2023.pdf", "660837", Decimal("1")),   # verificado: el PDF dice 1
    ("NBU2012 ACT. 2023.pdf", "660002", Decimal("1")),   # código de 4 dígitos en el PDF
    ("N.B.U.-_Version_2.012.pdf", "660481", Decimal("5")),
])
def test_valores_conocidos(archivo, codigo, ub):
    assert leer_nbu_pdf(leer_asset(archivo))[codigo][1] == ub

def test_pdf_sin_practicas():
    with pytest.raises(ArchivoInvalido):
        leer_nbu_pdf(leer_asset("Nomenclador_LaboratorioTurner.pdf"))
```

(`leer_asset(nombre) -> bytes` en `tests/conftest.py`.)

- [ ] **Step 2:** → FAIL. **Step 3:** implementar lector y comando. **Step 4:** → PASS.
- [ ] **Step 5:** Commit `feat(precios): lector de NBU en PDF y comando cargar_nbu`.

---

### Task 5: Lector de factura `.TXT`

**Files:**
- Create: `cobranza/` (app), `cobranza/lectores/__init__.py`, `cobranza/lectores/factura_txt.py`
- Test: `tests/test_lector_factura.py`

**Interfaces:**
- Consumes: `ArchivoInvalido`.
- Produces:

```python
@dataclass(frozen=True)
class RenglonFactura:
    fecha: date; orden: str; afiliado: str; codigo: str; descripcion: str; importe: Decimal

@dataclass(frozen=True)
class FacturaLeida:
    numero: str; periodo: date  # primer día del mes
    hoja: int; os_codigo: str; os_nombre: str
    profesional_codigo: str; profesional_nombre: str
    total: Decimal; cant_ordenes: int; cant_prestaciones: int
    a_cargo_afiliado: Decimal; a_cargo_mutual: Decimal
    renglones: list[RenglonFactura]

def leer_factura_txt(contenido: bytes) -> FacturaLeida
```

Reglas: encoding `latin-1`. Renglón = `^\d{3}\*` (el prefijo varía: `000`, `588`). Campos separados por `*`: fecha `dd/mm`, orden, afiliado, `CCCC-DESCRIPCION`; la descripción son los 16 caracteres después del guion (strip); el importe es el último token. Orden y afiliado: `strip()` sin tocar ceros. Año de la fecha: el del período, salvo que el mes del renglón sea mayor al del período (entonces año − 1). Período: renglón `OCTUBRE         2026` (meses en castellano mayúsculas, `SETIEMBRE` y `SEPTIEMBRE`). Montos del pie con coma de miles (`3,548,350.00`). Falta encabezado, período o pie → `ArchivoInvalido` con el dato que falta.

- [ ] **Step 1: Tests que fallan:**

```python
def test_avalian():
    f = leer_factura_txt(leer_asset("facturas/112901713.TXT"))
    assert (f.numero, f.os_codigo, f.os_nombre, f.periodo, f.hoja) == ("70621", "1713", "AVALIAN ON LINE GRAVADO", date(2026,10,1), 115)
    assert (f.profesional_codigo, f.profesional_nombre) == ("1129", "BERNAT YACO")
    assert (f.total, f.cant_ordenes, f.cant_prestaciones) == (Decimal("208625.45"), 2, 25)
    assert (f.a_cargo_afiliado, f.a_cargo_mutual) == (Decimal("0.00"), Decimal("208625.45"))
    assert f.renglones[0] == RenglonFactura(date(2026,10,27), "001043758526", "047522312 00", "0001", "ACTO BIOQUIMICO", Decimal("4243.23"))

def test_medife_prefijo_distinto():
    f = leer_factura_txt(leer_asset("facturas/112938400.TXT"))
    assert (f.numero, len(f.renglones), f.total) == ("70631", 11, Decimal("51130.30"))
    assert (f.renglones[0].orden, f.renglones[0].afiliado) == ("44912711", "306180021010")

def test_pami_fechas_de_meses_anteriores():
    f = leer_factura_txt(leer_asset("facturas/112960000.TXT"))
    assert (len(f.renglones), f.cant_ordenes, f.total) == (774, 124, Decimal("3548350.00"))
    assert any(r.fecha.month == 6 and r.fecha.year == 2026 for r in f.renglones)

@pytest.mark.parametrize("archivo", ["112901713","112905800","112913000","112920000","112938400","112952000","112960000","112988000"])
def test_suma_y_cantidades_cierran(archivo):
    f = leer_factura_txt(leer_asset(f"facturas/{archivo}.TXT"))
    assert sum(r.importe for r in f.renglones) == f.total
    assert len(f.renglones) == f.cant_prestaciones

def test_anio_anterior():  # TXT sintético período ENERO 2027 con renglón 28/12 → date(2026,12,28)
def test_archivo_invalido():
    with pytest.raises(ArchivoInvalido): leer_factura_txt(b"cualquier cosa")
```

- [ ] **Step 2:** → FAIL. **Step 3:** implementar. **Step 4:** → PASS.
- [ ] **Step 5:** Commit `feat(cobranza): lector de facturas TXT del CTB`.

---

### Task 6: Datos iniciales

**Files:**
- Create: `precios/management/commands/cargar_datos_iniciales.py`
- Modify: `tests/conftest.py` (fixture de sesión)
- Test: `tests/test_datos_iniciales.py`

**Interfaces:**
- Consumes: `cargar_nbu`, modelos de precios, `precio_esperado`, `leer_factura_txt`.
- Produces: comando idempotente `cargar_datos_iniciales [--assets <dir>]` (default `assets/`). Fixture de sesión en `tests/conftest.py`: override de `django_db_setup` que corre el comando una vez; todos los tests ven estos datos (los tests unitarios usan códigos propios, `T1`, `TEST`).

Contenido (spec §8):
- Versiones: `2012`, `2016`, `2023` desde los PDF; `2024` con base `2023` y sin prácticas propias.
- Obras sociales (`codigo`, `nombre`, `grupo`, versión, valores):

| codigo | nombre | grupo | versión | valores U.B. (desde) | regla autorización |
|---|---|---|---|---|---|
| 1713 | AVALIAN ON LINE GRAVADO | AVALIAN | 2023 | 1414.41 (2026-01-01) | IGUAL |
| 5800 | IAPOS (Rosario) | IAPOS | 2024 | 1326.00 (2026-01-01) | IGUAL |
| 13000 | OSPAC PMI ON LINE | OSPAC | 2016 | 1600.87 (2026-01-01) | ULTIMOS6 |
| 20000 | O.S.UNR ON LINE EXENTO | UNR | 2012 | 1412.00 (2026-01-01) | IGUAL |
| 38400 | MEDIFE ASOCIACION CIVIL | MEDIFE | 2016 | 1381.90 (2026-01-01) | IGUAL |
| 52000 | MUTUAL FEDERADA ON LINE | MUTUAL FEDERADA | 2016 | 1446.00 (2026-01-01) | IGUAL |
| 60000 | NRO.35849 PAMI ROSARIO | PAMI | 2016 | 700 (2026-01-01), 750 (2026-08-01) | IGUAL |
| 88000 | ASOC.MUTUAL SANCOR ON LI | SANCOR | 2023 | 1389.84 (2026-01-01) | IGUAL |
| PARTICULAR | PARTICULAR | PARTICULAR | 2016 | (ninguno: lo carga el laboratorio) | IGUAL |

- Excepciones (desde 2026-01-01): Avalian `660001` = 3 U.B. y `660837` = 9 U.B. ("verificado contra factura 70621"); UNR `668315` = 11.25 U.B. y `669913` = 34.6875 U.B. ("no existen en NBU 2012; tomado de factura 70597").

- [ ] **Step 1: Test que falla** — reproduce la tabla de verificación de §8:

```python
@pytest.mark.parametrize("archivo,cierran,total", [
    ("112901713", 25, 25), ("112905800", 20, 21), ("112913000", 34, 34), ("112920000", 12, 12),
    ("112938400", 11, 11), ("112952000", 25, 25), ("112988000", 17, 17), ("112960000", 502, 774)])
def test_verificacion_contra_facturas_de_octubre(db, archivo, cierran, total):
    f = leer_factura_txt(leer_asset(f"facturas/{archivo}.TXT"))
    os_ = ObraSocial.objects.get(codigo=f.os_codigo)
    ok = sum(1 for r in f.renglones
             if (p := precio_esperado(os_, "66" + r.codigo, r.fecha)) is not None and abs(p - r.importe) <= Decimal("1"))
    assert (ok, len(f.renglones)) == (cierran, total)

def test_es_idempotente(db):
    call_command("cargar_datos_iniciales")
    assert ObraSocial.objects.count() == 9 and ExcepcionUB.objects.count() == 4
```

- [ ] **Step 2:** → FAIL. **Step 3:** implementar. **Step 4:** → PASS.
- [ ] **Step 5:** Commit `feat(precios): datos iniciales verificados contra facturas de octubre`.

---

### Task 7: Carga de facturas y registro de diferencias

**Files:**
- Create: `core/models.py` (`ArchivoSubido`), `cobranza/models.py`, `cobranza/cargas.py`, `cobranza/views.py`, `cobranza/urls.py`, `cobranza/templates/cobranza/subir.html`, `cobranza/templates/cobranza/vista_previa_factura.html`, `control/` (app), `control/models.py`, `control/registro.py`
- Test: `tests/test_carga_factura.py`, `tests/test_control_registro.py`

**Interfaces:**
- Consumes: `leer_factura_txt`, `precio_esperado`, `ub_de`, `valor_ub`.
- Produces:
  - `core.ArchivoSubido(tipo: choices FACTURA|RECIBO|TURNER, nombre, contenido: BinaryField, subido_por FK user, subido: datetime auto)`.
  - `cobranza.Factura(numero, profesional_codigo, profesional_nombre, obra_social FK, periodo: date, hoja: int null, total, cant_ordenes: int null, cant_prestaciones: int null, a_cargo_afiliado, a_cargo_mutual, fecha_recepcion: date, archivo FK ArchivoSubido null, historica: bool=False, observaciones)` — unique `(numero, profesional_codigo)`.
  - `cobranza.Prestacion(factura FK cascade related_name="prestaciones", renglon: int, fecha, orden, afiliado, codigo: CharField(4), descripcion, importe, ub_esperada: Decimal null, importe_esperado: Decimal null)`; propiedad `codigo_nbu -> str`.
  - `control.Diferencia(clave: CharField unique, tipo: choices, descripcion, monto: Decimal null, estado: choices PENDIENTE|RECLAMADA|RESUELTA|DESCARTADA default PENDIENTE, nota, detectada: date, fecha_limite_reclamo: date null, factura FK null related_name="diferencias", prestacion FK null SET_NULL, recibo FK "cobranza.Recibo" null, paciente FK "pacientes.PacientePresentado" null, derivacion FK "pacientes.Derivacion" null)`. Tipos: `PRECIO, SIN_PRECIO, TOTAL_FACTURA, DUPLICADO, PORCENTAJE_RECIBO, REMITO_SIN_FACTURA, DEDUCCION, PACIENTE_NO_ENCONTRADO, DERIVACION_PRECIO, DERIVACION_SIN_PACIENTE`. (Los FK a `Recibo` y a `pacientes` se agregan en las tasks 10 y 14 con su migración.)
  - `control.registro.registrar(clave: str, tipo: str, descripcion: str, monto: Decimal | None, **refs) -> Diferencia` — `update_or_create` por `clave`; actualiza descripción/monto/refs; **no toca `estado` ni `nota`** si ya existía, salvo que estuviera RESUELTA automáticamente, que vuelve a PENDIENTE.
  - `control.registro.cerrar_obsoletas(prefijo: str, vigentes: set[str]) -> int` — las diferencias PENDIENTE/RECLAMADA cuya clave empieza con `prefijo` y no están en `vigentes` pasan a RESUELTA con nota `"Resuelta automáticamente: ya no se detecta"`.
  - `cobranza.cargas.vista_previa_factura(contenido: bytes) -> VistaPreviaFactura` (dataclass: `leida: FacturaLeida`, `obra_social: ObraSocial | None`, `existente: Factura | None`, `controles: list[str]` con los problemas de totales y conteos, `renglones_que_no_cierran: int`).
  - `cobranza.cargas.cargar_factura(archivo: ArchivoSubido, reemplazar: bool = False) -> Factura` — en `transaction.atomic`. Si existe `(numero, profesional)` y `reemplazar=False` → `FacturaExistente` (excepción). Al reemplazar, actualiza la `Factura` existente (mismo id, conserva movimientos) y recrea las prestaciones. Luego llama `recalcular_factura`.
  - `cobranza.cargas.recalcular_factura(factura: Factura) -> None` — completa `ub_esperada`/`importe_esperado` de cada prestación y registra diferencias con claves:
    - `PRECIO:{factura.id}:{renglon}` si `|importe − esperado| > tolerancia`; monto = `importe − esperado`; descripción exacta: `"{codigo} {descripcion}: facturado {pesos(importe)}, esperado {pesos(esperado)}. U.B. implícita {ub_implicita} (esperada {ub_esperada})"` con U.B. en formato `4,00` (`importe / valor_ub`, 2 decimales).
    - `SIN_PRECIO:{factura.id}:{renglon}` si esperado es `None`.
    - `TOTAL:{factura.id}:` si suma ≠ total, cantidad de renglones ≠ `cant_prestaciones` u órdenes distintas ≠ `cant_ordenes`.
    - `DUP:{factura.id}:{fecha}:{afiliado}:{codigo}` por cada grupo repetido; monto = importes repetidos.
    - `fecha_limite_reclamo = factura.fecha_recepcion + 60 días`. Cierra obsoletas con prefijos `PRECIO:{id}:`, `SIN_PRECIO:{id}:`, `TOTAL:{id}:`, `DUP:{id}:`.
  - Vistas: `cobranza:subir` (form con uno o varios archivos `.TXT`) → `cobranza:vista_previa` (por cada archivo: obra social, número, total, controles, renglones que no cierran, aviso de reemplazo; botón Confirmar) → `cobranza:confirmar` → redirige al detalle de la factura (Task 11; mientras tanto, a la lista). Obra social desconocida: la vista previa ofrece crearla (código y nombre del archivo, versión 2016, sin valores) antes de confirmar. `fecha_recepcion` = fecha de subida.

- [ ] **Step 1: Tests que fallan** (`tests/test_control_registro.py`):

```python
def test_registrar_conserva_estado(db):
    d = registrar("X:1", "PRECIO", "a", Decimal("10")); d.estado = "RECLAMADA"; d.save()
    d2 = registrar("X:1", "PRECIO", "b", Decimal("12"))
    assert (d2.id, d2.estado, d2.descripcion) == (d.id, "RECLAMADA", "b")

def test_cerrar_obsoletas(db):
    registrar("X:1", "PRECIO", "a", None); registrar("X:2", "PRECIO", "b", None)
    assert cerrar_obsoletas("X:", {"X:1"}) == 1
    assert Diferencia.objects.get(clave="X:2").estado == "RESUELTA"
```

- [ ] **Step 2: Tests que fallan** (`tests/test_carga_factura.py`; helper `subir(nombre) -> ArchivoSubido`):

```python
def test_carga_federada_sin_diferencias(db):
    f = cargar_factura(subir("facturas/112952000.TXT"))
    assert f.prestaciones.count() == 25 and not f.diferencias.exclude(estado="RESUELTA").exists()

def test_carga_iapos_marca_vdrl(db):
    f = cargar_factura(subir("facturas/112905800.TXT"))
    d = f.diferencias.get(tipo="PRECIO")
    assert d.prestacion.codigo == "0933" and "U.B. implícita 4,00 (esperada 2,00)" in d.descripcion

def test_pami_duplicado_cd4(db):
    f = cargar_factura(subir("facturas/112960000.TXT"))
    d = f.diferencias.get(tipo="DUPLICADO")
    assert d.monto == Decimal("17250.00") and "13463897" in d.clave
    assert f.diferencias.filter(tipo="PRECIO").count() == 264
    assert f.diferencias.filter(tipo="SIN_PRECIO").count() == 8

def test_no_duplica_al_subir_dos_veces(db):
    cargar_factura(subir("facturas/112952000.TXT"))
    with pytest.raises(FacturaExistente): cargar_factura(subir("facturas/112952000.TXT"))
    assert Factura.objects.count() == 1

def test_reemplazo_conserva_movimientos_y_estados(db):
    f = cargar_factura(subir("facturas/112905800.TXT"))
    Movimiento.objects.create(factura=f, tipo="PAGO", fecha=date(2026,11,30), importe=Decimal("170689.35"), remito="70615", profesional_codigo="1129")
    d = f.diferencias.get(tipo="PRECIO"); d.estado = "RECLAMADA"; d.save()
    f2 = cargar_factura(subir("facturas/112905800.TXT"), reemplazar=True)
    assert f2.id == f.id and f2.movimientos.count() == 1
    assert f2.diferencias.get(tipo="PRECIO").estado == "RECLAMADA"

def test_fecha_limite_reclamo(db):  # fecha_recepcion + 60 días
def test_archivo_invalido_no_guarda_nada(db):
    with pytest.raises(ArchivoInvalido): cargar_factura(subir_bytes(b"%PDF-1.4 ..."))
    assert Factura.objects.count() == 0 and Prestacion.objects.count() == 0
def test_obra_social_desconocida(db):  # TXT con OBRA SOCIAL: 99999 → vista_previa.obra_social is None; cargar_factura → ObraSocialDesconocida
def test_prestacion_sin_precio(db):  # TXT sintético de os T1 con código 9999 → importe_esperado None y diferencia SIN_PRECIO
def test_vista_previa_y_confirmar(admin_client):  # POST archivo → 200 con "70619"; POST confirmar → 302; Factura existe
```

(`Movimiento` es de Task 10: este test se escribe en Task 7 con `pytest.mark.skip(reason="Task 10")` y se activa en Task 10. Helpers en `tests/conftest.py`: `subir(nombre_asset) -> ArchivoSubido` y `subir_bytes(contenido, nombre="x.TXT") -> ArchivoSubido`.)

- [ ] **Step 3:** `pytest tests/test_control_registro.py tests/test_carga_factura.py -v` → FAIL.
- [ ] **Step 4:** Implementar modelos, migraciones, `registro.py`, `cargas.py`, vistas y plantillas.
- [ ] **Step 5:** → PASS (salvo el skip).
- [ ] **Step 6:** Commit `feat(cobranza): carga de facturas con controles de precio, totales y duplicados`.

---

### Task 8: Asistente de excepciones

**Files:**
- Modify: `cobranza/views.py`, `cobranza/urls.py`, `cobranza/templates/cobranza/factura_detalle.html` (sección "Renglones que no cierran"; si la plantilla aún no existe, crearla mínima y Task 11 la completa)
- Test: `tests/test_asistente_excepciones.py`

**Interfaces:**
- Consumes: `Diferencia` tipo `PRECIO`, `recalcular_factura`, `ExcepcionUB`.
- Produces:
  - `cobranza.cargas.crear_excepcion_desde_diferencia(diferencia: Diferencia, usuario) -> ExcepcionUB` — U.B. = `importe / valor_ub(os, fecha)` redondeada a 4 decimales; si la U.B. implícita tiene más de 4 decimales significativos, crea `precio_fijo = importe` en su lugar. `desde` = primer día del mes de la prestación más antigua con ese código en la factura. Nota: `"Creada desde factura {numero}"`. Luego `recalcular_factura` en **todas** las facturas de esa obra social con período ≥ `desde`.
  - `cobranza.cargas.marcar_error_ctb(diferencia: Diferencia, nota: str) -> None` — deja la diferencia PENDIENTE con nota "Error del CTB: …".
  - En el detalle de la factura, los renglones con diferencia `PRECIO` se agrupan por código: `código · descripción · cantidad · U.B. esperada · U.B. implícita · [Crear excepción] [Es error del CTB]`. Una acción por grupo aplica a todos los renglones del grupo.

- [ ] **Step 1: Tests que fallan:**

```python
def test_crear_excepcion_resuelve_grupo(db):
    f = cargar_factura(subir("facturas/112960000.TXT"))  # PAMI
    d = f.diferencias.filter(tipo="PRECIO", prestacion__codigo="0481").first()
    exc = crear_excepcion_desde_diferencia(d, usuario=None)
    assert exc.ub == Decimal("5.0000")
    assert not f.diferencias.filter(tipo="PRECIO", prestacion__codigo="0481").exclude(estado="RESUELTA").exists()

def test_ub_con_decimales_raros_usa_precio_fijo(db): ...  # importe que da UB periódica → precio_fijo
def test_marcar_error_ctb(db): ...  # estado PENDIENTE, nota empieza con "Error del CTB"
```

- [ ] **Step 2:** → FAIL. **Step 3:** implementar. **Step 4:** → PASS.
- [ ] **Step 5:** Commit `feat(cobranza): asistente para crear excepciones desde renglones que no cierran`.

---

### Task 9: Lector de recibos PDF

**Files:**
- Create: `cobranza/lectores/recibo_pdf.py`
- Test: `tests/test_lector_recibo.py`

**Interfaces:**
- Produces:

```python
@dataclass(frozen=True)
class RenglonRecibo:
    periodo: date; os_codigo: str; remito: str; concepto: str
    porcentaje: Decimal | None; liquidado: Decimal; retencion: Decimal

@dataclass(frozen=True)
class Deduccion:
    concepto: str; porcentaje: Decimal | None; importe: Decimal

@dataclass(frozen=True)
class ReciboLeido:
    numero: str; fecha: date; profesional_codigo: str; profesional_nombre: str
    renglones: list[RenglonRecibo]; deducciones: list[Deduccion]
    subtotal: Decimal; total_retenciones: Decimal; neto: Decimal

def leer_recibos_pdf(contenido: bytes) -> list[ReciboLeido]  # un PDF puede traer varios recibos
```

Reglas: `PAGO DE HONORARIOS dd/mm/aa`. Renglón: `MM/AA OOOOO RRRRRR CONCEPTO IMPORTE [RETENCION]` → `os_codigo` y `remito` sin ceros a la izquierda; `porcentaje` = número antes de `%` en el concepto, si hay. Deducciones: renglones entre `SUBTOTALES` y `TOTALES` con forma `[N.N]% CONCEPTO IMPORTE`. Números con coma de miles. Cada recibo empieza en un renglón `Recibos<numero>`.

- [ ] **Step 1: Tests que fallan:**

```python
def test_recibo_30_11():
    [r] = leer_recibos_pdf(leer_asset("recibos/RECIBOS301126-160.pdf"))
    assert (r.fecha, r.profesional_codigo, r.profesional_nombre) == (date(2026,11,30), "1129", "BERNAT YACO")
    assert r.renglones == [
        RenglonRecibo(date(2026,10,1), "5800", "70615", "ABONA 95%", Decimal("95"), Decimal("170689.35"), Decimal("0")),
        RenglonRecibo(date(2026,10,1), "60000", "70614", "ANT 97%", Decimal("97"), Decimal("3441899.50"), Decimal("0"))]
    assert (r.subtotal, r.total_retenciones, r.neto) == (Decimal("3612588.85"), Decimal("227755.31"), Decimal("3384833.54"))
    assert len(r.deducciones) == 8
    assert r.deducciones[0] == Deduccion("CUOTA SOCIETARIA", Decimal("4.5"), Decimal("162566.49"))
    assert sum(d.importe for d in r.deducciones) == r.total_retenciones

def test_pdf_que_no_es_recibo():
    with pytest.raises(ArchivoInvalido): leer_recibos_pdf(leer_asset("Nomenclador_LaboratorioTurner.pdf"))
```

- [ ] **Step 2:** → FAIL. **Step 3:** implementar. **Step 4:** → PASS.
- [ ] **Step 5:** Commit `feat(cobranza): lector de recibos de honorarios del CTB`.

---

### Task 10: Carga de recibos y movimientos

**Files:**
- Modify: `cobranza/models.py`, `cobranza/cargas.py`, `cobranza/views.py`, `cobranza/urls.py`, `control/models.py` (FK `recibo`)
- Create: `cobranza/templates/cobranza/vista_previa_recibo.html`
- Test: `tests/test_carga_recibo.py`

**Interfaces:**
- Consumes: `leer_recibos_pdf`, `registrar`, `cerrar_obsoletas`, `Factura`.
- Produces:
  - `Recibo(numero, fecha, profesional_codigo, profesional_nombre, subtotal, total_retenciones, neto, archivo FK null)` — unique `(fecha, profesional_codigo)`.
  - `DeduccionRecibo(recibo FK, concepto, porcentaje null, importe)`.
  - `Movimiento(factura FK null related_name="movimientos", remito: str, profesional_codigo, os_codigo: str blank, tipo: choices PAGO|REAJUSTE|DEBITO|AJUSTE, fecha, importe: Decimal, porcentaje: Decimal null, concepto, recibo FK null cascade, nota, creado_por FK null)`. `REAJUSTE` si el concepto contiene "REAJ"; si no, `PAGO`.
  - `cargar_recibos(archivo: ArchivoSubido, reemplazar: bool = False) -> list[Recibo]` — atómico; reemplazar borra y recrea los movimientos de ese recibo. Busca la factura por `(remito, profesional_codigo)`.
  - `vincular_movimientos_pendientes(factura: Factura) -> int` — llamada al final de `cargar_factura`: asigna movimientos sin factura con mismo remito y profesional.
  - Diferencias (claves):
    - `PCT:{movimiento.id}:` si hay porcentaje y `|liquidado − total × % / 100| > tolerancia`; monto = diferencia.
    - `REMITO:{movimiento.id}:` si no hay factura; se cierra sola al vincularse.
    - `DED:{recibo.id}:{i}` si la deducción tiene % y `|importe − subtotal × % / 100| > tolerancia`; `NETO:{recibo.id}:` si `subtotal − total_retenciones ≠ neto` o la suma de deducciones ≠ total_retenciones.
  - Vistas `cobranza:subir_recibo` → vista previa (renglones con factura encontrada o no, controles) → confirmar.

- [ ] **Step 1: Tests que fallan:**

```python
def test_recibo_paga_facturas_de_octubre(db):
    cargar_factura(subir("facturas/112905800.TXT")); cargar_factura(subir("facturas/112960000.TXT"))
    [r] = cargar_recibos(subir("recibos/RECIBOS301126-160.pdf"))
    iapos = Factura.objects.get(numero="70615")
    assert iapos.movimientos.get().importe == Decimal("170689.35")
    assert not Diferencia.objects.filter(tipo__in=["PORCENTAJE_RECIBO", "DEDUCCION", "REMITO_SIN_FACTURA"]).exists()

def test_recibo_antes_que_factura(db):
    cargar_recibos(subir("recibos/RECIBOS301126-160.pdf"))
    assert Diferencia.objects.filter(tipo="REMITO_SIN_FACTURA", estado="PENDIENTE").count() == 2
    cargar_factura(subir("facturas/112905800.TXT"))
    assert Movimiento.objects.get(remito="70615").factura.numero == "70615"
    assert Diferencia.objects.filter(tipo="REMITO_SIN_FACTURA", estado="PENDIENTE").count() == 1

def test_porcentaje_mal_liquidado(db):  # factura 70615 con total alterado a 180000 → diferencia PORCENTAJE_RECIBO
def test_recibo_no_se_duplica(db):  # segunda carga → ReciboExistente; Movimiento.count() == 2
def test_recibo_invalido_no_guarda_nada(db):  # bytes de un TXT → ArchivoInvalido; Recibo.count() == 0
```

Activar aquí el test saltado de Task 7.

- [ ] **Step 2:** → FAIL. **Step 3:** implementar. **Step 4:** `pytest -v` → todo PASS.
- [ ] **Step 5:** Commit `feat(cobranza): carga de recibos, movimientos y controles de porcentaje y retenciones`.

---

### Task 11: Facturas y cobranza

**Files:**
- Create: `cobranza/estados.py`, `cobranza/templates/cobranza/facturas.html`, `cobranza/templates/cobranza/factura_detalle.html`
- Modify: `cobranza/views.py`, `cobranza/urls.py`
- Test: `tests/test_cobranza.py`

**Interfaces:**
- Produces:
  - `estado_de(factura: Factura, hoy: date) -> EstadoFactura` (dataclass: `cobrado: Decimal` = PAGO + REAJUSTE + AJUSTE; `debitado: Decimal` = DEBITO; `saldo = total − cobrado − debitado`; `porcentaje_cobrado = cobrado / total`; `estado`: `NO_COBRADA` sin movimientos de cobro, `COBRADA` si saldo ≤ tolerancia, si no `PARCIAL`; `vieja: bool` = saldo > tolerancia y `hoy − último día del período > BACKLAB_DIAS_FACTURA_VIEJA`; `dias: int` desde el último día del período).
  - Vista `cobranza:facturas`: tabla período, obra social, número, total, cobrado, saldo, % cobrado, días, estado, observaciones; filtros por período (desde/hasta), obra social (grupo) y estado; las viejas resaltadas; totales al pie.
  - Vista `cobranza:factura` (detalle): encabezado, estado, movimientos, prestaciones con esperado y diferencia, asistente (Task 8), formulario de movimiento manual (tipo REAJUSTE|DEBITO|AJUSTE, fecha, importe, nota obligatoria), edición de `fecha_recepcion` y `observaciones` (al cambiar `fecha_recepcion` se recalculan las fechas límite de sus diferencias).

- [ ] **Step 1: Tests que fallan:**

```python
def test_estado_parcial_iapos(db):  # tras Task 10: cobrado 170689.35, saldo 8983.65, porcentaje 0.95, PARCIAL
def test_reajuste_puede_superar_total(db):  # PAGO 92% + REAJUSTE 22% → saldo negativo, COBRADA
def test_debito_no_queda_como_saldo(db):  # total 244696, PAGO 230096, DEBITO 14600 → saldo 0, COBRADA
def test_factura_vieja(db):  # período oct-2026, sin pagos, hoy=2027-03-01 → vieja True; hoy=2026-12-03 → False
def test_movimiento_manual_requiere_nota(admin_client): ...
def test_lista_filtra_por_estado(admin_client): ...
```

- [ ] **Step 2:** → FAIL. **Step 3:** implementar. **Step 4:** → PASS.
- [ ] **Step 5:** Commit `feat(cobranza): pantallas de facturas, saldos y movimientos manuales`.

---

### Task 12: Bandeja de diferencias

**Files:**
- Create: `control/views.py`, `control/urls.py`, `control/templates/control/diferencias.html`
- Test: `tests/test_bandeja.py`

**Interfaces:**
- Produces: vista `control:diferencias` — filtros por estado (default PENDIENTE + RECLAMADA), tipo y obra social; columnas tipo, descripción, monto, factura/paciente/recibo (con link), detectada, fecha límite de reclamo, estado, nota; ordenada por fecha límite ascendente; resaltada si faltan ≤ `BACKLAB_DIAS_AVISO_RECLAMO` días o está vencida. Acción por fila: cambiar estado + nota (DESCARTADA exige nota). Contador de pendientes en el menú de `base.html` (context processor `control.context.pendientes`).

- [ ] **Step 1: Tests que fallan:** `test_orden_por_fecha_limite`, `test_resalta_proximas_a_vencer` (límite en 10 días → clase CSS `urgente`), `test_descartar_exige_nota`, `test_contador_en_menu`.
- [ ] **Step 2:** → FAIL. **Step 3:** implementar. **Step 4:** → PASS.
- [ ] **Step 5:** Commit `feat(control): bandeja de diferencias con plazo de reclamo`.

---

### Task 13: Nomenclador de Turner y costo

**Files:**
- Modify: `precios/models.py`, `precios/admin.py`
- Create: `precios/lectores/turner_pdf.py`, `precios/turner.py`, `precios/views.py` (carga Turner), `precios/urls.py`, `precios/templates/precios/turner_vista_previa.html`
- Test: `tests/test_turner.py`

**Interfaces:**
- Produces:
  - `NomencladorTurner(fecha: date unique, archivo FK null)`; `ItemTurner(nomenclador FK, codigo, analisis, precio: Decimal, nbu: CharField blank, metodo, proceso, demora, material, condicion, orden: int)`.
  - `RelacionTurner(codigo_factura: CharField(4) unique, codigo_turner: CharField blank, costo_estimado: Decimal null, nota)` con historial. Carga inicial (en `cargar_datos_iniciales`): `8298` (Perfil lipídico) → `costo_estimado` = suma de los precios Turner de colesterol total, HDL, LDL y triglicéridos del nomenclador vigente, nota "estimado: suma de componentes".
  - `leer_turner_pdf(contenido: bytes) -> tuple[date, list[FilaTurner], list[str]]` — fecha del encabezado (`Fecha 3/12/2026`), filas, y renglones no reconocidos (se muestran en la vista previa; nunca se descartan en silencio). Lectura **por columnas** con `pdfplumber.extract_words` y las posiciones x de los títulos `ANALISIS CODIGO PRECIO METODO PROCESO DEM MATERIAL CONDICION NBU` de cada página (leer por expresión regular sobre el texto encontró 1.054 de 1.126 y confunde nombres con espacios).
  - `costo_turner(codigo_factura: str, fecha: date) -> Costo` (dataclass `importe: Decimal | None`, `tipo: "MANUAL" | "ESTIMADO" | "NBU" | "SIN_COSTO"`, `codigo_turner: str`, `aproximado: bool`). Nomenclador = el de mayor `fecha <= fecha`; si no hay, el más antiguo con `aproximado=True`. Orden: `RelacionTurner.codigo_turner` (MANUAL) → `RelacionTurner.costo_estimado` (ESTIMADO) → ítems con `nbu == "66" + codigo_factura` (NBU; si hay varios, el de menor `orden`) → SIN_COSTO.
  - Vista `precios:subir_turner`: vista previa con fecha, cantidad de ítems, renglones no reconocidos, precios que cambiaron, ítems nuevos y ausentes respecto del nomenclador anterior; confirmar crea la versión.

- [ ] **Step 1: Tests que fallan:**

```python
def test_lee_nomenclador_contra_excel():
    fecha, filas, no_reconocidas = leer_turner_pdf(leer_asset("Nomenclador_LaboratorioTurner.pdf"))
    assert fecha == date(2026,12,3)
    excel = {codigo: nbu for codigo, nbu in filas_hoja_nomenclador_del_excel()}  # helper con openpyxl, hoja "Nomenclador"
    por_codigo = {f.codigo: f for f in filas}
    coinciden = sum(1 for c, nbu in excel.items() if c in por_codigo and (por_codigo[c].nbu or "") == (nbu or ""))
    assert coinciden >= 1100  # de 1126

def test_precio_conocido():  # ABASEAR 21614 nbu 660005; SAT 1550 nbu 660837
def test_costo_por_nbu(db):  # costo_turner("0005", date(2026,12,10)) == Costo(Decimal("21614"), "NBU", "ABASEAR", False)  (ABASEAR y ABASE comparten NBU; ABASEAR va primero en el PDF)
def test_costo_anterior_al_primer_nomenclador_es_aproximado(db):  # fecha 2026-10-27 → aproximado True
def test_relacion_manual_pisa_nbu(db): ...
def test_acto_bioquimico_sin_costo(db):  # "0001" → SIN_COSTO
```

- [ ] **Step 2:** → FAIL. **Step 3:** implementar (agregar el nomenclador de `assets/` y la relación 8298 a `cargar_datos_iniciales`). **Step 4:** → PASS.
- [ ] **Step 5:** Commit `feat(precios): nomenclador Turner, lectura por columnas y costo por análisis`.

---

### Task 14: Pacientes presentados y cruce

**Files:**
- Create: `pacientes/` (app), `pacientes/models.py`, `pacientes/cruce.py`, `pacientes/views.py`, `pacientes/urls.py`, `pacientes/templates/pacientes/*.html`
- Modify: `control/models.py` (FK `paciente`)
- Test: `tests/test_pacientes.py`

**Interfaces:**
- Consumes: `Prestacion`, `estado_de`, `registrar`.
- Produces:
  - `Presentacion(fecha: date, nota, cerrada: bool=False)`; `PacientePresentado(presentacion FK, obra_social FK, nombre, autorizacion: str blank, atendio: choices YACO|CANDE blank=True, notas, orden_manual: str blank, total_presentado: Decimal null)`.
  - `cruzar(p: PacientePresentado) -> Cruce` (dataclass `estado: "ENCONTRADO"|"PROBABLE"|"NO_ENCONTRADO"|"SIN_AUTORIZACION"|"MANUAL"`, `prestaciones: list[Prestacion]`, `factura: Factura | None`, `liquidado: Decimal`, `cobrado: Decimal`, `pendiente: Decimal`). Calculado al vuelo (no se guarda). Normalización: solo dígitos, sin ceros a la izquierda. `orden_manual` → MANUAL. Regla `IGUAL`: orden == autorización; regla `ULTIMOS6`: orden == últimos 6 dígitos de la autorización (OSPAC: `C2026228567` ↔ `000000228567`). Si no hay igualdad, PROBABLE cuando alguna orden de la misma obra social termina en los últimos 6 dígitos de la autorización. `cobrado = liquidado × porcentaje_cobrado` de su factura.
  - `cerrar_presentacion(pres: Presentacion) -> int` — marca `cerrada` y registra `PACIENTE:{p.id}:` (PACIENTE_NO_ENCONTRADO) por cada no encontrado; devuelve cuántos.
  - Vistas: lista de presentaciones; detalle con tabla obra social, paciente, autorización, atendió, notas, resultado, factura, prestaciones, liquidado, cobrado, pendiente, diferencia vs presentado; carga de pacientes por formulario o **pegando filas de una planilla** (columnas separadas por tab: obra social (grupo o código), paciente, autorización, atendió, notas; una vista previa marca filas con obra social desconocida); botón "Cerrar presentación"; asignar orden a mano.

- [ ] **Step 1: Tests que fallan:**

```python
def test_cruce_igual(db):  # IAPOS 70615 cargada; autorización "6971246" → ENCONTRADO, liquidado = suma de sus prestaciones
def test_cruce_ospac_ultimos6(db):  # OSPAC 70599 cargada; "C2026228567" → ENCONTRADO
def test_no_encontrado_y_cierre(db):  # autorización 6947694 sin factura → NO_ENCONTRADO; cerrar_presentacion → 1 diferencia
def test_cobrado_por_paciente(db):  # tras recibo: cobrado = liquidado × 0.95
def test_pegar_desde_planilla(admin_client):  # "PAMI\tPACIENTE DE PRUEBA\t6950151\tCande\turo positivo" → 1 paciente, atendio CANDE
```

- [ ] **Step 2:** → FAIL. **Step 3:** implementar. **Step 4:** → PASS.
- [ ] **Step 5:** Commit `feat(pacientes): presentaciones, cruce con facturas y cobrado por paciente`.

---

### Task 15: Derivaciones

**Files:**
- Modify: `pacientes/models.py`, `pacientes/views.py`, `pacientes/urls.py`, `control/models.py` (FK `derivacion`)
- Create: `pacientes/templates/pacientes/derivaciones.html`
- Test: `tests/test_derivaciones.py`

**Interfaces:**
- Consumes: `ItemTurner`, nomenclador vigente, `registrar`.
- Produces:
  - `Derivacion(paciente FK null, laboratorio: choices TURNER|CIBIC|OTRO, analisis, codigo_turner: blank, importe: Decimal, incluye_iva: bool, documento: str, fecha: date)`; propiedad `importe_sin_iva = importe / (1 + BACKLAB_IVA)` si `incluye_iva`, redondeado a 2.
  - `controlar_derivacion(d: Derivacion) -> None` — `DERIV:{d.id}:` (DERIVACION_PRECIO) si es TURNER con `codigo_turner` y `|importe_sin_iva − precio vigente a d.fecha| > tolerancia`; `DERIVSINPAC:{d.id}:` (DERIVACION_SIN_PACIENTE) si `paciente` es nulo. Se llama al guardar.
  - Vista: carga manual por documento (laboratorio, documento, fecha, filas de paciente + análisis + código Turner + importe + incluye IVA); el paciente se elige entre los presentados (búsqueda por nombre sin tildes ni puntuación). Listado con costo por paciente y por mes.

- [ ] **Step 1: Tests que fallan:** `test_precio_turner_correcto_sin_diferencia` (Urocultivo módulo, código del nomenclador, importe = precio), `test_precio_distinto_genera_diferencia`, `test_iva_se_descuenta` (importe 121, incluye IVA → 100), `test_sin_paciente_genera_diferencia`.
- [ ] **Step 2:** → FAIL. **Step 3:** implementar. **Step 4:** → PASS.
- [ ] **Step 5:** Commit `feat(pacientes): derivaciones a Turner y CIBIC con control de precio`.

---

### Task 16: Métricas del Excel y exportación

**Files:**
- Create: `metricas/` (app), `metricas/calculos.py`, `metricas/views.py`, `metricas/urls.py`, `metricas/templates/metricas/*.html`, `core/exportar.py`
- Test: `tests/test_metricas.py`

**Interfaces:**
- Consumes: `Prestacion`, `costo_turner`, `estado_de`, `cruzar`.
- Produces:
  - `FilaPrestacion` (dataclass: `prestacion_id, factura, grupo_os, fecha, codigo, descripcion, facturado, esperado, costo: Decimal | None, tipo_costo, aproximado: bool, ganancia: Decimal | None, margen: Decimal | None`).
  - `filas(desde: date, hasta: date) -> list[FilaPrestacion]` — prestaciones de facturas con `periodo` en el rango (solo facturas no históricas); `ganancia = facturado − costo`; `margen = ganancia / facturado`.
  - `resumen(fs) -> Resumen`, `por_analisis(fs) -> list[FilaAnalisis]`, `por_obra_social(fs) -> list[FilaOS]`, `matriz(fs) -> tuple[list[str], list[tuple[str, str, list[Decimal | None], Decimal | None]]]`, `perdidas(fs) -> tuple[list[FilaAnalisis], list[FilaPrestacion]]`, `por_quien_atendio(desde, hasta) -> list[FilaAtendio]` — columnas exactamente las de §7.5 puntos 1 a 7, incluido el control "suma de renglones − total de la factura" en `FilaOS`.
  - `core.exportar.respuesta_xlsx(nombre: str, encabezados: list[str], filas: list[list]) -> HttpResponse`. Toda tabla de métricas acepta `?formato=xlsx`.
  - Pantallas: Resumen (inicio de Métricas), Por análisis, Por obra social, Análisis × obra social (pérdidas en rojo), Pérdidas, Prestaciones (filtros por obra social y código), Por quién atendió. Filtro de período común (mes o rango; default: último mes con facturas). Costos aproximados marcados con `≈`.

Agregación en Python sobre `filas()` (≈1.000 prestaciones por mes). `# ponytail: agregación en memoria; pasar a agregados SQL si se superan ~50k prestaciones por consulta.`

- [ ] **Step 1: Tests que fallan** (con las 8 facturas de octubre y el nomenclador cargados):

```python
def test_facturado_por_os_igual_a_facturas(db_octubre):
    fs = por_obra_social(filas(date(2026,10,1), date(2026,10,31)))
    assert {f.grupo: f.total_facturado for f in fs}["PAMI"] == Decimal("3548350.00")
    assert all(f.control == 0 for f in fs)

def test_acido_base_pami_pierde(db_octubre):
    [p] = [p for p in perdidas(filas(...))[1] if p.codigo == "0005"]
    assert (p.facturado, p.costo, p.ganancia) == (Decimal("7500.00"), Decimal("21614"), Decimal("-14114.00"))

def test_acto_bioquimico_sin_costo_no_entra_en_ganancia(db_octubre): ...
def test_margen_global(db_octubre):  # resumen.margen == resumen.ganancia / resumen.facturado_con_costo
def test_exporta_xlsx(admin_client):  # ?formato=xlsx → content-type de xlsx y la fila de encabezados
```

(`db_octubre`: fixture que carga las 8 facturas y el recibo.)

- [ ] **Step 2:** → FAIL. **Step 3:** implementar. **Step 4:** → PASS.
- [ ] **Step 5:** Commit `feat(metricas): métricas de margen del Excel con exportación`.

---

### Task 17: Métricas nuevas

**Files:**
- Modify: `metricas/calculos.py`, `metricas/views.py`, `metricas/urls.py`
- Create: `metricas/templates/metricas/evolucion.html`, `metricas/templates/metricas/pagos.html`, `metricas/templates/metricas/rankings.html`
- Test: `tests/test_metricas_nuevas.py`

**Interfaces:**
- Produces:
  - `evolucion_mensual(desde, hasta, grupo: str | None) -> list[FilaMes]` (mes, facturado, cobrado, costo, ganancia, margen). Gráfico de líneas con Chart.js.
  - `comportamiento_pago(desde, hasta) -> list[FilaPagoOS]` por grupo: % promedio del primer movimiento PAGO sobre el total, mínimo y máximo, días promedio entre el último día del período y el primer pago, débitos, reajustes, saldo pendiente. Incluye facturas históricas.
  - `ranking_obras_sociales(fs) -> list[FilaOS]` ordenado por ganancia y por margen, con el valor U.B. vigente hoy.
  - `analisis_mas_pedidos(fs, criterio: "cantidad" | "ganancia") -> list[FilaAnalisis]`.

- [ ] **Step 1: Tests que fallan:** `test_primer_pago_iapos_95`, `test_dias_hasta_el_pago` (oct-2026 pagado 30/11 → 30 días), `test_evolucion_un_mes` (octubre = totales del resumen), `test_ranking_ordena_por_margen`.
- [ ] **Step 2:** → FAIL. **Step 3:** implementar. **Step 4:** → PASS.
- [ ] **Step 5:** Commit `feat(metricas): evolución mensual, comportamiento de pago y rankings`.

---

### Task 17b: Inicio "Recetario" con gráficos

**Files:**
- Create: `core/inicio.py`, `core/templates/core/inicio.html`, `core/static/core/graficos.js`
- Modify: `core/views.py`
- Test: `tests/test_inicio.py`

**Interfaces:**
- Consumes: `control.Diferencia`, `estado_de`, `evolucion_mensual`, `comportamiento_pago`, `por_obra_social`, `filas`, `Recibo`, historial de `simple_history` (`ValorUB`, `ExcepcionUB`, `ObraSocial`, `RelacionTurner`).
- Produces:
  - `Indicacion` (dataclass: `titulo: str, detalle: str, monto: Decimal | None, url: str, accion: str, urgente: bool`).
  - `indicaciones(hoy: date) -> list[Indicacion]` — en este orden: (1) diferencias PENDIENTE/RECLAMADA agrupadas por (tipo, factura, código de prestación) — un grupo `PRECIO` de 56 renglones de hepatograma es **una** indicación "Revisar hepatograma de PAMI a 5 U.B. (NBU dice 6)"; `DUPLICADO` → "Reclamar {descripción} cobrado dos veces"; ordenadas por fecha límite; `urgente` si faltan ≤ `BACKLAB_DIAS_AVISO_RECLAMO`; (2) facturas `vieja` → "Seguir factura {n} de {os}: {días} días sin cobrar"; (3) si no hay facturas del mes anterior a `hoy` → "Subí las facturas de {mes}". Acción y URL llevan a la pantalla que lo resuelve.
  - `cambios_recientes(n: int = 3) -> list[Cambio]` (`quien, cuando, que: str, antes: str, despues: str, url_historial: str`) sobre los historiales de configuración de precios.
  - Vista `inicio` (reemplaza la de Task 1) según el brief: columna "Para hacer hoy" (máx. 5 + "ver las N" → bandeja), sello violeta con la fecha límite más próxima, último cambio al pie; columna derecha: cómo va el mes (facturado grande, ganancia/margen con ≈ si aproximado, nos deben) + gráfico 12 meses facturado vs cobrado (columnas apareadas, mes actual marcado); qué se cobró (último recibo: renglones, retenciones, neto + barra liquidado→retenciones→neto); cómo paga cada una (una línea por grupo, de `comportamiento_pago`); cuánto nos deben (barra apilada por antigüedad 0–30/31–60/61–120/+120 + tabla por factura). Bajo el pliegue: barras horizontales de facturado por obra social en escala común con margen %, y últimos cambios. Período: mes de la última factura cargada (selector).
  - Gráficos: Chart.js; datos inyectados con `json_script`; tooltip con valor exacto en formato pesos; click → URL de la tabla filtrada; cada gráfico con su `<table>` equivalente (visible al expandir "ver datos"). Antes de escribir el primer gráfico, cargar la skill `dataviz` y seguirla.
  - Celular (≤ 600 px): orden (1) línea "N para hacer hoy · reclamo hasta dd/mm" desplegable (`<details>`), (2) mes + gráfico compacto, (3) último recibo, (4) deuda; sin scroll horizontal de página.
  - Estados: sin facturas → solo la indicación de subir; sin recibo del mes → "Todavía no se cobró nada de este mes"; sin diferencias → sello verde "Nada para reclamar".

- [ ] **Step 1: Tests que fallan** (`db_octubre` + recibo):

```python
def test_indicaciones_agrupan_por_codigo(db_octubre):
    ind = indicaciones(date(2026,12,3))
    assert ind[0].titulo.startswith("Reclamar CD4")  # DUPLICADO primero por monto/urgencia según orden definido
    assert sum(1 for i in ind if "PAMI" in i.detalle and "hepatograma" in i.titulo.lower()) == 1

def test_sin_facturas_pide_subir(db):  # sin facturas → [Indicacion("Subí las facturas de noviembre", ...)]
def test_sin_diferencias_muestra_sello_verde(admin_client, db_octubre_sin_diferencias): ...  # "Nada para reclamar"
def test_inicio_muestra_cifras_y_links(admin_client, db_octubre):
    html = admin_client.get("/").content.decode()
    assert "$ 4.782.323,16" in html and "$ 3.384.833,54" in html and "/cobranza/facturas/" in html
def test_cambio_reciente(db):  # editar ValorUB → cambios_recientes()[0].antes / despues correctos
def test_graficos_tienen_tabla_equivalente(admin_client, db_octubre):  # cada <canvas> tiene una <table> asociada
```

- [ ] **Step 2:** → FAIL. **Step 3:** implementar. **Step 4:** → PASS.
- [ ] **Step 5: Revisión visual** (flujo de `/impeccable`, el brief es el contrato): levantar `runserver` con datos de octubre, capturas a 1440 px y 390 px en `.impeccable/review/desktop.png` y `mobile.png`, comparar contra el boceto y el contrato, corregir; correr `impeccable detect --json core/templates core/static`; luego revisor de cierre (`impeccable-finish-reviewer`) y documentador (`impeccable-documenter`) que escribe `DESIGN.md` y `.impeccable/design.json` a partir de lo construido.
- [ ] **Step 6:** Commit `feat(core): inicio Recetario con indicaciones del día y gráficos`.

---

### Task 18: Presupuesto para particulares

**Files:**
- Modify: `precios/views.py`, `precios/urls.py`
- Create: `precios/templates/precios/presupuesto.html`
- Test: `tests/test_presupuesto.py`

**Interfaces:**
- Consumes: `precio_esperado`, obra social `PARTICULAR`.
- Produces: vista `precios:presupuesto` — buscador de análisis por código o descripción (sobre la versión NBU de PARTICULAR), lista elegida con U.B. y precio por análisis, total. Sin valor U.B. cargado → mensaje "Falta cargar el valor de la U.B. para particulares" con link al admin.

- [ ] **Step 1: Tests que fallan:** `test_presupuesto_total` (valor 1500, hemograma 3 U.B. + TSH 9 U.B. → 18000,00), `test_sin_valor_ub_avisa`.
- [ ] **Step 2:** → FAIL. **Step 3:** implementar. **Step 4:** → PASS.
- [ ] **Step 5:** Commit `feat(precios): presupuesto para particulares`.

---

### Task 19: Importación histórica desde los Excel

**Files:**
- Create: `cobranza/management/commands/importar_excel_historico.py`
- Test: `tests/test_importar_historico.py`

**Interfaces:**
- Produces: comando `importar_excel_historico --facturas <xlsx> --hoja 2026 --profesional <codigo> [--pacientes <xlsx>]`.
  - Facturas: por fila de la hoja (PERIODO, OBRA SOCIAL, CODIGO, FACTURA, IMPORTE, CANCELADO, SALDO, OBSERVACIONES) crea `Factura(historica=True)` sin prestaciones (obra social por el número inicial de CODIGO; si no existe, la crea con nombre de CODIGO, grupo de OBRA SOCIAL, versión 2016) y un `Movimiento` AJUSTE por el CANCELADO con nota = OBSERVACIONES. Filas sin IMPORTE (ej. "REAJUSTO 18%") → `Movimiento` REAJUSTE sobre la factura del mismo número. Si `(numero, profesional)` ya existe (cargada desde `.TXT`), solo agrega observaciones y no crea movimientos duplicados.
  - Pacientes: hoja "Listado de pac presentados": cada título "PRESENTADO EN CTB dd/mm" (año 2026) crea una `Presentacion`; las filas, `PacientePresentado` con `atendio` vacío (se completa en pantalla). Obra social por grupo (`FEDERADA` → grupo `MUTUAL FEDERADA`; desconocidas se informan y se saltean).
  - Imprime resumen: facturas creadas, actualizadas, filas ignoradas con motivo.

- [ ] **Step 1: Tests que fallan:** `test_importa_hoja_2026_de_liquidacion` (facturas históricas creadas = números de FACTURA distintos de la hoja, contados en el test con openpyxl; PAMI 70543: total 449250, cobrado 287520, `porcentaje_cobrado` 0.64), `test_no_duplica_con_txt`, `test_importa_presentaciones` (presentaciones del 30/09 y del 15/10; 8 pacientes en la primera).
- [ ] **Step 2:** → FAIL. **Step 3:** implementar. **Step 4:** → PASS.
- [ ] **Step 5:** Commit `feat(cobranza): importación histórica desde los Excel actuales`.

---

### Task 20: Preparación para producción

**Files:**
- Modify: `backlab/settings.py`, `requirements.txt`
- Create: `README.md` (instalación, variables de entorno, `cargar_datos_iniciales`, crear usuarios, backups)
- Test: `tests/test_produccion.py`

**Interfaces:**
- Produces: con `DEBUG=False`: `SECURE_SSL_REDIRECT`, `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE`, HSTS, `whitenoise` para estáticos, `CSRF_TRUSTED_ORIGINS` desde entorno; logging sin datos de pacientes (solo ids). Comando de arranque: `gunicorn backlab.wsgi`.

- [ ] **Step 1: Test que falla:** `test_check_deploy` — `call_command("check", "--deploy", "--fail-level", "WARNING")` con settings de producción (`override_settings` / variables de entorno) no levanta error.
- [ ] **Step 2:** → FAIL. **Step 3:** implementar. **Step 4:** `pytest -v` → todo PASS.
- [ ] **Step 5:** Commit `chore: configuración de producción y README`.
