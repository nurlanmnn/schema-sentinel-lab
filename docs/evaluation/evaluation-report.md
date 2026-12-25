# Evaluation report (draft, 2026-12-25)

This draft reports what we have measured so far against the targets in section 9 of the sponsor's
proposal. The full tables are in [results.md](results.md). The held-out test and all human timing
are still missing, so this is not the final report.

## Summary

| Sponsor metric | Target | Measured | Can we claim it? |
| --- | --- | --- | --- |
| Change classification | Above 95% on syntactic changes | 20/20 | On our own cases only |
| Impact site recall | Above 90% | 137/137 | On our own cases only |
| First-pass patch validation | Above 60%, no repair loop | 8/8 development cases; 11/15 attempts on 5 newer cases | Not yet. The held-out test decides this |
| Propagation time | Under 15 minutes | Slowest of 23 model attempts: 13.4 minutes | Yes, on our testbed and rented GPU |
| Human review time | Compare with the manual baseline | Not measured | No |
| Reproducibility | Every number with one command | One command for the 20-case benchmark | Partly. Model results need a GPU server |

## How we measured

- **Benchmark.** 20 schema changes that we wrote, with the affected lines listed by hand. We ran all 20
  again on 2026-12-25 using fixed recipes and no model. Every patch passed the build, unit tests,
  round trip and our independent checker in Python, TypeScript and C#.
- **Model.** Inkling 2 Mini under [decision 0045](../decisions/0045-locked-inkling-configuration.md). These
  are saved runs from 25 and 26 November 2026. We did not run the model again for this report.
- **Time.** From the pinned request to a validated patch. It includes detection, location, drafting and
  validation. It does not include human review.

## Findings

**Location finds the lines but also returns extras.** The tool found all 137 expected lines and 61
others, so 69% of the lines it returned needed attention. Enum changes were the noisiest: renaming or retiring a
value returned 14 extra lines for 4 real ones. We accept this because a missed line is worse than an extra one.

**Recall is not perfect outside the benchmark.** A separate set of small code snippets includes
deliberately hard cases. There the tool found 64 of 65 affected lines. The benchmark's 100% should not be read
as a guarantee.

**The unit change shows why a person is needed.** Changing speed from m/s to km/h is labelled `renaming`,
because by structure that is all it is. Followed blindly, that label would leave every value wrong by a
factor of 3.6. The tool also flags the changed comment for review. A person must read it and state the conversion.

**The model's failures were all on one kind of change.** On the five newer cases, with three attempts each:

| Kind of change | Validated |
| --- | --- |
| Rename, unsigned quantity, status to yes/no | 9/9 |
| Making a field optional (two cases) | 2/6 |

Two of the four failures reached the output limit. The other two failed validation. This is a pattern in a
small sample, not a proven rule.

**Time is inside the target, but not by much in the worst case.** The median development case took 3.1
minutes. The slowest newer attempt took 13.4 minutes, almost all of it waiting for the model. A slower
GPU could miss the target. The 10 to 20 seconds shown for fixed recipes used installed tools and warm caches.
A first run on a new machine will take longer.

## What these results do not show

- We wrote the cases, the expected answers and the checkers. They may share our mistakes.
- Most change categories have only one case. "100%" for such a category means one success.
- The 8 development cases helped shape the prompt. The 5 newer cases were written after the prompt was
  frozen, but our team had already seen them before Inkling was tested.
- The counted newer run was the third attempt. The first two hit server or harness failures. We kept those
  runs and list them in the [screening record](../patch-generation/model-screening-plan.md).
- The screening runs recorded a model file hash that matches no published file. The later locked run
  used the published file and got 8/8. The 11/15 has not been repeated with that file.
- A person wrote the meaning of every change. We have not tested the model working it out by itself.
- Confidence scores are the model's own guess. We have not checked them against results.

## Still to measure

1. The held-out cases, after an independent person approves them
   ([approval packet](../patch-generation/held-out-approval-packet.md)). This needs a GPU host.
2. Time for a person to make one change by hand ([kit](../patch-generation/manual-baseline.md)).
3. Time for a person to review one generated patch.
4. The repair loop on Inkling's own failures.

## Reproduce

```sh
python3.13 run_benchmark.py --local-codegen --output patchgen/evidence/my-benchmark
.venv/bin/python evaluation_report.py --benchmark patchgen/evidence/my-benchmark --output /tmp/my-results
.venv/bin/python -m patchgen.analysis_corpus --output patchgen/evidence/my-corpus
```

Add `--live` with one or more finished model runs to include model results. The raw model runs are kept locally
and are not in Git. [results.json](results.json) holds the figures taken from them.
