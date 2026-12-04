---
name: apply-review-decisions
description: Import and apply the user's near-term review decisions for the data centre demand model - read the "Your decision" choices from the review workbook (or chat), turn each into edits to capacity_phases.csv / manual_overrides.csv / review CSVs, regenerate, check the steers and report the TWh effect. Use when the user says their decisions are in, they have filled in the workbook, or they give review decisions in chat.
---

# Apply review decisions

## 1. Import

```powershell
python import_review_decisions.py --dry-run   # preview
python import_review_decisions.py
```

It copies only cells the user changed since the build (it compares against hidden
"(generated ...)" columns and `outputs/near_term_review/.decision_import_state.json`) into
`decision` / `decision_note` / `decided_on` of `data/review_proposals.csv` (refs `A-xx`)
and `data/review_issues.csv` (refs `Ixxx`). If the workbook was open in Excel, the builder
may have written a timestamped copy; the importer reads all of them, oldest first. Decisions
given in chat: write them into the same columns yourself.

List every row with a `decision` and no `applied_on` (proposals) or still `open` (issues).

## 2. Interpret

Proposals:
- **agree with Claude** - apply `claude_recommendation`.
- **keep model as is** - no model change; still set `applied_on`.
- **other (see note)** - follow `decision_note`. If the note gives a new source (the user
  often does, e.g. an operator page), open it, quote it in the phase `source` / `notes`, and
  if the note leaves a choice open (e.g. where in a window to put a date) choose the
  plainest reading and say which in the report ("mid-window, even spacing is our
  assumption").
- **defer** - leave open, no `applied_on`.

Issues: **done (see note)** - close (`status` closed, `closed` today, `resolution` from the
note, carrying out any follow-up it implies); **drop** - close with resolution "dropped by
user"; **defer** - leave open.

If a decision is ambiguous or conflicts with a steer in `HANDOFF.md` section 7, ask before
applying that one; apply the rest.

## 3. Apply

- Timing / MW / status of a phase: edit `data/capacity_phases.csv` (UTF-8, **LF, no BOM**;
  dates `D/MM/YYYY`). Append to the row's `notes`:
  `Re-timed <D Mon YYYY> (review <ref>): <old> -> <new>, <reason>.` and add the new source
  to `source`.
- Project-level fields (capacity, basis, dates, maturity, segment): `data/manual_overrides.csv`
  (UTF-8 **with BOM, CRLF**). `project_status` there is context only and never applied: to
  treat a Construction project as Development, add an undated `planned` phase covering it.
- Set `applied_on` = today on each applied proposal (including "keep model as is").
- Use Python's `csv` module and preserve each file's BOM and line endings; diff afterwards
  (`git diff --stat`) to confirm only the intended rows changed.

## 4. Regenerate and check

Record medium / low / high from `outputs/forecast_fy25_fy36/annual_totals.csv` before
applying, then:

```powershell
python regenerate_all.py
```

Check against `HANDOFF.md` section 7: QED fit unchanged (`check_qed.py`), low FY30 not
below ESOO Slower Growth (issue I006), FY30 not below Oxford in any scenario, ordering
low < medium < high every year.

## 5. Report and record

Tell the user, briefly: what was applied, what stayed open, and the effect in TWh for
FY27-FY30 and FY36 (medium, plus low/high where they moved), and whether every steer still
holds. Then update `HANDOFF.md` ("Start here": state, results table in section 2, open
items) and add a dated entry to `SESSION_LOG.md`. Do not commit unless asked.
