# Test plan and results (draft, 2026-12-28)

This document says what we test, how, what must pass, and what happened. It covers the "test plan and results"
item in section 7 of the sponsor's proposal. The held-out model test and all human timing are still missing, so
it is not final.

**Status in one line:** the automated checks pass, with one known location miss in the harder snippets. The model passed
8 of 8 development cases on one machine and 7 of 8 on another. The test that decides the model target has not been run.

## 1. What is tested

| Part | What must be true |
| --- | --- |
| Testbed | Python, TypeScript and C# services read the same message the same way |
| Change detector | Every schema change is classified correctly, or the tool stops and says why |
| Impact locator | Every affected line is found. Extra lines are allowed; missed lines are not |
| Patch generator | The model may edit only what it was asked to edit, and unusable answers are rejected |
| Validation gate | A wrong patch does not pass |
| Review dashboard | Nothing counts as approved until a person approves all three languages |

**Not in scope:** real STE data, DIS and HLA, C++, and speed under heavy load. All test data is made up and public.

## 2. Test levels

| ID | Level | What it does | Needs |
| --- | --- | --- | --- |
| T1 | Unit and integration tests | Checks each part, including bad input and tampered evidence. A few tests build and start the real services | T2 tools, code generators |
| T2 | Build and round trip | Builds all three services and sends 4 messages Python → TypeScript → C# | Node.js, .NET 8 |
| T3 | Random messages | Sends the same random messages to all three services and compares every answer | T2 build |
| T4 | Benchmark | Runs 20 schema changes from detection to validated patch, using fixed recipes and no model | T2 tools, code generators |
| T5 | Harder snippets | Runs detection and location on small examples chosen to be difficult | Python packages, Buf |
| T6 | Old and new together | Lets services from before and after each change read each other's messages | T4 output |
| T7 | Model, development cases | The locked model writes the patches for the 8 cases it can be asked to do | GPU server |
| T8 | Model, newer cases | The same, on 5 cases written after the prompt was frozen, 3 attempts each | GPU server |
| T9 | Model, held-out cases | The same, once only, on sealed cases approved by an independent person | GPU server, evaluator |
| T10 | People | Times a person making a change by hand, and a person reviewing a patch | Participants |

### How a patch is judged (T4, T7, T8, T9)

A patch passes only if all of these pass, in this order:

1. It applies cleanly to a separate copy of the pinned source, together with our test changes for that case.
2. The edited Python has no syntax errors, and the Protobuf code regenerates.
3. All three services build.
4. The testbed unit tests pass.
5. The round trip passes.
6. A separate checker that we wrote, not the model, sends encoded messages and checks the values and decisions each
   service reports.
7. For pub/sub cases, every subscriber receives the message correctly, and a damaged message is rejected.

The checker's expected answers are never shown to the model.

We also test the checker itself. Each of the 5 newer cases has one correct patch, which must pass, and three
wrong patches, which must fail.

## 3. Sponsor requirements and their tests

The IDs are ours. The text is shortened from sections 4.1 and 9 of the proposal. The
[requirements specification](../requirements.md) splits these into smaller requirements.

### Minimum viable product

| ID | Requirement | Tests | Result |
| --- | --- | --- | --- |
| R1 | Three runtimes in two or more languages, one data model | T2, T3 | Pass |
| R2 | Simple pub/sub with a schema-defined message | T1 (`test_pubsub`), T4 (the three `pubsub` cases) | Pass |
| R3 | Classified, machine-readable change list | T1 (`test_detector_boundaries`, `test_compatibility`), T4, T5 | Pass for the changes we support. Some enumeration changes, separate enumeration tables and added fields in edits with several changes are not supported |
| R4 | Impact locator that uses syntax, not text search | T1 (`test_pipeline`, `test_python_bindings`, `test_typescript_bindings`), T4, T5 | Pass, with one known miss in T5 |
| R5 | Model drafts each edit, with a reason and a confidence score | T1 (`test_generator`, `test_anchor_edits`), T7, T8 | Pass. Confidence must be a valid number, but we have not checked it against results |
| R6 | Every patch compiles, passes unit tests and passes a round trip | T4, T7, T8 | Pass. The gate has rejected real model mistakes |
| R7 | Dashboard with diff, test result and approve or reject per runtime | T1 (`test_dashboard`, `test_review`) | Pass on made-up runs. No timed human review yet |
| R8 | At least 20 change cases with known answers | T4 | Partly. We wrote all 20. None of the sponsor's 3 to 5 cases is included yet |

### Success metrics

| ID | Metric and target | Tests | Result |
| --- | --- | --- | --- |
| M1 | Classification above 95% on syntactic changes | T4 | 20/20 on our own cases |
| M2 | Impact site recall above 90% | T4, T5 | 137/137 in T4 and 64/65 in T5, on our own cases |
| M3 | First-pass validation above 60%, no repair | T9 decides | **Not decided.** Development 8/8 and 7/8; newer cases 11/15 |
| M4 | Under 15 minutes for one change | T7, T8 | Met on our testbed. Slowest of 23 attempts on the AMD machine, failed ones included: 13.4 minutes |
| M5 | Human review time against the manual baseline | T10 | **Not measured** |
| M6 | Reproduce every number with one command | Section 6 | Partly. One command per test level; the model tests need a GPU server |

## 4. When a test level counts as passed

| Level | Pass rule |
| --- | --- |
| T1, T2 | Every test passes |
| T3 | No difference between services, except six [known kinds](../random-inputs.md), which are tested separately and must stay as recorded |
| T4 | 20/20 validated and no expected line missed |
| T5 | No change of result without an explanation |
| T6 | No pass mark. It measures which rollout orders are safe |
| T7, T8 | No pass mark. They are development evidence, not the final score |
| T9 | Above 60% on the first pass. Withdrawn cases stay in the total |
| T10 | No pass mark. We report the times |

### Rules for model tests

- The model, prompt, sampling and server options are fixed ([decision 0045](../decisions/0045-locked-inkling-configuration.md)).
  The runner refuses to start if the prompt has changed.
- The first attempt counts. Repaired patches are reported separately.
- Every attempt is kept and reported, including failed ones.
- If a run fails for a reason that is not the model, we say so and show both numbers.
- T9 runs once. A second run needs a written reason and never replaces the first.

## 5. Results

### Automated checks

| Test | Where, on 2026-12-28 | Result |
| --- | --- | --- |
| T1 testbed (29 tests) and T2 | GitHub, on Windows, macOS and Ubuntu | Pass |
| T1 dashboard (17 tests) | GitHub, on Ubuntu | Pass |
| T1 random-message and mixed-version checkers (14 tests) | GitHub, on Windows, macOS and Ubuntu | Pass |
| T1 patch generation (382 tests) | GitHub, on Ubuntu, and our Mac | Pass |
| T3, seed 1 and one random seed | GitHub, on Windows, macOS and Ubuntu | Pass |

GitHub runs T1, T2 and T3 on every pull request and every change to `main`, and builds the dashboard page. It does
**not** run T4 to T8. We run those by hand.

### Benchmark and measurements without a model

Run on 2026-12-28 on a Mac, at commit `4f83ba6`.

| Test | Result |
| --- | --- |
| T3, seeds 21, 22 and 23 | 309,000 messages, no unexpected difference |
| T4 validated patches | 20/20 |
| T4 classification | 20/20 |
| T4 affected lines found | 137/137, plus 61 extra lines |
| T5 affected lines found | 64/65, plus 27 extra lines. The one miss is a known limit |
| T6 rollout orders | 10 cases work in any order, 3 need readers first, 1 needs senders first, 6 cannot be mixed |

An earlier T4 run that day got 16/20. We had started the unit tests at the same time, and both use port 8000. All four
failures reported the busy port. Run alone, all 20 passed.

Results for each kind of change are in [results.md](results.md), and rollout results are in
[mixed-versions.md](mixed-versions.md).

### Model tests

| Test | Date | Machine | First pass | Notes |
| --- | --- | --- | --- | --- |
| T7 | 2026-11-26 | AMD MI300X | 8/8 | |
| T7 | 2026-12-28 | NVIDIA A100 80 GB | 7/8 | One C# patch did not compile |
| T8 | 2026-11-25 | AMD MI300X | 11/15 | All 4 failures made a field optional. Run before the lock; see below |
| T9 | | | Not run | No sealed cases yet |

The runner itself recorded 1/8 for the 2026-12-28 run. Test services left over from the first case blocked six later
ones. We checked the same eight answers again without asking the model, and 7 passed.
[Decision 0047](../decisions/0047-nvidia-host-for-the-locked-model.md) has the details.

T8 used the same model and settings, but the model file's recorded hash matches no published file. It has not been
repeated with the locked file.

T8 counts the third attempt at that run. The first two hit server or test-harness failures and are listed in the
[screening record](../patch-generation/model-screening-plan.md).

### Human tests

T10 has not been run. The [kit for it](../patch-generation/manual-baseline.md) is ready.

## 6. How to run it

Install the tools with the [installation guide](../installation-guide.md) first. On Windows, use
`.venv\Scripts\python.exe` in place of `.venv/bin/python`. Ports 8000 to 8002 must be free, and each `--output` folder must
be new. **Run one level at a time.** Several of them start the services on the same ports, and will fail if they overlap.

| Level | Command |
| --- | --- |
| T1 testbed, and T2 | `python3 run_local.py` |
| T1 patch generation | `.venv/bin/python -m unittest discover -s patchgen/tests -p 'test_*.py'` |
| T1 dashboard and checkers | `.venv/bin/python -m unittest dashboard.tests.test_dashboard random_inputs.test_check mixed_versions.test_check` |
| T3 | `.venv/bin/python -m random_inputs.check` |
| T4 | `python3.13 run_benchmark.py --local-codegen --output patchgen/evidence/my-benchmark` |
| T5 | `.venv/bin/python -m patchgen.analysis_corpus --output patchgen/evidence/my-corpus` |
| T6 | `.venv/bin/python -m mixed_versions.check --benchmark patchgen/evidence/my-benchmark` |
| T7 | `.venv/bin/python -m patchgen.live_suite --locked --full-benchmark --output patchgen/evidence/my-model-run` |
| T8 | Cannot be rerun as it stands. The code has changed since the cases were sealed, so the runner refuses. It needs a new seal |
| T9 | Follow the [held-out plan](../patch-generation/held-out-plan.md) |

T1 for patch generation, T4, T6 and T7 also need the [pinned code generators](../../tools/codegen/README.md). T7 and
T9 need the [model server](../patch-generation/selfhosted-amd-inkling.md).

## 7. Problems the tests found

| Found by | Problem | What we did |
| --- | --- | --- |
| T3 | An old TypeScript service can lose fields when a widened number is 2^35 or more | Recorded it, and advise updating TypeScript readers first. The library version is unchanged |
| T6 | 10 of the 20 changes give wrong answers in at least one direction while old and new services run together | The dashboard now shows rollout advice for each case |
| T7 | The model gave C# plain bytes where Protobuf needs `ByteString` | The build rejected the patch, as intended |
| T7 | Leftover test services blocked later cases | Fixed. The runner now stops them, and refuses to start if a port is in use |
| T7 | The locked server settings ran out of memory on a 40 GB NVIDIA card | Used an 80 GB card. Smaller cards need other settings, which are untested |
| T8 | Making a field optional passed only 2 of 6 attempts | The memo recommends keeping that kind of change manual |

## 8. What is not tested

| Gap | Why it matters | What closes it |
| --- | --- | --- |
| No held-out cases (T9) | M3 cannot be claimed. The runner and its sealing rules are tested | A teammate who has not seen model answers approves the [packet](../patch-generation/held-out-approval-packet.md) |
| No human timing (T10) | M5 cannot be claimed | One person makes a change by hand, and one reviews a patch |
| No sponsor cases in the benchmark | We wrote every case, so our own mistakes may repeat in the answers | The sponsor's 3 to 5 change stories |
| The patch-generation tests do not run on Windows | A Windows-only problem could be missed | Make the pinned code generators work on Windows |
| The repair loop has not run on this model's failures | Its rules are tested, but we cannot say how much it helps | Run it on the failed cases |
| T8 is not repeated with the locked file | The 11/15 may not carry over exactly | Seal the cases again and rerun |
| C# lines are found by syntax only | The locator cannot prove a C# line uses the changed field, so a person must check | Add type checks for C#, or accept it |
| Confidence scores are not checked | A score of 80% may not mean 80% | Compare scores with results over many more attempts |
| T3 does not cover pub/sub or the changed schemas | Differences there could be missed | Extend the random messages |
| The dashboard page has no automated browser test | A broken button could be missed. The server rules are tested | Add a browser test, or a written manual check |

Passing tests do not prove that a change is right. They show that the behavior we thought to check is right.
That is why a person must approve every patch.
