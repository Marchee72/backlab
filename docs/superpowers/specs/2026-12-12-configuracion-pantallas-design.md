# Configuración: ver lo cargado y editar en el cajón

## Para qué

En Configuración solo parecía que se podía cargar cosas nuevas: lo ya cargado (por ejemplo el valor U.B. de PARTICULAR)
no se veía. Cada configuración tiene que abrir su pantalla, mostrar lo que ya está seteado y desde ahí crear o editar
en el cajón lateral. Todo queda dentro de Configuración, no en las demás pantallas de la app.

## Objetivos

- Cada configuración con varios registros abre su pantalla (la lista del admin, a la que ya lleva «Ver»).
- Las que tienen valores con fecha muestran lo **vigente hoy** en la tabla, sin abrir el registro:
  - **Obras sociales**: versión NBU hoy, valor U.B. hoy y desde qué fecha.
  - **Análisis (costos)**: propio/derivado hoy (ya existe «Propio hoy») y costo de derivación cargado a mano vigente.
- Editar un registro abre el cajón lateral, igual que «Agregar». Al guardar o borrar en el cajón, la tabla se recarga.
  El historial con fechas (valores U.B., versiones NBU, propio/derivado, costos) se ve y se edita dentro del cajón
  (ya están como filas internas del formulario).
- «Configuración del laboratorio» (un solo registro) abre directo el cajón de edición desde la portada; si todavía
  no existe, el de alta.
- Las configuraciones que solo sirven para corregir cargas a mano (Movimientos, Presentaciones, Pacientes presentados,
  Derivaciones) van juntas en una sección «Correcciones» de la portada, con el mismo comportamiento.

## Fuera de alcance

- Pantallas propias fuera del admin (camino 2) y una pantalla por obra social con su historial (opción B).
- Cambiar el filtro lateral del admin por la pastilla de filtros de la app (regla One-Pill Filter): queda para después.
- Mostrar el costo de derivación calculado desde Turner en la tabla de Análisis (es caro por fila); solo el manual.

## Que no pase

- Que algo de esto aparezca fuera de Configuración.
- Ventanas nuevas, pestañas o modales centrados: todo popup es el cajón (Side-Drawer Rule).
- Que la tabla haga una consulta por fila para lo vigente.

## Caminos considerados

1. **Las listas del admin como pantallas** (elegido): columnas de lo vigente en `list_display`, edición en el cajón
   por JS. Barato; conserva historial, permisos, búsqueda, orden y paginación.
2. Pantallas nuevas con las plantillas de la app dentro de Configuración: idénticas al resto, pero una vista y una
   plantilla por configuración y rehacer búsqueda/orden/paginación.
3. Todo en el cajón desde la portada: descartado, no muestra primero lo cargado.

## Cómo (decidido)

- Columnas vigentes con anotaciones (`Subquery` ordenado por `-desde`, filtrado `desde <= hoy`) en `get_queryset`
  del admin, no con una consulta por fila. La versión NBU hoy cae a `ObraSocial.version_nbu` si no hay vigencia.
  Formato de dinero según la Pasteable Money Rule (`$ 1.234,56`, faltante `—`).
- `core/static/core/admin.js`: en las listas, la fila entera (y su enlace) abre `?_popup=1` en el cajón con nombre
  `editar`; ctrl/cmd-clic sigue abriendo la pantalla completa. `dismissChangeRelatedObjectPopup` y
  `dismissDeleteRelatedObjectPopup` recargan la lista cuando la ventana es `editar`, como hoy hace «Agregar» con `nuevo`.
- Portada (`core/templates/admin/index.html`): se mantiene «Ver» y «Agregar»; Configuración del laboratorio enlaza
  a su cajón; las secciones de `cobranza` y `pacientes` se muestran como una sola «Correcciones».

## Decisiones mías (revisar)

- La fila entera abre el cajón, en vez de agregar una columna «Editar».
- «Correcciones» agrupa por app (`cobranza`, `pacientes`), porque hoy solo tienen esos modelos.

## Para quien lo construya

- Nombres de columnas y orden dentro de `list_display`.
- Si conviene un `ponytail:` en las anotaciones si alguna vez hace falta lo vigente a otra fecha que hoy.
- Pruebas: la lista de Obras sociales muestra versión NBU y valor U.B. vigentes (incluido el caso sin vigencia y
  uno con valor futuro que no debe aparecer); la portada tiene «Correcciones» y el enlace directo de
  Configuración del laboratorio. El comportamiento del cajón se prueba a mano en el navegador.
