# Design: review dashboard

Three languages, three colors, one approval. Python is yellow, TypeScript is coral, C# is mint.
Each language's line runs from its row to the approval count and fills when a person approves it.

## Color

| Token | Value | Job |
| --- | --- | --- |
| `--indigo` | `#1b1f6b` | Changes list, main buttons |
| `--cobalt` | `#3a45e0` | Page header, selected change |
| `--yellow`, `--yellow-pale` | `#ffc928`, `#fff6d6` | Python; also "Start a run" |
| `--coral`, `--coral-pale` | `#ff7a59`, `#ffe9e2` | TypeScript |
| `--mint`, `--mint-pale` | `#5fe0b4`, `#dff9ef` | C# |
| `--red` | `#a8152c` | Rejecting, missing input |
| `--ink` | `#15163a` | Text |

Language colors never mean pass or fail. Every state is also written in words.

## Type

Bricolage Grotesque for everything except code. Source Code Pro for code only. Sentence case.
Names of changed fields are the largest text on the page.

## Rules

- Full strong color marks the exact changed words in code. Removed words are struck through.
- A thin line is undecided, a thick line is approved, a dotted line is rejected.
- Lists, forms and buttons stay standard. The lines are the only signature.
- Rollout advice sits above the approvals. A problem is white on indigo, everything else is on pale indigo.
- Motion shows a state change only, and is off when the system asks for reduced motion.
- No cards inside cards, no labels above headings, no decorative icons or gradients.

Source of truth: `dashboard/web/src/styles.css`.
