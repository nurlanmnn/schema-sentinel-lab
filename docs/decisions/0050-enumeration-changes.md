# Decision 0050: more enumeration changes

Status: built on 2026-12-28, at the user's request. No model run has used it.

## Why

The sponsor's proposal warns about a wrongly mapped enumeration: nothing crashes, and the program shows the wrong thing.
Before this, the tool knew one value added, renamed or retired. It stopped at every other enumeration change.

## What it detects now

| Change | Category | Label | Why it matters |
| --- | --- | --- | --- |
| A value keeps its name and gets a new number, or two values swap numbers | `enum_value_renumbered` | breaking | Code still compiles, but old and new services read a different value from the same data |
| The enumeration type gets a new name | `enum_type_renamed` | renaming | The generated type name changes. In C#, the value names can change too |
| Several value changes in one enumeration | `multiple_changes` | the most serious one | Each change is listed on its own |

It still stops, and says so, when:

- a value is removed without reserving its name and number, a moved value's old number is not reserved, or a freed
  number is given to a new name (after a plain rename, the old name does not need a reservation);
- the default value (0) changes, or a value's options change;
- values are moved, renamed or removed in an enumeration where two names share a number;
- unchanged values are only put in a different order;
- one edit changes two enumerations, or an enumeration and a field.

## Drafting a patch

Finding an enumeration change does not say what the services should do with it. So the general path stays blocked, and
only three written policies can draft a patch, each for one exact schema and source version.

| Case | Policy | Checks passed |
| --- | --- | --- |
| `inventory-state-renumber` | Move QUARANTINED from 1 to 2, and still understand old data that holds 1 | 84 of 84 |
| `inventory-state-type-rename` | Rename `StockState` to `StockCondition`, and change nothing else | 84 of 84 |
| `inventory-state-expansion` | Rename one value and add two | 84 of 84 |

C# removes the start of a value name only when it matches the type name. After the type rename, `Quarantined` becomes
`StockStateQuarantined`, so the C# code needs more edits than the schema suggests.

Four wrong patches also run through the full gate, and all four fail. One of them compiles and gives two states the
same label.

These cases are not part of the 20-case benchmark, so its results stay comparable.

## Limits

- It does not read a separate enumeration table. The sponsor has not said if one is needed, or what it looks like.
- Lines are found by name only. The tool cannot prove that a line uses the changed enumeration, so it returns extra lines.
- The schema cannot show that a value kept its number but changed its meaning. The tool calls that a rename, and a person
  must check it.
