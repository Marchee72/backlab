---
name: backlab
description: Back office for a clinical biochemistry lab, set as a ruled prescription pad under a night-blue letterhead.
colors:
  noche: "#14243B"
  papel: "#FBFCFE"
  renglon: "#E4ECF4"
  regla: "#C9D6E3"
  tinta-suave: "#4A5B72"
  sello: "#5B3FA8"
  cobrado: "#0F6E4E"
  vencido: "#B3261E"
  accion: "#1E5BB8"
  blanco: "#FFFFFF"
typography:
  display:
    fontFamily: "Public Sans, system-ui, sans-serif"
    fontSize: "46px"
    fontWeight: 800
    lineHeight: 1
    letterSpacing: "-1px"
    fontFeature: "tnum"
  headline:
    fontFamily: "Public Sans, system-ui, sans-serif"
    fontSize: "40px"
    fontWeight: 800
    lineHeight: 1.1
    letterSpacing: "-0.5px"
    fontFeature: "tnum"
  title:
    fontFamily: "Public Sans, system-ui, sans-serif"
    fontSize: "24px"
    fontWeight: 700
    lineHeight: 1.2
    fontFeature: "tnum"
  body:
    fontFamily: "Public Sans, system-ui, sans-serif"
    fontSize: "14px"
    fontWeight: 400
    lineHeight: 1.5
    fontFeature: "tnum"
  note:
    fontFamily: "Public Sans, system-ui, sans-serif"
    fontSize: "13px"
    fontWeight: 400
    lineHeight: 1.5
    fontFeature: "tnum"
  label:
    fontFamily: "Public Sans, system-ui, sans-serif"
    fontSize: "12px"
    fontWeight: 700
    letterSpacing: "1.4px"
    fontFeature: "tnum"
  table-head:
    fontFamily: "Public Sans, system-ui, sans-serif"
    fontSize: "11.5px"
    fontWeight: 700
    letterSpacing: "1px"
rounded:
  none: "0px"
spacing:
  renglon: "34px"
  page-x: "32px"
  page-y: "26px"
  page-phone: "16px"
  cell: "8px"
  block-gap: "26px"
components:
  letterhead:
    backgroundColor: "{colors.noche}"
    textColor: "{colors.blanco}"
    height: "64px"
    padding: "8px 32px"
  button-primary:
    backgroundColor: "{colors.accion}"
    textColor: "{colors.blanco}"
    rounded: "{rounded.none}"
    padding: "10px 16px"
  button-link:
    textColor: "{colors.accion}"
    padding: "0"
  input:
    backgroundColor: "{colors.blanco}"
    textColor: "{colors.noche}"
    rounded: "{rounded.none}"
    padding: "8px 10px"
  stamp:
    textColor: "{colors.sello}"
    typography: "{typography.label}"
    rounded: "{rounded.none}"
    padding: "3px 10px"
  stamp-clear:
    textColor: "{colors.cobrado}"
    typography: "{typography.label}"
    rounded: "{rounded.none}"
    padding: "3px 10px"
  status-partial:
    textColor: "{colors.sello}"
    rounded: "{rounded.none}"
    padding: "2px 8px"
  card:
    backgroundColor: "{colors.papel}"
    rounded: "{rounded.none}"
    padding: "14px 16px"
  table-cell:
    padding: "8px"
---

# Design System: backlab

## Overview

**Creative North Star: "The Prescription Pad"**

Every screen is a sheet of cool, bright paper under a solid night-blue letterhead that carries the lab's own logo and name. The home screen reads like a pad on the desk: a numbered list of what to do today, ruled in faint blue lines, closed off by a tilted ink stamp, with the month's money set beside it in a few large figures. The rest of the app reuses the same paper, ink, rules and tables without the ruled pad.

The system is dense and quiet on purpose. Owners coming from Excel need tables they can scan, filter and copy, so the layout is flat, square and tabular. Colour is a vocabulary of meaning, not decoration: green is money that arrived, red is money that is late or lost, violet is a stamp that something changed or a claim is due, blue is something you can press. Everything else is ink on paper.

Hierarchy comes from type size and weight alone. Each block has one large figure; supporting figures step down in scale, never in colour or boxes. Charts are a second view of a table, never the only one.

**Key Characteristics:**
- Night-blue letterhead band, paper ground, ink-navy text.
- Faint ruled lines only under the home screen's indications column, on a 34px rhythm.
- Public Sans with tabular numerals everywhere.
- One large figure per block; scale carries the hierarchy.
- Square corners and flat surfaces; hairline rules separate, nothing floats.
- Semantic colour only: collected, overdue, changed, clickable.
- Every chart has its table and links through to the filtered list.

## Colors

A cool blue-grey paper-and-ink palette with four semantic inks that are never used for decoration.

### Primary
- **Night Letterhead** (`noche`): the letterhead band, all body text and headings, chart tooltips, and the "facturado" series. It is both the brand band and the ink.
- **Press Blue** (`accion`): links, buttons, `ver datos` toggles, focus rings (3px outline, 2px offset), selection tint, and form accent colour. Nothing that cannot be pressed is blue.

### Secondary
- **Stamp Violet** (`sello`): the claim-deadline stamp, "reclamar antes del" deadlines inside indications, the partial-payment status mark, and the 8% row tint for urgent differences. It marks a state that changed or a date that is coming due.

### Tertiary
- **Collected Green** (`cobrado`): money received (net of a receipt, the "cobrado" chart series and columns) and the "Nada para reclamar" stamp.
- **Overdue Red** (`vencido`): negative amounts, losses, invoices past the age limit, expired claims, and form errors. Rows can carry an 8% tint of it.

### Neutral
- **Pad Paper** (`papel`): the page ground and the background every tint is mixed into.
- **Faint Rule** (`renglon`): the ruled pad lines, table body row dividers, chart gridlines, and the band behind the marked month in the 12-month chart.
- **Firm Rule** (`regla`): table header rules, the column divider between pad and figures, card borders, block separators, and letterhead secondary text and button borders.
- **Soft Ink** (`tinta-suave`): secondary text, notes, labels, table heads, axis ticks, indication numbers. It passes AA on paper.
- **White** (`blanco`): letterhead text, input and logo-tile backgrounds.

### Named Rules
**The Meaning-Only Rule.** Green, red, violet and blue each mean one thing. If an element is not collected money, late or lost money, a changed state or deadline, or pressable, it is ink or soft ink.

**The Ruled-Pad Rule.** The ruled lines appear only under the indications column on the home screen, on desktop and tablet. Other pages and the phone layout use plain paper with row dividers.

**The Tint-From-Paper Rule.** Tints are the semantic ink mixed into paper (7–8% for fills, 35% for borders), never a separate pastel token.

## Typography

**Display Font:** Public Sans (with system-ui, sans-serif)
**Body Font:** Public Sans
**Label/Mono Font:** Public Sans, uppercase and tracked for labels and table heads.

**Character:** One sturdy, plain grotesque at weights 400 to 800, with tabular numerals turned on at the body so every column of money lines up.

### Hierarchy
- **Display** (800, 46px, line-height 1, -1px; 34px on phones): page titles, one per page.
- **Headline** (800, 40px, line-height 1.1; clamps 32–40px in the month row, 32px on phones): the single lead figure of a block.
- **Title** (700, 24px, line-height 1.2; clamps down to 15–20px on phones): supporting figures beside the lead.
- **Body** (400, 14px, line-height 1.5): tables, forms, text. Indication titles step up to 15px bold.
- **Note** (400, 13px, soft ink): source lines, explanations, captions under figures.
- **Label** (700, 12px, 1.4px tracking, uppercase, soft ink): block headings. The label is the heading element itself, never a line above another heading.
- **Table head** (700, 11.5px, 1px tracking, uppercase, soft ink).

### Named Rules
**The One Big Figure Rule.** Each block leads with one figure at headline size; every other figure in it is title size or smaller. Hierarchy never comes from colour, boxes or icons.

**The Pasteable Money Rule.** Money reads `$ 1.234,56`. Negatives read `-$ 1.234,56` with an ASCII hyphen, never U+2212, so figures paste into a spreadsheet as numbers. Missing values read `—`. Approximate figures carry `≈` and round to whole pesos. Percentages read `35,2 %`. Server and chart formatting must produce the same strings.

## Layout

Pages sit on paper with 26px top and 32px side padding (20px / 16px on phones). Body content is tables and forms set full width; forms cap at 360–520px.

The home screen is a two-column grid: the pad column at `clamp(440px, 39vw, 560px)` and the figures column taking the rest, divided by a firm rule. On desktop (from 1101px) the pad reaches at least the fold, so the stamp sits at its foot. The pad keeps everything on its 34px line rhythm: headings span two lines, every text line sits on a rule. The figures column is a two-column grid (month across the top, receipt and payment notes side by side, debt across the bottom) with 26–28px gaps. A band below the fold holds two equal columns.

Responsive behaviour:
- **1101px and up:** the letterhead stays one 64px row with the full nav; between 1101 and 1365px the nav tightens (13px, 6px padding).
- **1100px and below:** the nav collapses behind a "Menú" button (a CSS-only checkbox toggle); the home screen stacks to one column.
- **600px and below:** no page-level horizontal scroll down to 360px. The pad loses its ruling; the today list folds into a one-line summary that expands on tap. Blocks reorder to today, month, receipt, debt, payment notes. Secondary table columns hide. Wide tables scroll inside their own container.

### Named Rules
**The Inside-Scroll Rule.** A table that can outgrow the viewport sits in a horizontal scroll container; the page itself never scrolls sideways at 360px.

## Elevation & Depth

Fully flat. There are no shadows anywhere. Depth is conveyed by the letterhead's solid colour, hairline rules (1px faint for rows, 1px or 2px firm for heads, totals and column dividers), and 7–8% semantic row tints. Chart tooltips are the only overlay, as solid ink with paper text.

### Named Rules
**The Hairline Rule.** Separation is a 1px rule or white space. If something seems to need a shadow, it needs a rule.

## Shapes

Every corner is square (0px): buttons, inputs, cards, stamps, chart bars and segments. The one deliberate departure from the grid is the stamp, rotated -4° with a 2px border, like an inked rubber stamp. Borders are always full outlines or full-width rules; there are no coloured accent bars on one side of a box.

### Named Rules
**The Square Corner Rule.** Border radius is 0 everywhere, including Chart.js bars (`borderRadius: 0`).

## Components

### Buttons
- **Shape:** square (0px), no border.
- **Primary:** press blue fill, white 700 text, 10px 16px padding; 6px 12px when inline in a table row.
- **Link button:** text-only press blue 600, underlined, for secondary actions like "Ver".
- **Letterhead button:** transparent with a 1px firm-rule border and white text ("Salir", "Menú").
- **Focus:** 3px press blue outline, 2px offset; white inside the letterhead.

### Chips (status marks)
- **Stamp:** 2px violet outline, violet 800 text, 12px uppercase tracked, rotated -4°. Used for the claim deadline. The green variant reads "Nada para reclamar".
- **Partial status:** 1.5px violet outline, violet 700 12px uppercase, not rotated, for partially paid invoices in tables.

### Cards / Containers
- **Corner Style:** square.
- **Background:** paper.
- **Shadow Strategy:** none.
- **Border:** 1px firm rule.
- **Internal Padding:** 14px 16px, with an 18px heading.
- **Messages:** a full 1px border and a 7% fill tinted green (status) or red (error).

### Inputs / Fields
- **Style:** 1px soft-ink border, white fill, ink text, 8px 10px padding, square.
- **Focus:** the global 3px press blue outline.
- **Error:** red 600 text beside the field.

### Navigation
- **Letterhead:** night band, at least 64px tall, logo tile (40px, paper backing, 4px padding, or the lab's initials) with the lab name in 16px bold and "backlab" in 12px firm-rule grey.
- **Links:** white 500, 8px padding, a 2px transparent bottom border that turns firm-rule on hover. The current page is white 700 with a white underline.
- **Counts:** small 11px 600 numbers after a link (pending differences).
- **Mobile:** collapse behind "Menú" from 1100px down; links stack in a column.

### Tables
Body 14px with 8px cells and faint row dividers; uppercase soft-ink heads over a firm rule; totals in the footer over a 2px firm rule. Money is right-aligned and never wraps. Collected cells are green, negative and late cells red.

### Indications list (signature)
A numbered list where the counter (`1)`) is soft-ink bold in a 28px gutter. Each item has a bold title, a soft-ink source line, a right-aligned amount and one action link with a trailing arrow. More than five items fold behind "ver las N restantes". It sits on the 34px ruled pad and closes with the stamp and the last change.

### Charts
- Chart.js 4.4.7 is vendored under `core/static/core/vendor/`; nothing is loaded from a CDN at runtime.
- Data reaches the page through Django `json_script`; a canvas names its data and its table by id.
- Colours are read from the CSS custom properties at runtime, so charts follow the tokens.
- Every chart sits above a `ver datos` disclosure with the same data as a table.
- Hover or tap shows the exact value in pesos (with `≈` where approximate); clicking a bar, point or segment opens the matching filtered table.
- Kinds: paired columns (invoiced vs collected, current month on a faint-rule band), horizontal bars on one shared scale with the margin label in soft ink at the end, and a single stacked bar split into segments (receipt, debt by age).
- Series identity never relies on colour alone: line series also change marker shape.
- Fixed chart heights (320px default, 220px for months, 76px for segments) so nothing jumps.

## Do's and Don'ts

### Do:
- **Do** set every surface on paper (`papel`) under the night letterhead, with ink text and Public Sans with tabular numerals.
- **Do** give each block one headline-size figure and let scale carry the rest.
- **Do** format money as `$ 1.234,56` and negatives as `-$ 1.234,56` with an ASCII hyphen; mark approximate figures with `≈`.
- **Do** reserve green for collected money, red for overdue or lost money, violet for changed states and claim deadlines, and blue for anything pressable.
- **Do** pair every chart with a `ver datos` table and make clicks open the filtered list.
- **Do** wrap wide tables in the inside-scroll container and check every screen at 360px.
- **Do** keep the letterhead one 64px row down to 1101px and collapse the nav behind "Menú" below that.

### Don't:
- **Don't** round any corner, chart bars included.
- **Don't** use a coloured bar on one side of a box as an accent.
- **Don't** use shadows; use a rule.
- **Don't** use U+2212 or any non-ASCII minus in a money figure.
- **Don't** colour text blue unless it is a link or control, or use green, red or violet for decoration or brand.
- **Don't** draw the ruled pad anywhere except under the home screen's indications.
- **Don't** load chart code from a CDN; use the vendored Chart.js.
