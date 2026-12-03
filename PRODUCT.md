# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack

Python 3.11 + Django 5.2, PostgreSQL in production (SQLite in development and tests), server-rendered Django templates, Django admin for configuration. Hosted web app with login. Chosen with the user during brainstorming (approach A); see `docs/superpowers/specs/2026-12-03-backoffice-laboratorio-design.md` §4 and the plan in `docs/superpowers/plans/2026-12-03-backoffice-laboratorio.md`.

## Users

- **Yaco and Cande**, biochemists and owners of the lab. They are the day-to-day users, on a computer and on their phones away from the lab. On the computer they load the monthly files (CTB invoices, receipts, nomenclators), review margins and work through the differences inbox. On the phone they check balances, unpaid invoices and pending differences.
- No dedicated administrative user or external accountant has been confirmed.
- No special accessibility or experience needs were reported: normal computer literacy, coming from Excel.

## Product Purpose

**backlab** is the back office of a clinical biochemistry lab in Rosario that bills health insurers (obras sociales) through the CTB (Centro de Trabajo Bioquímico). It replaces two hand-built Excel workbooks (`assets/CTB MB LABORATORIO.xlsx`, `assets/LIQUIDACION YACO Y CANDE.xlsx`).

It reads the files the lab already receives, computes what each billed test should have cost, follows every invoice until it is fully paid, and shows margins per test and per insurer.

Success means:
- billing and payment errors by the CTB or the insurers are caught before the 60-day claim window closes;
- monthly loading takes less work than the Excel did.

## Positioning

It is built around the CTB's real files and pricing rules, not a generic lab or billing system:

- It reads the CTB's fixed-width `.TXT` invoices and payment-receipt PDFs.
- It prices each line as NBU units × the insurer's unit value on the service date. Each insurer has its own NBU version (2012, 2016, 2023, 2024 annex) plus per-test exceptions, all versioned.
- It reconciles the CTB's partial percentage payments, readjustments and debits against each invoice.

## Operating Context

**Monthly cycle.** The lab loads orders into SABio, the CTB's own system, which backlab does not replace. The CTB then sends one `.TXT` invoice per insurer per professional. Months later it pays through a receipt PDF: partial payments by percentage ("ABONA 95%", "ANT 97%"), then readjustments and debits, minus deductions.

**Referrals.** Some tests are sent to the referral labs Turner and CIBIC, which charge the lab. Turner's price list is a PDF that the lab replaces by hand when a new one arrives.

**Patient tracking.** Patients are tracked per CTB submission by authorization number, which appears as the order number in the invoices. For OSPAC, the last 6 digits are used.

**Domain terms (Spanish UI):** obra social, factura, recibo, prestación, U.B., NBU, nomenclador, autorización, orden, derivación, débito, reajuste, diferencia.

## Capabilities and Constraints

**Full scope:** `docs/superpowers/specs/2026-12-03-backoffice-laboratorio-design.md`.

**Data and access:**
- Stores patient health data, which is sensitive under Argentina's Ley 25.326. Login is required, HTTPS, daily backups, and change history.
- All users see and do everything; there are no roles.

**Interface:**
- Spanish (es-AR); currency shown as `$ 1.234,56`; dates as `dd/mm/aaaa`.
- Must work on phones as well as desktop, because the owners consult it on the go.

**Money handled by the lab:**
- Yaco and Cande are told apart only by who attended each patient; all money belongs to the lab.

**Out of scope:**
- Front-desk patient registration.
- Issuing invoices.
- Splitting payouts between people.
- OCR of scanned PDFs.

## Brand Commitments

- **Product name:** `backlab`.
- **Lab logo:** monochrome vector, `C:\Users\march\My stuffs\3D models\Laboratorio MB\logo_mb.svg`, outside the repo.
  - It must be **configurable** (uploaded or replaced from settings), not hard-coded.
  - The lab appears as "Laboratorio MB" in the user's file names and in "CTB MB LABORATORIO". The display name should be configurable too. *(Inferred; not confirmed.)*

## Evidence on Hand

**Real October 2026 data in `assets/`:**
- 8 CTB invoices (`.TXT`) and 1 receipt PDF.
- 4 NBU PDFs and the Turner nomenclator PDF.
- The CTB page with UB values per insurer.
- The two Excel workbooks.

These are the test fixtures. The verification figures are in spec §8 (for example, Federada closes 25 of 25 lines and PAMI closes 500 of 774).

**Missing samples (do not fabricate):**
- Turner statements (rendiciones) and CIBIC invoices.
- Invoices and receipts under Cande's professional number.

## Product Principles

1. **No money difference stays hidden.** Every detected discrepancy lands in one place and stays pending until someone resolves or dismisses it on purpose.
2. **The lab's own files are the source of truth.** Invoices override reference pages. The system proposes configuration (for example exceptions) from what the files show, and the user confirms it.
3. **History is never rewritten silently.** Prices carry a validity date and every change is audited, so past months keep their numbers.
4. **Loading is upload and review.** The monthly routine must be lighter than the Excel it replaces.
5. **Answers on the go.** The key questions work from a phone: what is owed, what is late, what needs a claim.
