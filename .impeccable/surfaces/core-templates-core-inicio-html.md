---
version: 1
slug: "core-templates-core-inicio-html"
primary_target: "core/templates/core/inicio.html"
related_targets: ["core/templates/base.html"]
---

# Inicio (backlab)

**Mode:** Operate. **Build path:** code-led. **Chosen sketch:** browser mockup approved by the owner's developer on 2026-12-04.

## Audience and job
Yaco and Cande (lab owners). A glance at how the business is doing in money (how much was invoiced, how much was collected), which tests move the lab, plus the shortcuts for what they load and open most. Desktop or phone depending on the day.

## Anti-goals (confirmed)
Looking like a template; badly placed shortcuts; a detail disconnected from the figure; numbers without a source; an industrial or brutalist tone.

## States
No invoices: "Todavía no hay facturas cargadas" with a link to upload. Nothing loaded of a kind: "todavía ninguna". No open differences: "Diferencias" has no count. Rankings: "Calculando…" while they load, "Todavía no hay análisis cargados" without invoice lines, "Ningún análisis con costo cargado" on an empty profit tab, a link to Métricas if the request fails. Current year without invoices (January): the detail says so and still lists earlier years.

## Decisions
- Calendar years, never a rolling 12 months.
- Everything counts by invoice period; historic invoices from the Excel are included (Métricas still excludes them).
- Pending equals the invoice list's balance; debits are shown as "Debitado" when there are any.
- Chart.js, debt table, last receipt, payment behaviour, latest changes and the deadline disc left Inicio.
- Analysis rankings (most requested, most and least profitable): top 5 with CSS bars over the whole history loaded from .TXT, fetched after the page loads (2026-12-05). Profit tabs rank by margin % (ganancia / facturado con costo) and show the total profit beside it; the tabs are one divided pill; bars draw left to right with a short stagger on arrival and on each tab change, reduced to a fade under reduced motion.
- Last invoiced month is one line at the foot of the money sheet.

## Direction contract
**THESIS:** One figure and how much of it is already in; which tests move the lab; loads and shortcuts one tap away.

**OWN-WORLD:** Modern pharmacy: warm off-white, white round boxes, ink text, Hanken Grotesk, orange as the app-wide highlight.

**STORY:** See the total and what is pending, open the month by month, tap a period to reach its invoices.

**FIRST VIEWPORT:** Grouped top nav; "Cargar" and "Ir a" column; money sheet with "Ver mes por mes"; analysis rankings below it.
