---
name: backlab
description: Back office for a clinical biochemistry lab. Lab-selectable palette (orange by default), soft white boxes on a tinted background, round shapes.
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

<!-- impeccable:design-map -->
Name: backlab
Colors: primary: boton #CC3300; tertiary: cobrado #0F6E4E; neutral: tinta #1A1917; primary: accion #C22F00; primary: resalte #FF3D00; primary: titulo #8F2300; primary: tibio #FFE4D9 (+10 more in the sidecar)
Spacing: gap 14px, page 24px 28px, page-phone 16px 12px
Radius: field 9px, box 14px, pill 99px
North Star: "Modern pharmacy"
Rules:
- The Three-Palette Rule. The lab picks Naranja, Verde agua or Celeste in Configuración del laboratorio. Colours only come from the variables in `backlab.css` (never hex in other rules). Buttons, bar and links use the principal; the golden-angle `--acento` is for charts only. The hex values listed here are the Naranja palette's original reference.
- The Meaning-Only Money Rule. Reserve the principal colour for navigation, highlights and actions; keep green (`cobrado`) and crimson (`vencido`) strictly for monetary meaning.
- The Pasteable Money Rule. Format currency as `$ 1.234,56`, negatives as `-$ 1.234,56` (ASCII hyphen), missing as `—`, approximate with `≈`, and percentages as `35,2 %`.
- The Click-Outside Rule. A drawer slides in from its edge (content settles just after, exit faster) and closes on Cerrar, Esc or a click on the dimmed page. Typed data survives a click outside.
- The Side-Drawer Rule. The right side drawer (`dialog.ventana`; bottom sheet on phones) is ONLY for forms (new / edit), in the app and in Configuración. Viewing information is always a full screen, never a drawer. A single-record setting (Configuración del laboratorio) is just its form: drawer, no screen of its own. Every popup is that drawer. Never `window.open`, new tabs or centred modals.
- The Same-Form Rule. Forms, Django admin included, put the label above a full-width field in a two-column grid, use the native date input and the app pills.
- The Drawer-Form Rule. Inside a drawer: white, no cards; two columns (one under 540px), full row only for the record’s subject and free text; related-field actions next to or under their field; errors under their field; one footer with the primary action left, destructive right.
- The One-Pill Filter Rule. Every filter bar is one divided pill (`form.filtros[data-auto] > .pastilla-filtros` with `.seg` segments) that applies on change, with no "Filtrar" button, popover or chips; `Limpiar` is its last segment when something is filtered. Text searches that need a submit keep a field and a "Buscar" button.
- The Flat-By-Default Rule. Surfaces are completely flat; `1px solid` rules (`regla`, `tibio-borde`, `linea`) and tonal shifts (`papel` vs `blanco` vs `tibio`) create hierarchy.
Don't:
- Don't put small white text on `resalte`; use `boton`.
- Don't add shadows, nested boxes, coloured side bars, or uppercase tracked labels.
- Don't load fonts or chart code from a CDN at runtime.
Do:
- Do use the principal colour (`boton`, `accion`, `resalte`) for highlight, action, and focus; keep green (`cobrado`) and crimson (`vencido`) for money meaning.
- Do keep one copy of each fact on a screen and keep a table flush with its toolbar/footer.
- Do put all transitions and animations inside `@media (prefers-reduced-motion: no-preference)`.
Map: core/static/core/backlab.css
Map: core/static/core/admin.css
Map: core/static/core/fonts/
Map: core/static/core/tablas.js
Map: core/static/core/formularios.js
Map: core/static/core/graficos.js
Map: core/templates/core/_volver.html
Map: core/static/core/volver.js
Full: .impeccable/design-full.md (read a section when you need its detail)
