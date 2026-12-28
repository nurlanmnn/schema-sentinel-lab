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

**Random messages found a data-loss bug that our written cases missed.** On 2026-12-25 we sent
309,000 random messages through the Python, TypeScript and C# services, using the current schemas. All
three agreed on every one. To get there, we first had to set aside a few kinds of input on which they
disagree. One of these matters for migrations.

When a field is widened from `int32` to `int64`, updated senders can start sending numbers of 2^35 (about
34 billion) or more. A TypeScript service still on the old schema misreads their length:

| Old service receives | Python and C# | TypeScript |
| --- | --- | --- |
| Quantity 2^42 + 5 | Read every other field | Rejects some messages, depending on what follows |
| Quantity 2^49 + 67 on a quarantined item | Read it as quarantined, not in stock | Loses the quarantine, says in stock, and gives no error |

No old service can hold such a quantity: all three keep only the low 32 bits, here 5 and 67. The difference is that
TypeScript can also lose other fields. The cause is protobufjs 7.6.6, the library version we pin. Version
8.8.1 read the same number sizes correctly in a direct test. We kept 7.6.6 because the results above were
measured with it.

Two lessons follow. Update every TypeScript reader before any sender uses the larger values. And passing our
migration checks does not prove a gradual rollout is safe, because they update all three services together.
The next finding measures that. The other differences are in the [random-input guide](../random-inputs.md).

**Half of our 20 changes cannot be rolled out in just any order.** We ran the old and new services against each
other for every benchmark case ([full table](mixed-versions.md)):

| Rollout | Cases |
| --- | --- |
| Any order works | 10 |
| Update every reader first | 3 |
| Update every sender first | 1 |
| Cannot be mixed: both directions give wrong answers | 6 |

The tool's compatibility label does not tell a reviewer this. Three changes are labelled `safe-additive`, and for
two of them an old service gave a wrong answer about a new message: it called a fully reserved item available, and
a released item unavailable. The unit change is labelled `renaming` and gave wrong speeds in both directions. In
124 of 441 readings the answer was wrong or missing. Only 2 of those gave an error.

## What these results do not show

- We wrote the cases, the expected answers and the checkers. They may share our mistakes.
- Most change categories have only one case. "100%" for such a category means one success.
- The 8 development cases helped shape the prompt. The 5 newer cases were written after the prompt was
  frozen, but our team had already seen them before Inkling was tested.
- The counted newer run was the third attempt. The first two hit server or harness failures. We kept those
  runs and list them in the [screening record](../patch-generation/model-screening-plan.md).
- The screening runs recorded a model file hash that matches no published file. The later locked run
  used the published file and got 8/8. The 11/15 has not been repeated with that file.
- A second locked run on an NVIDIA GPU got 7/8, not 8/8. One C# patch did not compile. The score varies between
  runs, so 8/8 should not be read as a fixed rate ([decision 0047](../decisions/0047-nvidia-host-for-the-locked-model.md)).
- A person wrote the meaning of every change. We have not tested the model working it out by itself.
- The random messages use the current schemas, not the ones each migration produces. They do not cover
  Pub/Sub.
- The old and new version test uses a few hand-written messages per case. It shows that a rollout order fails. It cannot
  prove that one is safe.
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

For the random messages, build the services with `python3 run_local.py test`, then run this with seeds 21, 22
and 23. It also checks the two TypeScript cases above.

```sh
.venv/bin/python -m random_inputs.check --seed 21 --count 50000 --relay-count 3000
```

For old and new versions together, use the benchmark output from the first command:

```sh
.venv/bin/python -m mixed_versions.check --benchmark patchgen/evidence/my-benchmark
```

Add `--live` to the `evaluation_report.py` command with one or more finished model runs to include model results. The raw model runs are kept locally
and are not in Git. [results.json](results.json) holds the figures taken from them.
