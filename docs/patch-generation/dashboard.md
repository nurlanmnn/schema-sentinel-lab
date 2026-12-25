# Review dashboard

A local page for reviewing finished runs. It lists every run under `patchgen/evidence/`.

```sh
.venv/bin/python -m pip install -r dashboard/requirements.txt
.venv/bin/python run_dashboard.py                      # http://127.0.0.1:8080
.venv/bin/python run_dashboard.py --evidence <folder>  # another evidence folder
```

It needs Python 3.13 and Node.js 22 or newer. The first start installs the page's packages and
builds it. Later starts reuse the build unless its source changed.

## What a decision means

- Python, TypeScript and C# are approved or rejected separately. The change is approved only
  when all three are. One rejection rejects it, and needs a reason.
- A patch that did not pass validation can only be rejected.
- If a schema comment changed, such as a unit, the reviewer must confirm they checked it.
- Before saving, `patchgen/review.py verify` checks the exported evidence, and the dashboard
  checks that the files it displayed are the same bytes. If either differs, nothing is saved.
- If the evidence changes later, earlier decisions stop counting and the page says so.
- Nothing is applied or merged. Names are typed in, not authenticated.

Decisions are saved in `<evidence folder>/.dashboard/`, one JSON file per change, with the full
history including undone decisions. `active_seconds` is the time the change was on screen and in
use. It stops after a minute without input. It is a rough measure of review time, not a timed study.

## What the page shows

The patch, checks and test values come from the run's own files. A check is shown as passed only
when the log shows the launcher moved on to the next step. Checks that were never reached say so.
"Show nearby lines" adds the unchanged lines around an edit. Generated code is under the three
languages.

Above the approvals, the page shows how to roll the change out: any order, readers first, senders first, or not
gradually. The advice comes from [measured results](../evaluation/mixed-versions.md), never from the schema or the
label. It appears only when this exact patch was tested. Any other patch says "Rollout not tested". The advice does
not block an approval.

"Start a run" runs `run_demo.py` with a fixed recipe, one at a time, on ports 8000 to 8002.
It never calls the AI model.

## Packages

Versions are pinned in `dashboard/requirements.txt` and `dashboard/web/package-lock.json`. The
[inventory](../licenses/dashboard/inventory.json) lists every package and license. The page ships
React and Scheduler (MIT) and two fonts (OFL-1.1). `lightningcss` (build only) and `certifi` (tests
only) use MPL-2.0. We use both unmodified and ship neither.
