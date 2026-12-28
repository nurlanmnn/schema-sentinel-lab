# Decision 0049: several changes in one schema edit

Status: built on 2026-12-28, at the user's request. No model run has used it yet.

## Why

Real schema edits often change more than one field. Before this, the tool listed the changes and then stopped.

## Which edits are accepted

The detector accepts an edit as `multiple_changes` when all of these are true:

- Every change is a field rename, a field removal or a field type change.
- Each change is to a different field.
- No old field name is used twice, and no new name is the old name of another field. A swap of two names is refused.

Anything else keeps the old behavior: the changes are listed, and nothing is drafted. That includes added fields, because
an added field needs a rule for how the services should use it.

## How it works

1. **Locate:** the locator scans the code once for each change, then joins the results. A line that uses two changed
   fields appears once, with a reason for each.
2. **Check:** the adapter repeats the detection and the scan, and refuses records that do not match.
3. **Draft:** `patchgen/combined.py` finds the edits for each change in the original source, then merges them. Edits that
   overlap are refused.
4. **Validate and review:** the same gate and review as before. The dashboard lists every change.

The recipe gives each use of a renamed field a role: written to the message, read from the message, shown in the output,
or read from the request. In Python and TypeScript, the import evidence must prove that a read or write belongs to the
changed message. In C#, `entity` must have one meaning in the file. An unknown use stops the draft, and so does any place
outside a comment where the old name is left over. The request must say what happens to output names and request
names, because the schema cannot tell us.

## What was tested

| Case | Changes | Checks passed |
| --- | --- | --- |
| `telemetry-rename-pair` | Two renames | 24 of 24 |
| `telemetry-rename-precision` | A rename, and float to double | 33 of 33 |

Five wrong patches also run through the full gate, and all five fail. They include patches that handle only one of
the two changes, and one that builds correctly but still rounds the speed.

These two cases are not part of the 20-case benchmark, so its results stay comparable.

## Limits

- The recipe covers renames, and one type change: the telemetry speed from float to double. A removal inside a combined
  edit is detected and located, but has no recipe.
- It relies on the names our services use: `entity`, `request` and `fields`.
- The locked model can receive a combined edit, but we have not measured how well it does.
