# Ajustes pedidos por MB Laboratorio (dic 2026)

## Intención

Notas de una reunión con Yaco y Cande. Quieren una app más simple (sacar lo que no usan: reclamos, quién atendió, la pestaña Derivaciones) y números más fieles: distinguir los análisis que hace el propio laboratorio de los que deriva, para que el costo de derivación y el margen sean reales, y poder elegir desde la app con qué NBU y valor de U.B. trabaja cada obra social y los particulares.

## Objetivos

1. Sacar los reclamos de toda la aplicación.
2. Ocultar la pestaña Derivaciones (la lógica y las URLs siguen).
3. Sacar la métrica «Por quién atendió».
4. Cada análisis (código de factura de 4 dígitos) es **propio** o **derivado** por defecto; un renglón de factura puntual puede marcarse «se derivó» (falla de equipo, falta de reactivo).
5. Costo de derivación por análisis, igual para todas las obras sociales, editable con vigencia («desde»).
6. Configurar por obra social (y Particular) la versión NBU y el valor de U.B. de forma cómoda en Configuración.
7. En «Por obra social» de Métricas: órdenes, pacientes y $ por orden.
8. En el resumen del mes: cuánto de lo cobrado llegó en meses posteriores.

## No objetivos

- Costo de los análisis propios: no se carga en este cambio. El stock de reactivos y materiales es un proyecto aparte, que se diseña después de este.
- Costos distintos por obra social: el costo de un análisis es uno solo.
- Proyección de cobros («cuándo va a entrar plata»): «Comportamiento de pago» alcanza.
- Una pantalla propia «Precios y costos» (enfoque B, descartado; ver Enfoques).
- Borrar el campo `atendio` de los pacientes: se deja, solo se quita la métrica.

## Anti-objetivos

- Reescribir márgenes de meses pasados al cambiar un costo o un valor (principio 3 de PRODUCT.md).
- Que un análisis sin configurar cambie de comportamiento: sin configuración sigue siendo derivado, como hoy.
- Que los análisis propios cuenten como «sin costo» y ensucien el margen.

## Enfoques

- **A. Mejorar Configuración (admin de Django, ya con el estilo de la app).** Elegido por el usuario. Cambio chico; los precios se tocan cada uno o dos meses desde la compu.
- **B. Pantalla propia «Precios y costos».** Mejor en el celular, pero son formularios, validación e historial a mano que el admin ya trae. Descartado; se puede agregar después sin tirar nada.
- Descartado sin proponer: detectar las derivaciones excepcionales cruzando con los documentos de Derivaciones (el vínculo es al paciente, no al renglón; demasiado frágil).

## Diseño

### 1. Sacar reclamos

- `Diferencia`: quitar el estado `RECLAMADA` y el campo `fecha_limite_reclamo`. Migración de datos: las `RECLAMADA` pasan a `PENDIENTE`.
- Quitar `BACKLAB_DIAS_RECLAMO` y `BACKLAB_DIAS_AVISO_RECLAMO` de settings y todo cálculo de límite (`cobranza/cargas.py`, `cobranza/views.py` al cambiar fecha de recepción, `pacientes/cruce.py`, `pacientes/derivaciones.py`).
- `control/registro.py`, `control/views.py` (`ESTADOS_DEFECTO`), `core/inicio.py` (`ABIERTAS`): solo `PENDIENTE`.
- `marcar_error_ctb`: siempre deja `PENDIENTE`.
- Bandeja de Diferencias: sin columna «Límite de reclamo» ni marca de urgencia; orden por `detectada` (más vieja primero), luego `pk`. El placeholder de la nota deja de mencionar reclamos.
- Actualizar el texto de PRODUCT.md que habla de «what needs a claim».

### 2. Ocultar Derivaciones

- Quitar el enlace del membrete (`core/_membrete.html`) y el acceso de carga en Inicio (`core/inicio.html`, y su dato `derivacion` en `core/inicio.py` si queda sin uso). *Decisión del diseñador: «no mostrar» incluye el atajo de Inicio.*
- Las URLs, vistas, controles y el enlace desde una diferencia de derivación siguen funcionando.

### 3. Sacar «Por quién atendió»

Quitar `por_quien_atendio`/`FilaAtendio`, la vista, la URL, el template y la pestaña en `base_metricas.html`, y sus tests.

### 4. Propio / derivado

- **«Propio» tiene vigencia** (decidido por el usuario después de la revisión: marcar un análisis como propio no debe cambiar los meses anteriores). Modelo `TipoAnalisis(relacion, propio, desde)` con historial, inline en el análisis de Configuración, que se presenta como **«Análisis»** con la columna «Propio hoy». Un renglón es propio si a su `fecha` la vigencia más reciente dice `propio=True` y no está marcado «se derivó». Sin filas: derivado. Los propios existentes migran a «propio desde 2000-01-01».
- Sin fila, o con `propio=False`: derivado (comportamiento actual).
- `Prestacion` gana `derivada = BooleanField(default=False)`: «se derivó» en este caso. Solo tiene efecto si el análisis es propio.
- Al reemplazar una factura (`cargar_factura` con `reemplazar=True`, que borra y recrea las prestaciones) se conserva `derivada` de los renglones con el mismo `renglon` y `codigo`.
- Detalle de factura: en cada renglón de un análisis propio, un control «Se derivó» (POST, con CSRF) que alterna `derivada`. *Decisión del diseñador: un botón/checkbox por renglón que envía un formulario; sin JS obligatorio.*
- Costo (`precios/turner.py`): `_costo` recibe si el renglón es propio efectivo (`relacion.propio and not prestacion.derivada`). Si lo es, devuelve `Costo(None, 'PROPIO', '', False)` sin buscar en Turner. Si no, la lógica actual. `costos_turner` hoy indexa por `(codigo, fecha)`; pasa a necesitar el flag de derivada (p. ej. clave `(codigo, fecha, derivada)`).

### 5. Costo de derivación con vigencia

- Nuevo modelo `CostoDerivacion(codigo_factura, importe, desde, nota)` con historial, único por `(codigo_factura, desde)`. Reemplaza a `RelacionTurner.costo_estimado`: migración de datos que crea un `CostoDerivacion` por cada `costo_estimado` con `desde = 2000-01-01` y luego borra el campo.
- Precedencia del costo (igual que hoy, con fecha): `codigo_turner` → costo manual vigente a la fecha del renglón → `componentes` → NBU del nomenclador → sin costo. Tipo `'ESTIMADO'` para el manual, como hoy.
- En el admin, los costos se cargan como inline dentro de la fila del análisis.

### 6. NBU y valor de U.B. por obra social

- `ObraSocialAdmin`: `ValorUB` y la versión NBU (abajo) como inlines (tabular) dentro de la obra social, ordenado por `desde` descendente. Agregar un valor nuevo = nueva fila con su «desde».
- Particular es una obra social más (`codigo="PARTICULAR"`); el Presupuesto ya usa su versión y valor. El aviso del Presupuesto que manda a cargar el valor apunta a la obra social Particular en Configuración.
- **La versión NBU tiene vigencia** (decidido por el usuario: puede cambiar, y los meses anteriores se calculan con la versión que tenían). Nuevo modelo `VersionNBUObraSocial(obra_social, version, desde)` con historial, único por `(obra_social, desde)`, cargado como inline en la obra social igual que `ValorUB`. `ObraSocial.version_nbu` se queda como **versión inicial**: la que vale antes de la primera vigencia (sin migración de datos; los 6 lugares que crean obras sociales no cambian). En el admin se rotula «versión NBU inicial».
- `precios/servicios.py`: `versiones_nbu(os)` pasa a `versiones_nbu(os, fecha)`: arranca de la vigencia más reciente con `desde <= fecha`, o de `os.version_nbu` si no hay ninguna, y sigue la cadena de `base` como hoy. Todos los llamadores pasan la fecha (`ub_de`, Presupuesto con `hoy`).

### 7. Métricas con análisis propios

- `FilaPrestacion.tipo_costo == 'PROPIO'`: sin costo ni ganancia, pero no cuenta como «sin costo».
- `Resumen` separa `propios` (cantidad y facturado) de `sin_costo`. La pantalla Resumen muestra «Análisis propios: N, $ X facturado (sin costo cargado)».
- `por_analisis`: `resultado = "PROPIO"` para esos análisis. Pérdidas y matriz los ignoran (ya ignoran ganancia `None`).
- `por_obra_social`: el «facturado sin costo» excluye propios; se agrega «facturado propios».

### 8. Órdenes y pacientes por obra social

En `por_obra_social`: `ordenes` = cantidad de `orden` distintas, `pacientes` = cantidad de `afiliado` distintos, `por_orden` = total facturado / órdenes. Columnas nuevas en «Por obra social» y en su exportación a Excel. Se cuentan desde los renglones del período (facturas sin renglones no suman órdenes).

### 9. Cobrado en meses posteriores

En el resumen de Métricas, si alguna factura del período recibió movimientos de cobro (`COBRO`) con fecha posterior al último día del período: una línea «Incluye $ X cobrados en meses posteriores» con las fechas de los recibos (o «ajustes manuales» si el movimiento no tiene recibo). Cálculo en `resumen()` con los movimientos ya prefetcheados.

## Restricciones

- Django 5.2, SQLite en dev/tests, PostgreSQL en prod. Migraciones reversibles cuando sea razonable.
- Todo en castellano (es-AR), plata como `$ 1.234,56`.
- Tests en `tests/` con pytest; actualizar los que dependen de reclamos y de «atendió».

## Lo que queda al constructor

- Orden de las tareas y su partición en commits.
- Textos finales de ayuda en el admin.
- Estilo del control «Se derivó» dentro de la tabla del detalle de factura.
