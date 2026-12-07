# Data centre demand model: working rules for Claude

Renewmap data-centre pipeline tracker and a monthly, scenario-based NEM electricity-demand
forecast (low / medium / high), calibrated to AEMO metering (QED) and benchmarked against
Oxford Economics / AEMO ESOO 2026.

## Read first

- `HANDOFF.md` "Start here" and section 7 (constraints and user steers) before any model work.
- `README.md` for how each script runs; `KNOWN_ISSUES.md` for everything open; `EVIDENCE.md`
  for the sources behind each assumption. History is in git.

## Skills (`.claude/skills/`)

Use the matching skill for recurring work: `quarterly-review`, `apply-review-decisions`,
`benchmark-update`, `model-change`, `snapshot-refresh`.

## Rules

- Never print or commit the Renewmap API key. Do not commit unless asked.
- The user decides in the review workbook's "Your actions" sheet or in chat; never ask them
  to edit CSVs. Asks: short, ranked by FY27-29 effect, each with a recommendation.
- Test model changes on scratch copies first; check every steer in `HANDOFF.md` section 7;
  ask before large code changes. Say plainly when a lever is our own invention.
- Keep file formats: `manual_overrides.csv` and `data/review_*.csv` are UTF-8 with BOM and
  CRLF; `capacity_phases.csv` is LF, no BOM; `assumptions.json` round-trips with
  `json.dumps(obj, indent=2)` + newline. Edit with Python's `csv` / `json`.
- After any input change: `python regenerate_all.py` (tests must pass), then update
  `HANDOFF.md` and `KNOWN_ISSUES.md` (close what is done, add what is left open).
- The user often has workbooks open in Excel: never kill Excel; copy rather than move locked
  files, and rerun a step once the file is closed.
- Long Bash heredocs containing quotes get mangled here: write scratch Python to the
  scratchpad with the Write tool and run it.
