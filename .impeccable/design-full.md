---
name: backlab
description: Back office for a clinical biochemistry lab. Orange app bar, soft white boxes on warm grey, round shapes.
colors:
  tinta: "#1A1917"
  tinta-suave: "#66635C"
  papel: "#F1F0ED"
  gris: "#E8E6E1"
  linea: "#ECEAE5"
  regla: "#DCD9D2"
  tibio: "#FFE4D9"
  tibio-borde: "#FFD0BE"
  titulo: "#8F2300"
  resalte: "#FF3D00"
  resalte-suave: "#FFEBE4"
  accion: "#C22F00"
  boton: "#CC3300"
  cobrado: "#0F6E4E"
  vencido: "#A3004F"
  campo-borde: "#B5B0A6"
  blanco: "#FFFFFF"
typography:
  display: { fontFamily: "Hanken Grotesk, system-ui, sans-serif", fontSize: "68px", fontWeight: 800, lineHeight: 1.05 }
  headline: { fontFamily: "Hanken Grotesk, system-ui, sans-serif", fontSize: "36px", fontWeight: 800, lineHeight: 1.1 }
  title: { fontFamily: "Hanken Grotesk, system-ui, sans-serif", fontSize: "32px", fontWeight: 800, lineHeight: 1.2 }
  figure: { fontFamily: "Hanken Grotesk, system-ui, sans-serif", fontSize: "26px", fontWeight: 700, lineHeight: 1.2 }
  section: { fontFamily: "Hanken Grotesk, system-ui, sans-serif", fontSize: "19px", fontWeight: 700 }
  box-heading: { fontFamily: "Hanken Grotesk, system-ui, sans-serif", fontSize: "16px", fontWeight: 700 }
  body: { fontFamily: "Hanken Grotesk, system-ui, sans-serif", fontSize: "15px", fontWeight: 400, lineHeight: 1.45, fontFeature: "tnum" }
  label: { fontFamily: "Hanken Grotesk, system-ui, sans-serif", fontSize: "14px", fontWeight: 600 }
  note: { fontFamily: "Hanken Grotesk, system-ui, sans-serif", fontSize: "13px", fontWeight: 400 }
  small: { fontFamily: "Hanken Grotesk, system-ui, sans-serif", fontSize: "12px", fontWeight: 700 }
  count: { fontFamily: "Hanken Grotesk, system-ui, sans-serif", fontSize: "11px", fontWeight: 700 }
rounded:
  field: "9px"
  box: "14px"
  pill: "99px"
spacing:
  gap: "14px"
  page: "24px 28px"
  page-phone: "16px 12px"
components:
  button-primary:
    backgroundColor: "{colors.boton}"
    textColor: "{colors.blanco}"
    rounded: "{rounded.pill}"
    padding: "9px 20px"
  button-soft:
    backgroundColor: "{colors.resalte-suave}"
    textColor: "{colors.accion}"
    rounded: "{rounded.pill}"
    padding: "9px 20px"
  button-outline:
    backgroundColor: "{colors.blanco}"
    textColor: "{colors.tinta}"
    rounded: "{rounded.pill}"
    padding: "8px 20px"
  input:
    backgroundColor: "{colors.blanco}"
    textColor: "{colors.tinta}"
    rounded: "{rounded.field}"
    padding: "8px 12px"
  card:
    backgroundColor: "{colors.blanco}"
    textColor: "{colors.tinta}"
    rounded: "{rounded.box}"
    padding: "16px 18px"
---

# Design System: backlab

## Overview

**Creative North Star: "Modern pharmacy"**

Round, calm white surfaces on warm grey (`papel`), ink text (`tinta`), and a confident orange (`boton` / `resalte`) that anchors navigation, controls and actions. Chosen by the owners over a heavier industrial specimen look: keep it soft, dense where numbers live, and fast to operate on both desktop and phone. All tokens live in `core/static/core/backlab.css` and extend into Django admin via `core/static/core/admin.css`.

**Key Characteristics:**
- Solid orange top bar (`boton`) with grouped navigation and a white pill for the current screen.
- Flat white rounded containers (14px) separated by 1px rules (`regla`), never shadows or nested boxes.
- Self-hosted Hanken Grotesk with tabular numerals everywhere; zero runtime CDN requests.
- High-throughput Operate ergonomics: 60fps virtualized tables, compact filter bars with native popovers, right-side form drawers, and interactive Chart.js charts with cross-filtering.

## Colors

### Primary
- **Action Fill (`boton`)** and **Action Text (`accion`)**: Primary fills under white text (top bar, buttons, active pills, upload icons) and orange link text.
- **Highlight (`resalte`)** and **Warm Tints (`tibio`, `tibio-borde`, `resalte-suave`, `titulo`)**: Progress bars, chart accents, focus rings, screen titles (`titulo`) and control toolbars (`tibio`).

### Tertiary
- **Collected Green (`cobrado`)**: Money collected, complete states, and positive margins.
- **Overdue Crimson (`vencido`)**: Negative, late, or lost money — always paired with a word or minus sign.

### Neutral
- **Ink (`tinta`, `tinta-suave`)** on **Warm Paper (`papel`)**, **White (`blanco`)**, **Muted Grey (`gris`)** column heads/totals, and **Hairlines (`linea`, `regla`, `campo-borde`)**.

**The Meaning-Only Money Rule.** Reserve orange for navigation, highlights and actions; keep green (`cobrado`) and crimson (`vencido`) strictly for monetary meaning.

## Typography

**Body & Display Font:** Hanken Grotesk (self-hosted OFL in `core/static/core/fonts/`), fallback `system-ui, sans-serif`, `font-variant-numeric: tabular-nums` on `body`.

**The Pasteable Money Rule.** Format currency as `$ 1.234,56`, negatives as `-$ 1.234,56` (ASCII hyphen), missing as `—`, approximate with `≈`, and percentages as `35,2 %`. Headings are the heading element itself — never an eyebrow label above another heading.

## Layout

- One sticky 64px orange top bar grouped by job (Hoy, Cobranza, Pacientes, Análisis y precios, Ajustes), collapsing behind "Menú" at `<= 1180px`.
- Page max-width `1600px`, `14px` gap (`24px 28px` desktop, `16px 12px` phone). Zero page-level horizontal scroll at `360px`.
- Inicio pairs a `272px` solid `boton` "Cargar" column with the main money sheet; on phones (`<= 860px`) the money sheet stacks first.

## Elevation & Depth

**The Flat-By-Default Rule.** Surfaces are completely flat; `1px solid` rules (`regla`, `tibio-borde`, `linea`) and tonal shifts (`papel` vs `blanco` vs `tibio`) create hierarchy. Never add drop shadows or nested boxes.

## Shapes

Three radii cover the entire interface: fields (`9px`), boxes and drawers (`14px`), and buttons, pills, nav items and status chips (`99px`).

## Components

- **Buttons & Links:** Primary pill (`.boton`), soft pill (`.boton.suave`), outlined pill (`.boton.linea`), row action pill (`.accion`). Underlined text is reserved for data links (invoice numbers, patients).
- **Filter Toolbar (`.filtros` + `.pastilla-filtros`) — norm for every filter bar:** a `tibio` strip flush with its table holding one divided pill and the `/` table search. Segments (`.seg`): states as hidden checkboxes (multi-select) or radios (single), solid `boton` when checked; selects and month fields as `.seg.seg-campo` with the label inside, tinted `resalte-suave` (`.activo`) when set; quick actions as `.seg` buttons inside `.seg-grupo`; `.seg.seg-limpiar` last, only when something is filtered. `<form data-auto>` applies each change at once. No "Filtrar" button, popover or active chips. Wraps below `1280px`, two columns on phones. Searches (`name="q"`) are not filters: field plus "Buscar". Screen exports live in `.encabezado`.
- **Dropdowns:** every single `select` is styled once in `backlab.css` with `appearance: base-select` (`tibio` list, `9px` options, white selected option with a `boton` dot); browsers without it show their native list. Never restyle a select per screen.
- **Virtualized Tables (`core/static/core/tablas.js`):** Header sorting, `/` instant search, sticky `thead`/`tfoot`, 60fps virtual scrolling from 25+ rows, live status footer (`.tabla-pie`), and chart cross-filtering.
- **Side Drawers (`dialog.ventana`) & Forms (`core/static/core/formularios.js`):** Right-aligned slide-over drawers on desktop (bottom sheets on phone), live `es-AR` decimal formatting preview, live paste preview for spreadsheets, progressive rows for derivaciones, and drag-and-drop file zones (`.archivos`) with per-file removal.
- **Charts (`core/static/core/graficos.js`):** Vendored Chart.js 4.4.7 (`lineas`, `barras` with metric switchers, `dispersion`, `dona`) with click-to-cross-filter onto tables, plus semantic heatmap cells on Matriz. Charts with nothing to compare are omitted.
- **Back Control (`core/templates/core/_volver.html` + `core/static/core/volver.js`):** Single `.boton.linea` pill above the title on every non-Inicio screen.
- **Configuración (`core/templates/admin/` + `core/static/core/admin.css`, `admin.js`, `admin-hija.js`):** Django admin wearing the app header, tokens and pills. The lists are the screens: plural title, values in force today as columns, filters as one pill (`list_filter` → `.seg-campo` selects) beside the search, no sidebar or bulk actions. A row click opens the record in the side drawer (delete in its footer). A change that touches past months asks inside the drawer («Antes de guardar»: «Vale desde hoy» by default, or «Corregir un error de carga»), never in a modal. Forms follow `.campos` (label above, two columns); related-field actions are text pills (Nuevo, Editar, Ver, Borrar); dates are native inputs. Django popups and every "Agregar" open in the side drawer as a same-origin iframe; only `/admin/` requests carrying `_popup` (URL or form) relax `X-Frame-Options` to `SAMEORIGIN`.
- **Motion:** Strictly inside `@media (prefers-reduced-motion: no-preference)`, eased with `--llega`, cross-document View Transitions, `@starting-style` drawer/popover entry. Nothing loops or bounces.

## Do's and Don'ts

### Do:
- **Do** use orange (`boton`, `accion`, `resalte`) for highlight, action, and focus; keep green (`cobrado`) and crimson (`vencido`) for money meaning.
- **Do** keep one copy of each fact on a screen and keep a table flush with its toolbar/footer.
- **Do** put all transitions and animations inside `@media (prefers-reduced-motion: no-preference)`.

### Don't:
- **Don't** put small white text on `resalte`; use `boton`.
- **Don't** add shadows, nested boxes, coloured side bars, or uppercase tracked labels.
- **Don't** load fonts or chart code from a CDN at runtime.
