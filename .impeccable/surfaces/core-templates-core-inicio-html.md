---
version: 1
slug: "core-templates-core-inicio-html"
primary_target: "core/templates/core/inicio.html"
related_targets: ["core/templates/base.html"]
---

# Inicio (backlab)

**Mode:** Operate. **Build path:** code-led. **Chosen sketch:** `.impeccable/mocks/decision/assigned-r1.html` (the composition the build matches; the left column title is now "Para hacer hoy", without "Rp/").

## Audience and job
Yaco and Cande (lab owners). On desktop they review and act. On the phone they check:
1. how the month is going;
2. what was collected;
3. what is owed.

Within seconds they must know what to do today, and every figure must link to its source invoice or receipt.

## Anti-goals (confirmed)
- Hiding the problem.
- Numbers without a source.
- Being less dense and filterable than the Excel.
- Losing traceability of changes, for example UB value edits.

## Content
**"Para hacer hoy"** is a numbered indication list. Each indication has:
- a title;
- a source line (insurer, invoice, date);
- an amount;
- one action link.

It is fed by pending differences (grouped), invoices past the age limit, a missing month of invoices, and the closest claim deadline (shown as a violet stamp).

**Right-hand column:**
- *Cómo va el mes:* large invoiced figure; profit and margin; owed.
- *Qué se cobró:* last receipt lines, deductions and net.
- *Cómo paga cada una:* one line per insurer.
- *Cuánto nos deben:* table of invoice, invoiced, collected, balance and status.

**Below the fold:**
- Invoiced and margin by insurer.
- *Últimos cambios:* who changed what, old → new, with a link to the history.

## Charts (user request: "más visual")
1. **12-month chart.** Paired columns of invoiced and collected; current month marked.
2. **Insurer bars.** Horizontal bars of invoiced by insurer, all on one shared fixed scale, with margin % beside each.
3. **Debt by age.** A stacked bar with fixed buckets: 0–30, 31–60, 61–120, and more than 120 days.
4. **Last receipt.** A bar going settled → deductions → net.

Every chart:
- shows the exact value on hover or tap;
- opens the filtered table on click;
- has an equivalent data table;
- follows the dataviz skill.

## States
- **No invoices yet:** the list says "Subí las facturas de {mes}".
- **No receipt for the month:** "Todavía no se cobró nada de este mes".
- **No differences:** green stamp "Nada para reclamar".
- **More than 5 indications:** show 5 plus "ver las N".
- **Approximate cost:** profit is marked ≈.

## Responsive
- **Desktop:** 2 columns, as in the sketch.
- **Phone (360–430 px):**
  1. a one-line summary "N para hacer hoy · reclamo hasta dd/mm" that expands on tap;
  2. month figure and compact chart;
  3. last receipt;
  4. debt.

  No page-level horizontal scroll; wide tables scroll inside their container.

## Direction contract
**THESIS:** The home screen is a prescription: a numbered list of today's indications, signed and dated, beside the month's vital figures. It refuses the category's grid of equal KPI tiles.

**OWN-WORLD:**
- Night-blue letterhead band (#14243B) carrying the configurable lab logo and name, plus nav with counts.
- Cool pad paper ground (#FBFCFE); faint ruled lines (#E4ECF4) only under the indications column.
- Ink navy text; Public Sans throughout, tabular figures.
- Violet stamp (#5B3FA8) only for changed state and the claim deadline; green (#0F6E4E) for collected; red (#B3261E) for overdue or loss; action blue only on what can be pressed.
- Hierarchy by scale alone: one large figure per block.

**STORY:** They open it, see what needs doing today and how much is at stake, see the month and the money in and out, and click through to the invoice behind any figure.

**FIRST VIEWPORT:**
- 64 px letterhead with nav.
- Left column (~560 px): "Para hacer hoy" with date, and up to 5 numbered indications, each with its action. The stamp with the claim deadline and the last change sit at its foot.
- Right column: the month row (large invoiced figure, profit and margin, owed) with the 12-month chart; then the receipt and the per-insurer payment notes; then the debt-by-age bar over the debt table.

**FORM:** Recetario (prescription pad), position 5 of the grounded list. seed:5bb751b7dcf61309

**FINISH:** unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
