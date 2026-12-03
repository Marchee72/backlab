# Backoffice del laboratorio — Diseño

Fecha: 2026-12-03 · Estado: borrador para aprobación

Material de referencia (todo en `assets/`):

| Archivo | Qué es |
|---|---|
| `CTB MB LABORATORIO.xlsx` | Excel actual de métricas: facturas, márgenes, pérdidas. Lo que el sistema reemplaza. |
| `LIQUIDACION YACO Y CANDE.xlsx` | Excel actual de seguimiento por paciente, cruces y derivaciones. También lo reemplaza (salvo la hoja descartada, ver Fuera de alcance). |
| `facturas/*.TXT` | Facturas mensuales que el CTB emite a cada obra social a nombre del laboratorio. |
| `recibos/*.pdf` | Recibos de pago de honorarios del CTB. |
| `NBU-Version-2012-Act.-2016.pdf`, `N.B.U.-_Version_2.012.pdf`, `NBU2012 ACT. 2023.pdf`, `Anexo-01.2024-NBU-2012 - copia.pdf` | Versiones del Nomenclador Bioquímico Único (U.B. por análisis). |
| `Nomenclador_LaboratorioTurner.pdf` | Lista de precios de Turner a colegas (lo que Turner le cobra al laboratorio por derivar). |
| `Obras Sociales – CTB Rosario.pdf` | Página del CTB con el valor de la U.B. por obra social y su vigencia. |

---

## 1. Para qué es

El laboratorio de Yaco y Cande (bioquímicos, dueños) factura a las obras sociales a través del **CTB** (Centro de Trabajo Bioquímico, Rosario). El ciclo es:

1. El laboratorio atiende pacientes y carga las órdenes en SABio (sistema del CTB).
2. El CTB emite cada mes una **factura por obra social** (archivo `.TXT`).
3. Meses después la obra social le paga al CTB, y el CTB le paga al laboratorio con un **recibo**: pagos parciales por porcentaje ("ABONA 95%", "ANT 97%"), reajustes posteriores, débitos, menos retenciones.
4. Algunos análisis se **derivan** a otros laboratorios (Turner, CIBIC), que le cobran al laboratorio.

Hoy todo esto se controla con dos Excel armados a mano. El sistema los reemplaza por una aplicación web que:

- **Muestra las métricas** que hoy están en los Excel (facturado, cobrado, saldos, márgenes por análisis y por obra social, pérdidas).
- **Detecta errores de plata**: que el CTB facture mal un análisis, que un recibo no coincida con la factura, que una factura quede impaga, que un paciente presentado nunca se liquide, que un laboratorio de derivación cobre de más.
- **Mantiene los precios** (NBU, valores de U.B., excepciones, nomenclador de Turner) editables por el laboratorio y con historial.

El motivo principal que dio el laboratorio: **las obras sociales se equivocan en los montos**, y hoy detectarlo depende de revisar a mano.

## 2. Objetivos, no-objetivos y anti-objetivos

**Objetivos**
- Subir facturas `.TXT`, recibos PDF y nomencladores PDF arrastrando el archivo; el sistema los lee solo.
- Calcular para cada renglón facturado el precio esperado y marcar diferencias.
- Seguir el saldo de cada factura hasta que se cobra completa, con alerta de facturas viejas impagas.
- Cruzar pacientes presentados contra lo liquidado y contra lo derivado.
- Reproducir las métricas de los Excel actuales.
- Precios y configuraciones editables por el laboratorio, con historial de cambios.

**No-objetivos (v1)**
- No reemplaza SABio: no se registran órdenes ni pacientes en el mostrador.
- No emite facturas ni se comunica con el CTB ni con las obras sociales.
- No reparte dinero entre personas: la plata es del laboratorio. Yaco/Cande se distinguen solo para saber quién atendió a cada paciente.
- No hace OCR de PDFs escaneados.

**Anti-objetivos (fallaría aunque "funcione")**
- Que una diferencia de plata quede oculta: toda diferencia detectada tiene que verse en un lugar y quedar pendiente hasta que alguien la resuelva o la descarte a propósito.
- Que cambiar un precio hoy altere los cálculos de meses anteriores sin que nadie se entere: los precios tienen vigencia por fecha y cada cambio queda registrado.
- Que cargar el mismo archivo dos veces duplique facturas o pagos.
- Que sea más trabajo que el Excel: la carga mensual tiene que ser subir archivos y revisar alertas.

## 3. Restricciones

- Guarda **datos de salud** (nombre de paciente, obra social, análisis): son datos sensibles según la Ley 25.326. Acceso con usuario y contraseña, HTTPS, copias de seguridad automáticas diarias, registro de quién cambió qué.
- Interfaz en castellano; moneda ARS con formato `$ 1.234,56`; fechas `dd/mm/aaaa`; zona horaria America/Argentina/Buenos_Aires.
- Usuarios: pocos (Yaco, Cande, administración). Todos ven y hacen todo; no hay roles en v1.
- Los formatos de archivo los define el CTB/Turner y pueden cambiar: un archivo que no se puede leer se rechaza con un mensaje claro, nunca se carga a medias.

## 4. Enfoques considerados

| Enfoque | A favor | En contra |
|---|---|---|
| **A. App web en servidor (elegido)** | Acceso desde cualquier lugar, varias personas a la vez, base de datos con historial. | Costo mensual de servidor (~10–25 USD); datos sensibles en la nube exigen buen resguardo. |
| B. La misma app instalada en una PC del laboratorio | Datos no salen del laboratorio; sin costo mensual. | Solo desde esa PC; riesgo de pérdida sin backup; actualizar a mano. |
| C. Excel generado automáticamente | Lo más rápido y barato; formato conocido. | Sin historial de cambios, sin multiusuario, hay que regenerar cada vez. No cumple lo pedido. |

**Elegido: A**, por el laboratorio. Motivo: valores editables con historial y seguimiento de pacientes en el tiempo requieren base de datos con usuarios; además permite revisar cobros desde cualquier lugar.

**Stack (decisión de diseño, no del laboratorio):** Python + Django + PostgreSQL. Python porque es lo que mejor lee estos PDFs/TXT (`pdfplumber`, ya probado con los archivos reales); Django porque su panel de administración resuelve gratis la carga y edición de obras sociales, valores, excepciones y nomencladores, y con `django-simple-history` el historial de cambios. Las pantallas de métricas se hacen con plantillas de Django; gráficos con una librería JS liviana. Hosting: a elección del constructor (plataforma administrada con Postgres administrado y backups diarios).

---

## 5. Modelo de precios

### 5.1 Cómo se calcula el precio de un análisis

```
precio esperado = U.B. del análisis (según la obra social) × valor de la U.B. de la obra social vigente a la fecha de la prestación
```

- **U.B. del análisis**: sale de la **versión del NBU asignada a la obra social**, salvo que la obra social tenga una **excepción** para ese análisis.
- **Valor de la U.B.**: cada obra social tiene su valor, que cambia con el tiempo (vigencia "desde fecha").
- **Se usa la fecha de la prestación, no el período de la factura.** Verificado: la factura de PAMI de octubre trae prestaciones de junio–julio a $700/U.B. y de agosto–octubre a $750/U.B.
- El código de la factura es de 4 dígitos; el código NBU es `66` + esos 4 dígitos (ej. `0475` → `660475`, `8298` → `668298`).

### 5.2 Versiones del NBU

- Se cargan una vez desde los PDF. El laboratorio puede editar cualquier valor (con historial).
- Versiones existentes: **2012**, **2016**, **2023**, y el **anexo 2024**.
- El anexo 2024 **no es un NBU completo**: es un listado de prácticas que cambian y 5 de sus 8 páginas son imágenes escaneadas. Se modela como una versión con **base** (2023) más los cambios del anexo, que el laboratorio carga a mano en la pantalla de edición.
- Cada versión guarda por análisis: código NBU (6 dígitos), descripción, U.B.

### 5.3 Excepciones por obra social

Una obra social puede pagar un análisis con U.B. distintas a las de su versión, o a precio fijo. Una excepción es: obra social + código NBU + (U.B. **o** precio fijo) + vigente desde + nota. Editable, con historial.

**Asistente de excepciones:** al subir una factura, cada renglón que no coincide con el precio esperado se marca. El sistema calcula la U.B. implícita (`importe / valor U.B.`) y ofrece **"crear excepción con este valor"** o **"es un error del CTB"**. Así el laboratorio descubre y confirma la configuración sin buscar en los PDF.

### 5.4 Particulares

Los pacientes particulares se cobran con un valor de U.B. propio del laboratorio. Se modela como una obra social más llamada **PARTICULAR** (versión NBU y valor de U.B. editables). Hay una pantalla de **presupuesto**: elegir análisis → precio por análisis y total. El valor de U.B. para particulares lo carga el laboratorio (no se conoce todavía).

### 5.5 Nomenclador de Turner (costo de derivación)

- Lista de precios "a colegas" sin IVA. El PDF trae la fecha en el encabezado ("Fecha 3/12/2026"), que se toma como inicio de vigencia; queda vigente hasta que se sube uno nuevo.
- Por renglón: análisis, código Turner, precio, método, proceso, demora, material, condición, NBU.
- **Relación factura ↔ Turner**: por NBU (código de factura = últimos 4 dígitos del NBU de Turner), como hace el Excel. Varios códigos Turner pueden tener el mismo NBU (ej. `17HPRG` y `17HPRGE`): el laboratorio puede fijar a mano qué código Turner corresponde a cada código de factura. Análisis sin equivalente se marcan "sin costo"; algunos tienen costo **estimado** (ej. Perfil lipídico = suma de sus componentes), editable a mano.

---

## 6. Archivos que se cargan

Todas las cargas: arrastrar el archivo → el sistema muestra una vista previa con lo que leyó y los controles → el usuario confirma. **Volver a subir un archivo ya cargado** (misma factura, mismo recibo) muestra la diferencia y pregunta si reemplaza; nunca duplica.

### 6.1 Factura del CTB (`.TXT`)

Formato de texto fijo. Datos a leer:

- Encabezado: hoja nro, **período** (ej. `OCTUBRE 2026`), **nro de factura** (ej. `70621`), **obra social** (código y nombre, ej. `1713 AVALIAN ON LINE GRAVADO`), profesional (`PROF.1129 BERNAT YACO`).
- **Identidad de la factura = nro de factura + profesional.** El CTB usa el mismo número de factura por obra social y mes para todos los profesionales, con una hoja por profesional; Yaco y Cande pueden tener la misma factura con montos distintos (ej. 70614 PAMI: $3.548.350 en la hoja de Yaco, $1.281.375 en la otra). El profesional se lee del archivo; no se carga a mano ni condiciona nada más: métricas, saldos y cruces son siempre del laboratorio.
- Renglones: `000*27/10*001043758526   *047522312 00*0001-ACTO BIOQUIMICO   4243.23` → **fecha** (dd/mm, el año sale del período: si el mes es posterior al del período, es del año anterior), **nro de orden**, **nro de afiliado**, **código** (4 dígitos), descripción, **importe**.
- Pie: total U. Gastos, total U. Bioquím., **total aranceles**, **cantidad de órdenes**, **cantidad de prestaciones**, a cargo afiliado, a cargo mutual.

Controles al cargar:
- Suma de renglones = total aranceles; cantidad de renglones = cantidad de prestaciones; órdenes distintas = cantidad de órdenes.
- Cada renglón vs. precio esperado (§5.1). Tolerancia: ±$1 por redondeo.
- Mismo afiliado + misma práctica + misma fecha repetidos (el CTB los paga una sola vez).

### 6.2 Recibo del CTB (PDF con texto)

Ejemplo `RECIBOS301126-160.pdf` ("PAGO DE HONORARIOS 30/11/26"). Datos a leer:

- Fecha de pago, nro de recibo, profesional.
- Renglones: `10/26 05800 070615 ABONA 95% 170,689.35` → **mes/período**, **código obra social**, **remito = nro de factura**, **concepto** (puede traer un %), **importe liquidado**, retención.
- Deducciones: cuota societaria 4,5%, fondo subsidios 0,4%, fondo becario 0,5%, negativo liquidación anterior, aporte federación y CUBRA, impuesto débito/crédito bancario 0,6%, etc.
- Subtotal, total retenciones, **neto a cobrar**.

Cada renglón genera un **movimiento** sobre la factura correspondiente (§7.1), buscada por remito + profesional del recibo. Controles:
- Si el concepto trae un %: `liquidado = importe factura × %` (±$1). En los dos renglones del ejemplo da exacto.
- Remito que no corresponde a ninguna factura cargada → alerta.
- Cada deducción porcentual = % × subtotal (±$1). Subtotal − deducciones = neto.

### 6.3 Nomenclador Turner (PDF con texto)

Crea una versión nueva con vigencia desde la fecha del encabezado. Muestra qué análisis cambiaron de precio y cuáles aparecen o desaparecen respecto a la versión anterior.

### 6.4 NBU (PDF)

Carga inicial de las versiones 2012, 2016 y 2023 desde los PDF; el anexo 2024 a mano. Después se editan en pantalla (no se espera recargar PDFs de NBU).

### 6.5 Valores de U.B. por obra social

Se cargan/editan a mano en pantalla (obra social, valor, vigente desde). Opcional: importar el PDF de la página del CTB (`Obras Sociales – CTB Rosario.pdf`) para cargar varios de una vez.

### 6.6 Rendición de Turner y factura de CIBIC (derivaciones)

Hoy se usan la "Rendición 00398091" de Turner y el "Anexo factura 13675" de CIBIC. **No hay archivos de muestra en `assets/`**, así que en v1 se cargan **a mano** (paciente, análisis, precio). Cuando haya muestras, se agrega la lectura automática.

---

## 7. Funciones

### 7.1 Facturas y cobranza (reemplaza la hoja "2026")

Lista de facturas: período, obra social, nro factura, importe, **cancelado**, **saldo**, % cobrado, días desde emisión, estado, observaciones.

- **Movimientos** de una factura: pago/anticipo (de un recibo, con su %), reajuste (pago adicional por actualización de valores; puede hacer que lo cobrado supere lo facturado, ej. IAPOS "abonó 92%" y luego "reajustó 22%"), débito (descuento de la obra social con motivo, ej. AMR "débito $14.600"), ajuste manual con nota.
- **Estado**: no cobrada / cobrada parcial / cobrada total (saldo ≤ 0) / con diferencia en revisión.
- **Alerta de factura vieja**: sin cobrar o con saldo después de N días (configurable, por defecto 120).

### 7.2 Diferencias (bandeja de control)

Un solo lugar con todas las diferencias detectadas por los controles de §6 y §7.3–7.4. Cada una tiene: tipo, monto, factura/paciente/recibo relacionado, fecha detectada, estado (pendiente / reclamada / resuelta / descartada) y nota.

**Plazo de reclamo**: el CTB acepta reclamos hasta 60 días desde que se recibe el detalle mensual. Cada diferencia muestra la fecha límite de reclamo y se destaca cuando faltan menos de 15 días.

### 7.3 Pacientes presentados (reemplaza "Listado de pac presentados" y "Cruce pacientes vs Liq")

- Se carga una **presentación al CTB** (fecha) con sus pacientes: obra social, nombre, nro de autorización, **atendió (Yaco / Cande)**, notas libres (ej. "30 bonos cargados", "no autorizado VDRL y HCV"). Carga a mano o pegando desde una planilla.
- **Cruce automático** con las facturas: nro de autorización = nro de orden de la factura. Excepción conocida: en **OSPAC** se comparan los últimos 6 dígitos de la autorización. La regla de cruce es configurable por obra social.
- Resultado por paciente: **encontrado** / **probable** / **no encontrado** / **sin autorización**. El usuario puede asignar a mano la orden correspondiente (queda marcado como manual).
- Por paciente: factura, prestaciones liquidadas, importe liquidado, diferencia vs. lo presentado.
- **Cobrado por paciente**: importe liquidado × % cobrado de su factura. Pendiente = liquidado − cobrado.
- Un paciente "no encontrado" después de que llegaron todas las facturas de ese período genera una diferencia (§7.2).

### 7.4 Derivaciones (reemplaza "DERIV TURNER" y "DERIV CIBIC")

- Por paciente: laboratorio (Turner / CIBIC / otro), análisis, precio cobrado, documento de origen (nro de rendición o factura), fecha.
- Control Turner: precio cobrado vs. nomenclador Turner vigente → diferencia si no coincide.
- Control: análisis cobrado por el laboratorio de derivación para un paciente que no figura derivado → diferencia.
- Costo real de derivación por paciente y por mes.

### 7.5 Métricas (reemplaza las hojas de `CTB MB LABORATORIO.xlsx`)

Filtro por período (mes o rango) en todas. **Facturado** = importe de la factura del CTB; **cobrado** = pagos recibidos; **costo** = nomenclador Turner vigente a la fecha de la prestación (igual que el Excel: se usa como costo de referencia para todos los análisis con equivalente en Turner).

**Margen %** = ganancia / facturado, calculado en cada nivel: por prestación, por análisis, por obra social, por análisis dentro de cada obra social, por mes y global.

1. **Resumen**: prestaciones con costo / sin costo, facturado, costo, ganancia, margen global, cantidad de análisis que pierden, cobrado, saldo pendiente total, diferencias pendientes.
2. **Margen por análisis**: código, descripción, código Turner, tipo de relación (NBU / estimado / manual), costo unitario, cantidad, facturado total y promedio, costo total, ganancia total y promedio, margen %, prestaciones con pérdida, resultado (GANA / PIERDE / SIN COSTO).
3. **Margen por obra social**: nro de factura, prestaciones, prestaciones con costo, total facturado, facturado con costo, costo, ganancia, margen %, prestaciones con pérdida, pérdida $, facturado sin costo, **control** (suma de renglones − total de la factura = 0).
4. **Detalle análisis × obra social**: matriz de ganancia; pérdidas en rojo.
5. **Pérdidas**: (a) análisis cuyo resultado total es negativo, de mayor a menor pérdida; (b) prestaciones individuales con pérdida.
6. **Prestaciones**: listado completo de renglones (factura, obra social, fecha, código, descripción, facturado, esperado, costo, ganancia, margen) con filtros y exportación a Excel.
7. **Por quién atendió**: cantidad de pacientes presentados e importe liquidado según atendió Yaco o Cande (campo de §7.3).

**Métricas nuevas (no están en el Excel; salen de los mismos datos):**

8. **Evolución mensual**: facturado, cobrado, costo, ganancia y margen % por mes, total y por obra social (gráfico de líneas).
9. **Comportamiento de pago por obra social**: % que paga en el primer pago (ej. IAPOS 92–95%, PAMI 64–97%), días promedio entre el período facturado y el cobro, monto en débitos, monto en reajustes, saldo pendiente.
10. **Rentabilidad por obra social**: ranking por ganancia y por margen %, con el valor de U.B. actual de cada una.
11. **Análisis más pedidos**: ranking por cantidad y por ganancia total, con su margen %.

**Correspondencia con los Excel actuales** (cada hoja tiene su pantalla):

| Hoja actual | Pantalla |
|---|---|
| CTB MB · 2026 | Facturas y cobranza (§7.1) |
| CTB MB · Hoja1 | Factura cargada desde `.TXT` (§6.1) |
| CTB MB · Margen por determinacion (resumen + tabla) | Resumen (1) + Margen por análisis (2) |
| CTB MB · Margen por obra social | Margen por obra social (3) |
| CTB MB · Detalle por OS | Detalle análisis × obra social (4) |
| CTB MB · Perdidas | Pérdidas (5) |
| CTB MB · Prestaciones | Prestaciones (6) |
| CTB MB · Nomenclador | Nomenclador Turner (§5.5, §7.6) |
| LIQUIDACION · Listado de pac presentados, Cruce pacientes vs Liq OCT | Pacientes presentados (§7.3) |
| LIQUIDACION · Liquidacion SEP / OCT detalle | Detalle por paciente dentro de Pacientes presentados (§7.3) |
| LIQUIDACION · DERIV TURNER oct, DERIV CIBIC oct | Derivaciones (§7.4) |
| LIQUIDACION · Pagos por factura | Facturas y cobranza (§7.1) |
| LIQUIDACION · Pagos por paciente | Cobrado por paciente (§7.3) |
| LIQUIDACION · 2026 | Facturas y cobranza (§7.1) |
| LIQUIDACION · abonado 30-09, abonado 30-11 | Descartadas |

Todas las tablas se pueden exportar a Excel.

### 7.6 Configuración (panel de administración)

Obras sociales (código CTB, nombre, versión NBU, regla de cruce de autorización, activa), valores de U.B. con vigencia, excepciones, versiones NBU y sus análisis, nomencladores Turner, relación código factura ↔ código Turner, usuarios. **Todo con historial**: quién cambió qué, cuándo, valor anterior.

---

## 8. Carga inicial

Obras sociales que aparecen en las facturas, con la versión de NBU indicada por el laboratorio. Las verificaciones son contra las facturas de octubre 2026:

| Código | Obra social | Versión NBU | Valor U.B. (oct-26) | Excepciones iniciales | Verificación |
|---|---|---|---|---|---|
| 1713 | Avalian | 2023 | 1.414,41 | Acto bioquímico (660001) = 3 U.B.; Siderofilina (660837) = 9 U.B. | 22/25 renglones cierran sin excepción; con las dos excepciones, 25/25 |
| 5800 | IAPOS | 2024 (= 2023 + anexo) | 1.326,00 | Cambios del anexo 2024, a mano | Con 2023: 20/21 (falla VDRL, probablemente cubierto por el anexo) |
| 13000 | OSPAC | 2016 | 1.600,87 | — | 34/34 |
| 20000 | UNR | 2012 | 1.412,00 | Peroxidasa tiroidea (668315) = 11,25 U.B.; Vitamina D (669913) = 34,6875 U.B. (no existen en 2012; valores tomados de la factura) | 10/12 sin excepciones |
| 38400 | Medife | 2016 | 1.381,90 | — | 11/11 |
| 52000 | Mutual Federada | 2016 | 1.446,00 | — | 25/25 |
| 60000 | PAMI | 2016 | 700 (hasta jul-26), 750 (desde ago-26) | Las que surjan del asistente al cargar la factura de octubre | Con 2016: 502/774 cierran, 264 no cierran (ej. CD4 661015 facturado a 23 U.B. contra 35 del NBU), 8 sin U.B. (verificado con el lector del sistema; un cálculo manual previo daba 500/262/12) (Con 2012: 570; con 2023: 311. Ninguna versión cierra entera: PAMI tiene esquema propio.) |
| 88000 | Sancor | 2023 | 1.389,84 | — | 17/17 |

- Más la obra social **PARTICULAR** (valor U.B. a cargar por el laboratorio).
- Valores de U.B.: se cargan los verificados contra las facturas (columna "Valor U.B." de la tabla), vigentes desde 01/01/2026 (PAMI: 700 desde 01/01/2026 y 750 desde 01/08/2026). Los valores posteriores que figuran en `Obras Sociales – CTB Rosario.pdf` (ej. Avalian 1.438,46 desde 11/2026) los carga el laboratorio en pantalla, porque los códigos de la página no coinciden uno a uno con los de las facturas.
- Nomenclador Turner del 3/12/2026.
- Las 8 facturas de octubre y el recibo del 30/11/2026, cargados por el mismo proceso de carga (sirven de prueba).
- **Propuesta (decisión de diseño):** importar una vez las hojas "2026" de ambos Excel (febrero–noviembre 2026) como facturas sin detalle de renglones, con su cancelado y observaciones, para que la cobranza arranque con el historial y las facturas viejas con saldo (ej. PAMI 70543 cobrada al 64%, IAPOS 70478 al 92%). Como las dos hojas corresponden a profesionales distintos y repiten números de factura, al importar se indica a qué profesional pertenece cada hoja (la de `CTB MB LABORATORIO.xlsx` coincide con los `.TXT` de Yaco, prof. 1129).
- El cruce de pacientes (§7.3) busca la orden en todas las facturas cargadas, de cualquier profesional. Los pacientes del listado actual no aparecen en los `.TXT` de muestra (son de Yaco); se van a cruzar cuando se carguen las facturas de la otra hoja.
- **Propuesta:** importar los pacientes de "Listado de pac presentados" de `LIQUIDACION YACO Y CANDE.xlsx`.

## 9. Fuera de alcance

- Hoja "abonado 30-11" / "abonado 30-09" (reparto con estampillas y retención): descartada por el laboratorio.
- Registro de pacientes en el mostrador, turnos, resultados de análisis.
- Lectura automática de PDFs escaneados (anexo NBU 2024).
- Lectura automática de rendiciones de Turner y facturas de CIBIC hasta tener muestras.
- Roles y permisos diferenciados.

## 10. Lo que queda al constructor

- Proveedor de hosting, dominio, backups (diarios, con al menos 30 días de retención), envío de correos si hiciera falta para recuperar contraseña.
- Diseño visual de las pantallas y tipo de gráficos.
- Estructura exacta de tablas, siempre que respete vigencias e historial.
- Detalle de los parsers, con tests usando los archivos reales de `assets/` como casos de prueba (las cifras de §8 son los resultados esperados).

## 10b. Decisiones de diseño tomadas sin consultar (revisar)

- **Fecha de recepción de una factura** = fecha en que se sube el `.TXT`, editable. Desde ahí corren los 60 días de reclamo (§7.2). Los días para la alerta de factura vieja (§7.1) se cuentan desde el último día del período facturado.
- **Cada código de obra social de la factura es una obra social propia** en el sistema (ej. Avalian 1710 y 1713, UNR 20000 exento y 20020 gravado, Federada 52000 y 5203), con su versión NBU, valores y excepciones. Un campo **"grupo"** (ej. "AVALIAN") las junta en las métricas.
- **Las facturas mandan sobre la página del CTB**: los valores de U.B. importados de la página son una ayuda para cargar; si una factura no cierra, el asistente (§5.3) lo muestra y el usuario corrige el valor.
- **Precios de derivación cargados a mano**: se carga el importe tal como figura en el documento, con una casilla "incluye IVA" (21%, configurable); la comparación con el nomenclador de Turner se hace sin IVA.
- **Prestaciones anteriores al primer nomenclador de Turner cargado** usan ese primer nomenclador como costo y se marcan como "costo estimado".

## 11. Pendientes conocidos

- **Siderofilina (660837)**: el NBU 2023 (y el 2012) dicen 1 U.B.; el 2016 dice 9 y Avalian la factura a 9. Verificado: no es error de lectura. Se carga como excepción de Avalian (§8).
- **Rendición de Turner y factura de CIBIC**: conseguir archivos de muestra.
- **Códigos de obra social**: las facturas usan `1713`, `52000`, etc.; la página del CTB usa `710/13`, `5203`, etc. Al cargar valores desde la página, el constructor relaciona ambos con una tabla de equivalencias.
