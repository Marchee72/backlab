# Configuración: ver lo cargado y editar en el cajón

## Para qué

En Configuración parecía que solo se podía cargar cosas nuevas: lo ya cargado (por ejemplo el valor U.B. de
PARTICULAR) no se veía. Cada configuración tiene que abrir su pantalla, mostrar lo que ya está seteado y desde ahí
crear o editar en el cajón lateral. Todo queda dentro de Configuración, no en las demás pantallas de la app.

## Objetivos

- Cada configuración con varios registros abre su pantalla (la lista del admin, a la que lleva «Ver»).
- Las que tienen valores con fecha muestran lo **vigente hoy** en la tabla, sin abrir el registro (opción A):
  - **Obras sociales**: versión NBU hoy, valor U.B. hoy y desde qué fecha.
  - **Análisis (costos)**: propio/derivado hoy (ya existe «Propio hoy») y costo de derivación cargado a mano vigente.
- Editar un registro abre el cajón lateral, igual que «Agregar». Al guardar o borrar en el cajón, la tabla se recarga.
  El historial con fechas (valores U.B., versiones NBU, propio/derivado, costos) se ve y se edita dentro del cajón
  (ya son filas internas del formulario).
- Las pantallas siguen las normas de la app: filtros en una sola pastilla, búsqueda con «Buscar», tabla al ras de la
  barra, cajón lateral para todo popup.
- «Configuración del laboratorio» (un solo registro) abre directo el cajón de edición desde la portada; si todavía
  no existe, el de alta.
- Las configuraciones que solo sirven para corregir cargas a mano (Movimientos, Presentaciones, Pacientes presentados,
  Derivaciones) van juntas en una sección «Correcciones» de la portada, con el mismo comportamiento.

## Fuera de alcance

- Pantallas propias fuera del admin (camino 2) y una pantalla por obra social con su historial (opción B).
- El costo de derivación calculado desde Turner en la tabla de Análisis (es caro por fila); solo el manual.
- Usuarios y grupos (`auth`): reciben la pastilla y el cajón por ser genéricos, sin columnas nuevas.

## Que no pase

- Que algo de esto aparezca fuera de Configuración.
- Ventanas nuevas, pestañas o modales centrados: todo popup es el cajón (Side-Drawer Rule).
- La columna lateral de filtros del admin, chips o un botón «Filtrar» (One-Pill Filter Rule).
- Que la tabla haga una consulta por fila para lo vigente.

## Caminos considerados

1. **Las listas del admin como pantallas** (elegido): columnas de lo vigente en `list_display`, filtros del admin
   dibujados como la pastilla, edición en el cajón por JS. Barato; conserva historial, permisos, búsqueda, orden y
   paginación.
2. Pantallas nuevas con las plantillas de la app dentro de Configuración: idénticas al resto, pero una vista y una
   plantilla por configuración y rehacer búsqueda/orden/paginación.
3. Todo en el cajón desde la portada: descartado, no muestra primero lo cargado.

## Cómo se ve una pantalla de configuración

Modo Operate: se escanea, se filtra y se edita; nada decorativo.

```
[← Volver]
Obras sociales                                                     [Agregar]
┌ tibio ──────────────────────────────────────────────────────────────────────┐
│ [ Buscar código o nombre      ] [Buscar]   ( Grupo ▾ | Activa ▾ | Limpiar ) │
└─────────────────────────────────────────────────────────────────────────────┘
│ Código │ Nombre      │ Grupo  │ Versión NBU hoy │ Valor U.B. hoy │ Desde      │ Activa │
│ PART   │ PARTICULAR  │ PART.  │ 2016            │ $ 1.250,00     │ 01/11/2026 │ ✓      │  ← clic: cajón
│ OSDE   │ OSDE        │ OSDE   │ 2024            │ —              │ —          │ ✓      │
24 obras sociales                                              ‹ 1 2 ›
```

- **Encabezado**: la miga «Configuración» (ya existe), el título del modelo en plural y «Agregar» a la derecha como
  `.boton` (abre el cajón, ya existe). Sin otros botones.
- **Barra** (`#toolbar`, franja `tibio` al ras de la tabla, como `.filtros`): primero la búsqueda del admin (`q`,
  campo + «Buscar», solo donde hay `search_fields`), después la pastilla de filtros. Sin filtros ni búsqueda, no hay
  barra.
- **Pastilla de filtros**: un `.pastilla-filtros` con un segmento `.seg.seg-campo` por cada `list_filter`: la etiqueta
  del filtro y un `select` con sus opciones; `activo` cuando no está en «Todos». Elegir una opción aplica al instante
  (navega a la `query_string` de esa opción, que ya conserva la búsqueda y los demás filtros). `.seg.seg-limpiar` al
  final solo si hay algún filtro activo (enlace a `cl.clear_all_filters_qs`). En el teléfono, las dos columnas que
  ya define `backlab.css`.
- **Tabla**: la del admin con su estilo actual (`admin.css`). La fila entera abre el cajón de edición; ctrl/cmd-clic
  abre la pantalla completa. Sin columna de casillas ni menú «Acciones»: el borrado está en el pie del cajón,
  destructivo a la derecha.
- **Dinero y fechas**: `$ 1.234,56`, faltante `—`, fechas `dd/mm/aaaa` (Pasteable Money Rule).
- **Vacío**: con filtros, «No hay {plural} con estos filtros.» y el enlace Limpiar; sin ningún registro,
  «Todavía no hay {plural} cargados.» y «Agregar».
- **Pie**: cantidad y paginación del admin, como hoy.

### Pantalla por pantalla

| Configuración | Columnas | Pastilla de filtros | Búsqueda |
|---|---|---|---|
| Obras sociales | código, nombre, grupo, versión NBU hoy, valor U.B. hoy, desde, activa | Grupo, Activa | código, nombre |
| Valores U.B. | obra social, valor, desde | Obra social | — |
| Versiones NBU | nombre, base | — | — |
| Prácticas NBU | código, descripción, U.B., versión | Versión | código, descripción |
| Excepciones de U.B. | obra social, código NBU, U.B., precio fijo, desde | Obra social | código NBU |
| Análisis (costos) | código, propio hoy, código Turner, componentes, costo manual hoy, nota | Propio hoy (Sí/No) | código, código Turner |
| Nomencladores Turner | fecha, archivo | — | — |
| Ítems Turner | código, análisis, precio, NBU, nomenclador | Nomenclador | código, análisis, NBU |
| Correcciones (4) | las de hoy | los de hoy + Fecha en lugar de la navegación por fecha | las de hoy |

- Obras sociales pierde el filtro «versión NBU» (filtraba por la inicial, que confunde con la vigente).
- «Propio hoy» pasa de calcularse por fila a una anotación, y su filtro es un `SimpleListFilter` sobre esa anotación.
- En Correcciones, `date_hierarchy` (enlaces de año/mes arriba de la tabla) se reemplaza por un filtro de fecha en la
  pastilla (`fecha` en `list_filter`: Hoy, Últimos 7 días, Este mes, Este año).

## Cómo (decidido)

- **Columnas vigentes** con anotaciones (`Subquery` ordenado por `-desde`, filtrado `desde <= hoy`) en `get_queryset`
  del admin. La versión NBU hoy cae a `ObraSocial.version_nbu` si no hay vigencia.
- **Pastilla**: `core/templates/admin/change_list.html` vacía el bloque `filters` (sin columna lateral) y pone la
  pastilla dentro de la barra; `core/templates/admin/filter.html` dibuja cada filtro como un segmento. Vale para todas
  las listas, sin tocar cada admin. Facetas (conteos) apagadas. El cambio de `select` navega con JS en `admin.js`.
- **Sin acciones masivas**: `admin.site.disable_action("delete_selected")`.
- **Editar en el cajón**: en `core/static/core/admin.js`, clic en una fila de `#result_list` abre su enlace con
  `?_popup=1` en el cajón con nombre `editar`. `dismissChangeRelatedObjectPopup` y `dismissDeleteRelatedObjectPopup`
  recargan la lista cuando la ventana es `editar`, como hoy «Agregar» con `nuevo`.
- **Portada** (`core/templates/admin/index.html`): se mantienen «Ver» y «Agregar»; Configuración del laboratorio
  enlaza a su cajón; las secciones de `cobranza` y `pacientes` se muestran como una sola «Correcciones».
- Estilos nuevos en `core/static/core/admin.css`, reusando las clases de `backlab.css`; nada de colores nuevos.

## Decisiones mías (revisar)

- La fila entera abre el cajón, en vez de una columna «Editar».
- «Correcciones» agrupa por app (`cobranza`, `pacientes`), porque hoy solo tienen esos modelos.
- Sin casillas ni «Acciones»: borrar varios a la vez deja de existir; se borra de a uno desde el cajón.
- Filtros como `select` en la pastilla, también los de dos opciones (Activa, Propio hoy), para que la plantilla sea
  una sola para todos los filtros.

## Para quien lo construya

- Orden exacto de columnas y nombres cortos de encabezado.
- Pruebas: la lista de Obras sociales muestra versión NBU y valor U.B. vigentes (caso sin vigencia y uno con valor
  futuro que no debe aparecer); la lista no tiene `#changelist-filter` y sí `.pastilla-filtros`, con «Limpiar» solo
  con un filtro activo; el filtro Propio hoy filtra bien; la portada tiene «Correcciones» y el enlace directo de
  Configuración del laboratorio. El cajón y la recarga se prueban a mano en el navegador, en escritorio y teléfono,
  y se corre el detector de impeccable sobre las plantillas cambiadas.
