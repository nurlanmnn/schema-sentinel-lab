# User guide

We compare Protobuf schema versions, locate possible runtime impacts, draft edits,
and validate them in a detached Git worktree. We export a review page.
Our testbed has small Python, TypeScript and C# runtimes.
See the [installation guide](installation-guide.md) before running commands.

We support bounded changes in this testbed. We do not infer business meaning
from a rename, promise whole-program impact coverage, or merge approved patches.
Deterministic recipes make no model requests. Model generation is a separate run.
Validation and human approval are separate steps.
Run commands from the repository root. On Windows, use the interpreter paths
in the installation guide. Every output directory below must be new. Demos,
benchmarks and model validation share ports 8000–8002. Run them one at a time,
only when those ports are free.

## Walk through one change

We use the telemetry rename throughout this example. Field 2 changes from
`speed_mps` to `ground_speed_mps`. The fixture requires float32 meters per
second, the strict threshold above 30.0 m/s, and unchanged producer wire bytes.
The observation key becomes `ground_speed_mps`. Entity behavior stays unchanged.

First, inspect detection and impact location:

```sh
.venv/bin/python explain_change.py --fixture telemetry-speed-rename
.venv/bin/python explain_change.py --fixture telemetry-speed-rename --json
.venv/bin/python explain_change.py --list
```

The first command prints the commit, intended behavior, events and candidates.
The second prints detector and locator JSON. Neither drafts edits or starts services.
Without `--fixture`, this script also selects `telemetry-speed-rename`.

Next, draft and validate the same change:

```sh
python3.13 run_demo.py --case telemetry-rename --output patchgen/evidence/reviewer-telemetry
```

This selects a deterministic rename recipe. It installs dependencies, generates
bindings, builds and tests the runtimes, and runs the independent telemetry
checker. That checker has 24 runtime cases for this rename. No model is called.
Add `--local-codegen` only after installing the optional pinned tools.
Without `--case`, `run_demo.py` selects the different `utf8` case.

On success, `demo-report.json` and the pipeline report say `validation_passed`.
The console prints the review path with `(human decision pending)`.
We inspect these files under `patchgen/evidence/reviewer-telemetry/`:

| Path | What we read |
| --- | --- |
| `demo-report.json`, `demo.log` | Bootstrap outcome, versions, revision, timing and subprocess output. |
| `run/request.json` | Source commit, old/new schema and intended behavior. |
| `run/detector.json`, `run/locator.json` | Classification, semantic flags, scanned files, hashes and candidate sites. |
| `run/measurement.json` | Classification and impact scores against this case's reference inventory. Written only when a reference exists. |
| `run/input.json`, `run/provenance.json` | Checked patch-generator request and adapter evidence. |
| `run/report.json`, `run/generation.log` | Pipeline outcome and generator process output. |
| `run/proposal/proposal.json`, `run/proposal/proposal.patch` | Proposed edits, rationale, confidence and assumptions. |
| `run/proposal/report.json`, `run/proposal/validation.log` | Proposal outcome and validation commands/results. |
| `run/proposal/telemetry/` | `report.json`, `expected.json`, `python.json`, `typescript.json`, `csharp.json`. |
| `run/proposal/validated.patch` | Complete passing patch, including regenerated bindings and any trusted test migration. |
| `run/source/`, `run/proposal/workspace/` | Detached source and application worktrees. |
| `review/` | `index.html`, `manifest.json`, `review.css`, `review.js`, and copied evidence under `artifacts/`. |

Failures may stop before some files appear. Review `validated.patch`;
`proposal.patch` excludes later binding generation or test migration.

## Review in the dashboard

```sh
.venv/bin/python -m pip install -r dashboard/requirements.txt
.venv/bin/python run_dashboard.py
```

Open `http://127.0.0.1:8080`. Pick a change, read each language's diff and checks,
enter your name, then approve or reject each language. The
[dashboard notes](patch-generation/dashboard.md) explain what is saved and what is refused.
The next section covers the older single-run page, which needs no extra packages.

## Open one exported review and record a decision

We serve the exported bundle locally in another terminal:

```sh
.venv/bin/python -m http.server 8765 --bind 127.0.0.1 --directory patchgen/evidence
```

Open `http://127.0.0.1:8765/reviewer-telemetry/review/index.html`.
We read the intended behavior, exact revision, proposal mode, complete patch
and linked evidence. Enter a reviewer name and reason. Check
`I reviewed the complete patch and the retained evidence.` Then choose
`Export approval` or `Export rejection`. Approval is disabled unless validation
passed. The page downloads `review-decision.json`; it does not apply code.

We verify that file against the unchanged bundle. Replace the decision path
below with its actual saved location:

```sh
.venv/bin/python -m patchgen.review verify --bundle patchgen/evidence/reviewer-telemetry/review --decision /absolute/path/to/review-decision.json
```

Success prints JSON with `status: "verified"` and the decision. Verification
checks manifest identity, artifact hashes, source identity and approval eligibility.
Keep the decision with the bundle. It is self-reported and does not authenticate
the reviewer. The static page does not become an approval database. Stop the
local server with Ctrl+C when finished. See [review details](patch-generation/review.md).

## Read the analysis and validation results

We match fields by wire number. `events` describes recognized changes.
`unsupported` lists changes the detector cannot fully handle. Detector `complete`
means one supported event, no unsupported changes, and nonempty intended behavior.
Other results are `partial`; `structural_status` explains why.

| Compatibility | Meaning in the detector |
| --- | --- |
| `breaking` | Existing code, wire data or JSON can stop working. |
| `renaming` | Wire bytes stay unchanged; generated names or JSON names change. |
| `safe-additive` | Existing code and data retain their behavior under the classified change. For example, readers accept either packed encoding. New enum values can still need consumer logic. |
| `semantic-only` | Only documented meaning in comments changed; no structural event was found. |

Overall compatibility uses the most severe event label. It is `unknown` when
anything is unsupported, and `none` when neither structure nor comments changed.
`semantic_review: true` means comments changed. We inspect `comment_changes`
and resolve units, frames or meaning ourselves. The code does not infer them.
A comment-only result is still `partial`, not permission to generate a patch.

Impact positions use 1-based inclusive line spans and include reasons.
Plain candidates mean “inspect here.” `[bound]` adds evidence tying a use to a
generated type. `[bound, must edit]` marks a required reference. Python and
TypeScript have bounded binding analysis; C# sites remain syntax candidates.
Locator `complete` means its declared scan finished without recorded issues.
It does not prove that every affected use was found.

We distinguish these outcomes:

| Status or mode | How we use it |
| --- | --- |
| `adapted` | Analysis was checked and input prepared; generation may not have run. |
| `rejected`, mode `analysis_rejected` | An analysis gate blocked generation. Generation and validation are `not_run`; exported review permits rejection only. |
| `failed` | Inspect the report error and logs. This is not a passing proposal. |
| `no_change`, `needs_clarification` | Generator outcomes that stop without a validated patch. |
| `applied_unvalidated` | Generator applied a proposal without running validation. This is not approval eligible. |
| `validation_passed` | All selected validation gates passed. Human review is still pending. |

Validation regenerates bindings, runs `run_local.py` builds, unit tests and
round-trip checks, then the selected independent behavior checker. Confidence
is a subjective estimate, not a calibrated probability of correctness.

## Run the authored benchmark

```sh
python3.13 run_benchmark.py --local-codegen --output patchgen/evidence/reviewer-benchmark
```

We install the pinned local tools first, or omit `--local-codegen` to use remote
Buf generation. This runs 20 authored migrations sequentially using deterministic
recipes. Read `manifest.json`, `summary.json`, `summary.md`, each case's `.log`,
and each case's demo/review folder. Metrics include classification accuracy,
impact recall, extra sites and validation rate. Missing measurements count as
zero matches and incorrect classification; planned cases stay in denominators.
`completed` means the suite finished, not that every patch passed. The exit code
is nonzero unless all cases passed. These are not model-success measurements or
human review times. See the [manual baseline guide](patch-generation/manual-baseline.md)
for the separate human comparison workflow.

## Locked model run and repair

We first install local code generators and configure the
[self-hosted server and tunnel](patch-generation/selfhosted-amd-inkling.md).
Both commands below use local generation automatically:

```sh
.venv/bin/python -m patchgen.live_suite --locked --full-benchmark --output patchgen/evidence/reviewer-locked
.venv/bin/python -m patchgen.repair_suite --source patchgen/evidence/reviewer-locked --output patchgen/evidence/reviewer-repair
```

`--locked` selects [decision 0045](decisions/0045-locked-inkling-configuration.md):
self-hosted `inkling-2-mini-q8_0` with `candidate_semantic_blocks`, temperature 1.0,
seed 0 and reasoning effort `high`. We must omit `--model`, `--backend` and
`--strategy` with this flag. Changed prompt fingerprints also fail.
`--full-benchmark` records the full benchmark plan but generates only the eight
model-eligible cases. We read `summary.json` for exclusions and per-case outcomes.

Repair requires a completed one-shot locked suite with unchanged prompts.
It uses filtered diagnostics and previous responses for at most two rounds per
repairable failure. `--max-rounds 1` limits it to one. It stops a case on success.
Read `first_pass_validated`, `validated_within_rounds` and per-case attempts in
the repair `summary.json`. Repaired passes remain separate from first-pass passes.
See the [repair protocol](patch-generation/repair-loop-plan.md) and
[held-out evaluation plan](patch-generation/held-out-plan.md) for evaluation scope.

## Add a change case and understand the limits

We can add `patchgen/fixtures/<name>/runtime-input.json` using an existing fixture.
Supply an exact 40-character `source_revision`, `change` with `id`, `schema_path`,
`old_schema`, `new_schema`, and explicit `intended_behavior`. The old schema must
match that commit. Inspect it with `.venv/bin/python explain_change.py --fixture <name>`.
For analysis and adapter output, run `.venv/bin/python -m patchgen.pipeline --fixture patchgen/fixtures/<name>/runtime-input.json --output patchgen/evidence/new-case-analysis`.

This does not register a demo, benchmark or policy; those have explicit lists in code.
Reference scoring reads
`patchgen/reference/<change-id>/expected.json` after analysis when present.
We need a matching policy, independent oracle, ground truth and tests for a new capability.
We analyze one schema file and tracked runtime sources. Generated code, tests
and external libraries are outside the locator scan. Imports, dynamic access and
receiver identity have bounded coverage. Some events need explicit case policies.
Detached worktrees are not a hostile-code sandbox. Finite checks do not prove
production, mixed-version or arbitrary semantic safety.
