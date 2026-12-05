# Inicio: rankings de análisis, último mes facturado y accesos

Diseño corto (cambio chico). Brainstorming del 2026-12-05.

## Por qué
El Inicio muestra una sola cosa (la plata). Yaco y Cande quieren ver, al abrir la app, algo más: qué análisis se piden más, cuáles dejan más y cuáles menos, lo facturado en el último mes, y tener a un toque Diferencias y la rentabilidad de los análisis.

## Qué cambia
- **La hoja de plata se queda como está** (total, avance, Cobrado / Debitado / Falta cobrar, "Ver mes por mes"). "Falta cobrar" ya es el pendiente de pago general que se pidió; no se recalcula nada.
- **Último mes facturado:** una línea al pie de la hoja: «Último mes facturado, octubre 2026: $ X». Mes = el último `periodo` con facturas no históricas (lo mismo que `metricas.calculos.periodo_de({})`); suma `Factura.total` de ese mes. Sin facturas no históricas, la línea no aparece.
- **Caja de rankings** debajo de la hoja, con tres pestañas: **Más pedidos** (cantidad), **Más rentables** (ganancia total $, mayor primero), **Menos rentables** (ganancia total $, menor primero; incluye negativos). Top 5 cada una, barra CSS proporcional al primero, como las de "Ver mes por mes".
  - Período: **toda la historia**, que en la práctica es desde la primera factura cargada por .TXT (las históricas del Excel no tienen renglones). El encabezado lo dice: «desde octubre 2026».
  - Cálculo: `metricas.calculos.filas(desde, hasta)` + `por_analisis` / `analisis_mas_pedidos`. Nada nuevo, mismos números que Métricas. Los análisis sin costo quedan fuera de las pestañas de rentabilidad (igual que en Métricas); los de costo aproximado llevan la misma marca que en Métricas.
  - "Ver todo": Más pedidos → Rankings; Más rentables / Menos rentables → Margen por análisis. Ambos con `?desde=&hasta=` del mismo rango.
- **Bloque "Ir a"** debajo de "Cargar": Diferencias (con la cantidad de grupos abiertos si hay), Rentabilidad de análisis (Métricas → Análisis) y Armar presupuesto. Reemplaza el aviso tintado de diferencias y el botón suelto de presupuesto, para no duplicar.
- Celular: el orden sigue siendo hoja → rankings → cargar / ir a.

## Enfoques
1. Barras renderizadas en el servidor junto con la página. Simple, pero el Inicio recalcula toda la historia en cada visita.
2. Reusar Chart.js de Métricas. Descartado: vuelve a sumar la librería que el rediseño del 4/12 sacó del Inicio, para un top 5.
3. **Elegido por el usuario:** los rankings se piden aparte, después de que carga la página. La plata aparece al instante y el cálculo de toda la historia no la frena.

### Cómo se hace el 3
- Ruta nueva con login (como el resto), p. ej. `core:inicio_rankings`, que devuelve **un fragmento HTML** renderizado por Django (las tres pestañas con sus barras). Sin JSON ni armado en el cliente.
- En el Inicio, la caja arranca con «Calculando…» y un `fetch` chico la reemplaza con el fragmento. Si el pedido falla, queda un enlace «Ver rankings en Métricas».
- Pestañas: cambian en el navegador sin otro pedido; accesibles por teclado (role tablist o equivalente nativo).
- Vacío (no hay renglones cargados): «Todavía no hay análisis cargados».

## No va
Gráficos de Chart.js en el Inicio, selector de mes, rankings por obra social, caché (se agrega si el pedido aparte se nota lento).

## Para el que construye
- Ubicación de "Cargar": se mantiene donde está hoy (columna naranja a la izquierda); la maqueta la mostraba a la derecha solo como boceto. *(decisión mía)*
- Tests: el fragmento con `db_octubre` (orden y top 5 de cada pestaña, que coincide con Métricas), el estado vacío, la línea del último mes (y que no aparece sin facturas no históricas), el bloque "Ir a" con y sin diferencias.
- Actualizar `.impeccable/surfaces/core-templates-core-inicio-html.md`: la tesis pasa a incluir los rankings y "Ir a".
