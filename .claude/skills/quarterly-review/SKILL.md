---
name: quarterly-review
description: Run the quarterly near-term project review for the data centre demand model - regenerate, build the review list, send research agents over the top FY27-29 exposure projects, verify their quotes, write proposals with Claude's recommendation, and hand the user a short ranked decision list. Use when the user asks for the quarterly review, an "agent pass" or "first pass" on projects, or when issue I004/I005-style scheduled items fall due (new AEMO QED quarter, results season).
---

# Quarterly near-term review

Goal: keep FY27-FY29 timing defensible against AEMO metering and Oxford by checking the
projects that drive new load in those years. The agent's value is **verification and
surfacing judgement calls**; operators rarely publish energisation dates, so expect few
date changes (pilot, Dec 2026: 36 rows, 1 date proposal).

Read `HANDOFF.md` "Start here" and section 7 (constraints) before starting.

## 1. Regenerate and build the list

```powershell
python regenerate_all.py          # tests, forecast, charts, drivers, workbook, QED fit, review list
```

If a new QED quarter or results season is the trigger, run the `benchmark-update` skill
first. The review builder imports any decisions already typed in the workbook before it
rebuilds, so it is always safe to rerun. Note the printed top 10 and any `PROBLEM:` lines
(projects with no `data/review_notes.csv` entry).

## 2. Pick the projects

Take the top ~10 by FY27-29 exposure from the "Timing review" sheet (tiers A then B), plus:
- projects flagged by open issues in `data/review_issues.csv` owned by Claude whose `due`
  has passed or whose trigger has happened (e.g. results published);
- `PROBLEM:` projects with no review notes (draft notes for them in the same pass).

Skip projects whose `data/review_notes.csv` `next_check` says nothing new can appear yet.

## 3. Research pass (subagents)

Split the projects across 2-3 parallel `general-purpose` agents (Sonnet is enough; the
pilot used two). Each agent is **research only**: it must not edit repo files. Give each
agent, per project: the identity (`id:<uuid>`), name, the current phase rows from
`data/capacity_phases.csv` (MW, date, status, source, notes), the `review_notes.csv` row
(evidence basis and `next_check`), and these instructions:

- Answer the `next_check` questions first, then look for anything newer than the
  evidence date: operator / developer releases and results presentations, NSP connection
  or substation notices, planning portal documents (NSW Major Projects portal works;
  Victorian planning register pages return HTTP 403 to agents - report "not accessible"),
  trade press (DCD, w.media, itnews), trackers (Baxtel, datacentermap).
- For every finding return one row with: `project`, `phase`, `change_type` (`date`,
  `mw`, `split` (phase split), `status`, `evidence only`, `no change`, `needs human`,
  `recheck (Claude)`; only `date`, `mw`, `split`, `status`, `needs human` and
  contradicted `evidence only` rows reach the user's "Your actions" sheet - see
  `build_near_term_review.py`), `field`, `current_value`, `proposed_value`, `evidence_rung`
  (1-6, ladder below), `source_url`, `source_title`, `source_date`, **verbatim** `quote`,
  `existing_evidence_check` (`confirmed` / `partly` / `contradicted` / `not accessible`),
  `confidence` (low / medium / high), `rationale`, `fy27_29_direction`.
- Never invent a date or MW. Year-only tracker listings are rung 4 at best and do not
  override a more specific model date. Say plainly when nothing new was found.

Evidence ladder (`LADDER` in `build_near_term_review.py`): 1 metered / energised;
2 physical milestone; 3 contract; 4 developer-stated or tracker date; 5 DA approval only;
6 status default.

## 4. Verify and recommend (Claude, not the agents)

- Spot-check quotes: open the source (or the local PDF in `temp_docs/` with `pdftotext`)
  and confirm the verbatim text and date for every row that would change the model and
  every `contradicted` row. Drop or downgrade rows whose quote cannot be found.
- Estimate the FY27-29 effect of each proposed change (a scratch forecast run as in the
  `model-change` skill when it is more than trivial).
- Write `claude_recommendation` starting with one of: `DECIDE`, `ACCEPT or REJECT`,
  `OPTIONAL`, `NO ACTION`, `NO CHANGE`, then one or two plain sentences. Route anything an
  agent or Claude can do itself to Claude's own list instead of asking the user.

## 5. Record

- Append rows to `data/review_proposals.csv` with a new ID letter for this cycle (the pilot
  used `A-xx` and `B-xx`; continue with `C-`, `D-` ...), `researched_on` = today, and
  `identity` as `id:<uuid>`. Leave `decision`, `decision_note`, `decided_on`, `applied_on`
  blank.
- Update `data/review_notes.csv` (evidence basis, detail, date, flags, `next_check`) for each
  researched project; add rows for new projects.
- Add follow-ups to `data/review_issues.csv` (next free `Ixxx`, owner Claude or You,
  `due` where scheduled). Close issues this pass resolved.
- Keep file formats: these CSVs are UTF-8 **with BOM and CRLF**; edit with Python's `csv`
  module (write `﻿` + `lineterminator="\r\n"`), never by hand in a way that changes the
  other rows.

Then rebuild: `python build_near_term_review.py`.

## 6. Hand over

The user reads only the workbook's **"Your actions"** sheet
(`outputs/near_term_review/near_term_review_list.xlsx`) or a chat summary. Never ask them to
edit CSVs. In chat give: the number of rows researched, then only the decisions that move
FY27-FY29, ranked by effect, each with Claude's recommendation in one line. Tell them to pick
from the yellow "Your decision" drop-down (and "Your note"), save, and say when done; then
run the `apply-review-decisions` skill. Add a short dated entry to `SESSION_LOG.md` and update
`HANDOFF.md` "Start here" open items.
