# Recommendation memo (draft, 2026-12-28)

**For:** program office reader. **From:** Schema Sentinel team, UCF.
**Status:** draft. The held-out test and human timing are not done, so these recommendations may change.

## Bottom line

On our small testbed, a tool can detect a schema change, find the code it affects, draft a fix and test it in
under 15 minutes. The results support using it as an assistant to an engineer. They do not support letting it apply
changes by itself. We recommend a limited pilot only after the held-out test is complete.

## What to automate, and what to keep human

| Work | Recommendation | Why |
| --- | --- | --- |
| Detecting and classifying structural changes | Automate | 20/20 correct on our cases. It stops when it does not understand a change |
| Finding affected code | Automate, and have a person check the list | 137/137 lines found, with 61 extras. One known miss in 65 lines in a harder set |
| Drafting renames, removals and type changes | Automate the draft, and review every patch | 24 of 25 attempts passed with the chosen model. One type change did not compile |
| Drafting changes that make a field optional | Keep manual for now | Only 2 of 6 attempts passed |
| Changes of unit or meaning | A person states the meaning; the tool may draft | The tool flags a changed comment but does not know what it means |
| Changes that need a policy, such as what to do with old data | Keep the decision manual | 9 of our 20 cases need a choice that is not in the schema |
| Building and testing every patch | Automate, always | This is what catches a wrong patch |
| Approving a patch | Keep human, always | Passing tests does not prove the intent was right |

## Remaining risk

- **A wrong patch can pass.** Our checks cover the behavior we thought to test. A missing check means a hidden error.
- **A missed line can stay hidden.** This matters most for code that finds fields by text or reflection.
- **The description can be wrong.** The tool follows what the person writes. A wrong conversion factor gives
  a wrong patch, and it can pass if the checks repeat the same mistake.
- **Old and new services can lose data while they run side by side.** Our checks update all services together, so
  they do not test a gradual rollout. When we tested that separately, 10 of our 20 changes gave wrong answers in at
  least one direction, nearly always without an error. Two of them carry the label "safe, additive". See the
  [mixed-version results](mixed-versions.md).
- **Our testbed is small.** It has three simple services and public, made-up data. Real systems are larger, use more
  languages and may have hand-written structures, which we have not tested.
- **Small samples.** We have 8 development cases, run twice, and 15 further attempts. We cannot state a reliable success rate.

## What fielding would take

1. **A model you host.** Real data may be controlled, so it should not go to an outside service. We chose an
   Apache 2.0 model from a US company. Its file is 28 GB. Our server used about 33 GB of GPU memory
   on an AMD card while set up for four requests at once, and 44 GB on an NVIDIA card. It did not fit a 40 GB NVIDIA
   card with those settings. We have not found settings for a 32 GB workstation card.
2. **Tests for each real system.** The tool is only as safe as the tests behind it. Each system needs a build, unit tests
   and a check that messages keep their meaning between systems.
3. **A written meaning for each change.** The person who changes the schema should state units, defaults and treatment of
   old data. This helps engineers even without the tool.
4. **A rollout order for each change.** When a number field is widened, update every service that reads it before any
   service sends the larger values. Other changes need a different order, and 6 of our 20 cannot be mixed at all. Test old and new
   versions together first.
5. **A pilot that measures people.** Compare review time with doing the same change by hand. We have not measured this,
   so we cannot yet say how much time the tool saves.
6. **A security review.** The tool builds and runs generated code. Our separate working copy protects the source files,
   but it is not a security sandbox.

## Before this memo is final

- Score the held-out cases once and update the drafting rows above.
- Time at least one person making a change by hand, and one person reviewing a generated patch.
- Have a teammate check every number against [results.md](results.md) and the
  [evaluation report](evaluation-report.md).
