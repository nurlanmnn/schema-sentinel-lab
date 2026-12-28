# Requirements specification (draft, 2026-12-28)

This document says what Schema Sentinel must do and whether it does it today. It covers the "requirements
specification" item in section 7 of the sponsor's proposal. The sponsor has not reviewed it yet.

**Status in one line:** the full path from schema change to human review works on our small testbed. The main gaps are
added fields in edits with several changes, a separate enumeration table if the sponsor needs one, and measurements that
need people.

## 1. Purpose

Many Army training programs read the same data model. When it changes, engineers must update each program by hand, and a
missed place may give wrong results without an error. Schema Sentinel compares two versions of a schema, finds the
affected code, drafts the edits, tests them, and gives the result to a person. It never merges anything.

## 2. Users

| User | What they need |
| --- | --- |
| Developer who maintains a runtime | Find the affected code, see a tested draft, and approve or reject it |
| Team lead | Look back at a past proposal, its test results and the decision |
| Sponsor engineer | Run the demo and the benchmark, and see where the tool fails |

## 3. Scope

**In scope:** Protocol Buffers schemas, and three small services in Python, TypeScript and C# on one computer.

**Out of scope:** C++, DIS and HLA, real STE data, applying or merging patches, user accounts, and deployment to a real
federation.

**Rules we must follow**

| ID | Rule | Source |
| --- | --- | --- |
| C1 | Use only public, unclassified, Distribution A material | Proposal 6, 14 |
| C2 | Do not require C++ or a simulation protocol | Proposal 4.4 |
| C3 | Release our code under Apache 2.0 or MIT. Check each dependency's license before using it, and keep a list | Proposal 7, 14 |
| C4 | Run the chosen model on a server we control | Our decision [0045](decisions/0045-locked-inkling-configuration.md) |
| C5 | If we are not sure something can be released, stop and ask the sponsor | Proposal 14 |

## 4. How to read the tables

- **Must** means the sponsor's minimum product needs it. **Should** means we want it, but the minimum product does not
  depend on it.
- **Source** is a section of the sponsor's proposal, a user story in the team's Final Design Document ("story"), or
  our own decision ("ours"). Section 5 of the proposal is advice, so a row that cites it is our choice to follow it.
- **Test** is a level, T1 to T10, from the [test plan](evaluation/test-plan-and-results.md).
- **Status** is what is true on 2026-12-28: met, partly met, not met, or not measured.

## 5. What the system must do

### Testbed

| ID | Requirement | Priority | Source | Test | Status |
| --- | --- | --- | --- | --- | --- |
| TB-1 | Run at least three services in at least two languages from one schema | Must | 4.1 | T2 | Met |
| TB-2 | Send a schema-defined message through simple publish and subscribe | Must | 4.1 | T1, T4 | Met |
| TB-3 | Confirm that every service reads the same values from the same message | Must | 4.1 | T2, T3 | Met |
| TB-4 | Start and test the testbed with one command on Windows, macOS and Linux | Must | 7. The three systems are ours | T2 | Met |

### Change detector

| ID | Requirement | Priority | Source | Test | Status |
| --- | --- | --- | --- | --- | --- |
| CD-1 | Compare two versions of a Protobuf schema and write the changes as JSON | Must | 4.1 | T1, T4 | Met |
| CD-2 | Label every supported change safe-additive, breaking, renaming or semantic-only, with a reason | Must | 3, 4.1 | T1, T4 | Met |
| CD-3 | Record the old and new definition of each changed item, and the source commit | Must | Story | T1 | Met |
| CD-4 | Stop with a readable error if a schema is invalid | Must | Story | T1 | Met |
| CD-5 | Say so when a change is not understood, and never guess | Must | Story | T1 | Met |
| CD-6 | Detect changes to enumeration values | Must | 4.1 | T1, T4 | Partly met. Inside the Protobuf file, it handles values added, renamed, retired or renumbered, several of these at once, and a renamed type ([0050](decisions/0050-enumeration-changes.md)). It does not read a separate enumeration table |
| CD-7 | Flag a changed comment, because it may hold a unit or meaning | Should | Ours, towards 4.2 | T1 | Met. It does not work out what the comment means |
| CD-8 | Handle several changes in one schema edit | Should | Ours | T1 | Partly met. Renames, removals and type changes of different fields are located together. The recipe drafts renames and one type change ([0049](decisions/0049-several-changes-in-one-edit.md)). Not measured with the model |

### Impact locator

| ID | Requirement | Priority | Source | Test | Status |
| --- | --- | --- | --- | --- | --- |
| IL-1 | Find affected code by parsing it, not by text search | Must | 4.1 | T1, T4, T5 | Met |
| IL-2 | Search the Python, TypeScript and C# runtime code | Must | 4.1 | T4 | Met |
| IL-3 | Give the file, language, lines and reason for each place found | Must | Story | T1 | Met. The story also asks for the column, which we give only for some Python and TypeScript places |
| IL-4 | Separate places that must change from places to check | Should | Story | T1, T5 | Partly met. Works for renames and removals in Python and TypeScript. All C# places are "check this" |
| IL-5 | Report files or code it could not follow, and not call that scan complete | Must | Ours | T1 | Met |

### Patch generator

| ID | Requirement | Priority | Source | Test | Status |
| --- | --- | --- | --- | --- | --- |
| PG-1 | Use a language model to draft the edits in each affected runtime file | Must | 4.1 | T7, T8 | Met for the cases we allow |
| PG-2 | Give a plain-English reason and a confidence score from 0 to 1 | Must | 4.1 | T1, T7 | Met |
| PG-3 | Reject an answer that edits a file it was not given, or makes an edit that touches none of the places found | Must | Ours | T1 | Met. An accepted edit may also change nearby lines |
| PG-4 | Never put expected answers in a model prompt | Must | Ours | T1 | Met |
| PG-5 | Take the intended behavior from a person when the schema does not state it | Must | Story | T1 | Met |
| PG-6 | List the model's assumptions apart from its reason | Should | Story | T1 | Partly met. They are saved with the run, but the dashboard does not show them |
| PG-7 | Retry a failed patch a fixed number of times, and report those passes separately | Should | 4.3 | T1 | Met, up to two rounds. Not yet run on the current model's failures |

### Validation gate

| ID | Requirement | Priority | Source | Test | Status |
| --- | --- | --- | --- | --- | --- |
| VG-1 | Test each patch in a separate copy, never in the user's own files | Must | Ours, from 5 | T1, T4 | Met with a Git worktree. It is not a container, so it does not protect against harmful code |
| VG-2 | Compile every service and run the existing unit tests | Must | 4.1 | T4, T7 | Met |
| VG-3 | Confirm that a message keeps its meaning across all three services | Must | 4.1 | T4, T7 | Met for the values we test |
| VG-4 | Refuse a patch that fails any step | Must | 4.1 | T1, T7, T8 | Met |
| VG-5 | Keep the logs and errors of failed patches | Must | Story | T1 | Met |
| VG-6 | Test with random messages as well as fixed ones | Should | 5 | T3 | Partly met. They test the current services, not each patch |

### Review dashboard

| ID | Requirement | Priority | Source | Test | Status |
| --- | --- | --- | --- | --- | --- |
| RD-1 | Show the diff, test results, and approve and reject controls for each language | Must | 4.1 | T1 | Met. The tests cover the server, not the page in a browser |
| RD-2 | Count a change as approved only when all three languages are approved | Must | Ours, from 4.1 | T1 | Met |
| RD-3 | Never merge a patch, or apply one to the user's files | Must | Ours, from 4.1 | T1 | Met |
| RD-4 | Do not allow approval of a patch that failed its tests | Must | Ours | T1 | Met |
| RD-5 | Require a reason for a rejection, and save every decision | Must | Story | T1 | Met |
| RD-6 | Cancel earlier approvals if the patch or evidence changes | Must | Ours | T1 | Met |
| RD-7 | Find a past change by searching | Should | Story | None | Partly met. Search by name works, but not by date |
| RD-8 | Show which update order worked in our tests, only when that exact patch was tested | Should | Ours | T1, T6 | Met. It is advice, not proof that the order is safe |

### Benchmark and evaluation

| ID | Requirement | Priority | Source | Test | Status |
| --- | --- | --- | --- | --- | --- |
| BE-1 | Include at least 20 change cases with known answers | Must | 4.1 | T4 | Met |
| BE-2 | Include the sponsor's three to five cases | Must | 4.1 | T4 | Not met. None is included yet |
| BE-3 | Score detection, location and patches, and keep failed cases in the totals | Must | 4.1, 9 | T4 | Met |
| BE-4 | Test the model once on cases it was not tuned on, approved by an independent person | Must | Ours | T9 | Not met. No cases are approved |
| BE-5 | Compare the tool with a person making the same change by hand | Must | 7, 9 | T10 | Not measured. The kit is ready |
| BE-6 | Report detection precision and recall for each kind of change | Must | 7 | T4 | Met, in the [results](evaluation/results.md) |
| BE-7 | Report how many patches people accept, apart from how many pass the tests | Must | 4.1 | T10 | Not measured. No person has reviewed the patches yet |

## 6. How well it must do it

| ID | Requirement | Source | Status |
| --- | --- | --- | --- |
| Q-1 | Classify more than 95% of syntactic changes correctly | 9 | Met on our own cases: 20/20 |
| Q-2 | Find more than 90% of the affected places | 9 | Met on our own cases: 137/137 |
| Q-3 | More than 60% of model patches pass the first time, without repair | 9 | Not decided. Development cases: 8/8 and 7/8. The held-out test decides |
| Q-4 | Finish a one-field change in under 15 minutes | 9 | Met on our testbed. The slowest attempt took 13.4 minutes |
| Q-5 | Measure human review time against the manual baseline | 9 | Not measured |
| Q-6 | Let a new person reproduce every reported number with one command | 9 | Partly met. Most test levels have one command. The model tests need a GPU server, and the newer cases must be sealed again first |
| Q-7 | Report results for changes of meaning, with no target | 9 | Partly met. We have a few cases, and a person states the meaning in each |
| Q-8 | Record these numbers over time, not only at the end | 9 | Partly met. Past runs are kept, but there is no trend report |

**Security and privacy**

| ID | Requirement | Source | Status |
| --- | --- | --- | --- |
| SP-1 | The dashboard accepts connections only from the same computer | Ours | Met when started with `run_dashboard.py` |
| SP-2 | API keys are kept outside the repository, and removed from saved responses and errors | Ours | Met |
| SP-3 | Reviewer names are recorded | Ours | Met, but nobody checks who typed the name |
| SP-4 | Local test services accept connections only from the same computer | Ours | Partly met. The TypeScript service is fixed, but the benchmark builds older versions of it that still accept them from the network |

## 7. What we must deliver

This is section 7 of the proposal.

| Deliverable | Status |
| --- | --- |
| Tool with source, build scripts and a one-command demo | Built, under [Apache 2.0](../LICENSE) |
| Testbed that can be used without the tool, with container files | Built. GitHub does not test the container setup |
| Benchmark and scoring | Built. The sponsor's cases are missing |
| [Evaluation report](evaluation/evaluation-report.md) | Draft. Held-out and human results are missing |
| [Recommendation memo](evaluation/recommendation-memo.md) | Draft |
| Requirements specification | This draft |
| [Design document](design.md) with UML component and sequence diagrams | Draft |
| [Test plan and results](evaluation/test-plan-and-results.md) | Draft |
| [User guide](user-guide.md) and [installation guide](installation-guide.md) | Written |
| Live showcase, slides and video | Not started |

## 8. What it needs to run

- Python 3.13, Node.js 22 or newer, the .NET 8 SDK, Git and Buf. The [installation guide](installation-guide.md) has
  the details.
- A GPU server, only for drafting patches with the model. Everything else runs on a laptop.
- For each new kind of change: a stated intended behavior, a checker and a known answer. The tool cannot invent these.

## 9. Open items

| Gap | Requirement | Who can close it |
| --- | --- | --- |
| The rest of the team has not confirmed Apache 2.0 | C3 | The team agrees to [decision 0048](decisions/0048-apache-license.md) |
| A separate enumeration table | CD-6 | The sponsor. The proposal calls Protobuf plus a table "sufficient", so ask if a table is needed and what it looks like |
| Added fields in an edit with several changes, and a model measurement | CD-8 | The team |
| Sponsor's cases | BE-2 | The sponsor sends them |
| Held-out cases | BE-4, Q-3 | A teammate who has not seen the model's answers |
| Human timing and acceptance | BE-5, BE-7, Q-5 | One person makes a change by hand, and people review the patches |
| Assumptions, column and date search | PG-6, IL-3, RD-7 | The team. These are small |

**Optional items in the proposal that we have not built:** five or more runtimes, automatic new tests for each change,
pull requests, checking confidence scores against results, and updating a running federation without a restart.

## 10. Changing this document

When a requirement changes, update its row and the matching test in the test plan. Record the reason in
[decisions](decisions/) if it affects the design. Do not reuse an ID.
