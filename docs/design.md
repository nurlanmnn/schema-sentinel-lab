# Software design document (draft, 2026-12-28)

This document explains how Schema Sentinel is built and why. It covers the "software design document with UML component
and sequence diagrams" item in section 7 of the sponsor's proposal. It describes the code as it is today, not plans. What
the system must do is in the [requirements specification](requirements.md).

## 1. Overview

A run starts with a schema change and ends with a person's decision:

1. **Detect** what changed between two versions of a Protobuf schema.
2. **Locate** the lines in each service that may need an edit.
3. **Draft** the edits, with a language model or with a fixed recipe.
4. **Validate** the patch by building and running all three services with it.
5. **Review** the patch and its results. A person approves or rejects it for each language.

Four rules shape the design:

| Rule | How the design follows it |
| --- | --- |
| A person decides | No part of the tool can merge a patch or change the user's own files |
| Stop, do not guess | Drafting starts only if the change is supported and the scan finished. A few kinds of change have a written rule that accepts one exact, known gap |
| Do not trust the model | The host checks every edit, chooses every command, and tests the result |
| Keep the evidence | Every run writes its inputs, outputs and logs to a new folder that is never overwritten |

## 2. Components

Each box is a UML component. An arrow means "uses" or "sends to". Every step also writes its
results to the evidence folder. To keep the diagram readable, only the final export is drawn.

```mermaid
flowchart TB
    dev(["Developer"])
    pipeline["«component»<br/>Pipeline"]
    detector["«component»<br/>Change detector"]
    locator["«component»<br/>Impact locator"]
    adapter["«component»<br/>Adapter"]
    generator["«component»<br/>Patch generator"]
    exporter["«component»<br/>Review exporter"]
    model["«external»<br/>Model server"]
    gate["«component»<br/>Validation gate"]
    evidence[("«artifact»<br/>Evidence folder")]
    testbed["«component»<br/>Testbed"]
    dashboard["«component»<br/>Dashboard"]
    reviewer(["Reviewer"])

    dev -->|schema change| pipeline
    pipeline --> detector
    pipeline --> locator
    pipeline --> adapter
    pipeline -->|checked request| generator
    pipeline --> exporter
    generator <-->|prompt, edits| model
    generator -->|patch| gate
    gate -->|build and run| testbed
    exporter -->|run files, hashes| evidence
    evidence <-->|results, decisions| dashboard
    dashboard <-->|review| reviewer
```

| Component | Code | Job |
| --- | --- | --- |
| Pipeline | `patchgen/pipeline.py` | Runs the steps in order and writes one report |
| Change detector | `patchgen/detector.py` | Compiles both schemas with Buf and compares the results |
| Impact locator | `patchgen/locator.py` | Parses the service code with Tree-sitter and lists the lines to check |
| Adapter | `patchgen/adapter.py` | Runs the detector and scan again, refuses records that do not match, and builds the generator's request |
| Patch generator | `patchgen/generator.py` | Gets the edits, checks them, and builds one patch |
| Validation gate | `apply_and_validate` in `patchgen/generator.py` | Applies the patch to a separate copy, then builds and tests it |
| Review exporter | `patchgen/review.py` | Copies the evidence into a bundle with a hash for each file |
| Dashboard | `dashboard/` | Shows finished runs, records decisions, and can start a demo run with a fixed recipe |
| Testbed | `runtimes/`, `testbed/` | The three services, the message broker and our behavior checkers |

A few kinds of change need a choice that is not in the schema. Those use their own small module in place of the adapter,
such as `inventory_presence.py`.

Two runners use the pipeline for many cases: `live_suite.py` measures the model, and `repair_suite.py` retries failed
model patches. `run_demo.py` runs one case with a fixed recipe, and `run_benchmark.py` runs all 20 that way.

## 3. The testbed

The three services share one schema but use separately generated code. They talk in two ways.

```mermaid
flowchart LR
    proto["«artifact»<br/>proto/"]
    subgraph services["Services"]
        py["«component»<br/>Python :8000"]
        ts["«component»<br/>TypeScript :8001"]
        cs["«component»<br/>C# :8002"]
    end
    test["«component»<br/>Round-trip test"]
    broker["«component»<br/>Broker"]

    proto -->|generated code| services
    test -->|HTTP| py
    py -->|HTTP| ts
    ts -->|HTTP| cs
    broker <-->|poll, acknowledge| services
```

- **Relay:** a message goes Python → TypeScript → C#, and the result comes back the same way. Each service decodes it,
  encodes it again, and reports the values it read.
- **Publish and subscribe:** a small in-memory broker gives a copy of each message to every subscriber. The services
  run in a separate subscriber mode for this, and the test publishes the messages.

Two more messages, vehicle telemetry and inventory items, are tested by starting each service once with test input and
reading what it prints. They carry the number, unit and enumeration cases.

## 4. Sequence: from a schema change to a tested patch

```mermaid
sequenceDiagram
    actor Dev as Developer
    participant P as Pipeline
    participant D as Detector
    participant L as Locator
    participant A as Adapter
    participant G as Generator
    participant M as Model server
    participant V as Validation gate
    participant R as Review exporter

    Dev->>P: schemas, commit, intended behavior
    P->>P: copy the source at that commit
    P->>D: old and new schema
    D-->>P: change record
    P->>L: source copy, change record
    L-->>P: lines to check
    P->>A: both records
    alt a record is incomplete or does not match
        A-->>P: refused
    else both records are complete
        A-->>P: checked request
        P->>G: request
        loop each affected file
            G->>M: schema, source, lines, behavior
            M-->>G: edits, reason, confidence
            G->>G: check the edits
        end
        G->>V: one patch
        V->>V: apply, generate, build, test, check
        V-->>G: passed or failed
        G-->>P: report
    end
    opt review export requested
        P->>R: run folder
        R-->>Dev: review bundle
    end
```

With a fixed recipe, the loop is replaced by our own code and the model is never called. If any file's edits are
refused, there is no patch, and nothing is tested.

**Order of checks in the gate:**

1. Check the source files and the patch, then apply the patch to a new Git worktree.
2. Check that the new schema is exactly the requested one, then add our test changes for that case.
3. Check that the edited Python has no syntax errors and that no existing test was removed.
4. Generate the Protobuf code again.
5. Install packages, build TypeScript and C#, run the unit tests, then the round trip.
6. Run our behavior checker for that case. For pub/sub cases, also test delivery and a damaged message.

The first failure stops the gate. The model never chooses a command.

**Several changes in one edit:** the locator scans once for each change and joins the lines. The recipe
(`patchgen/combined.py`) finds the edits for each change in the original source and merges them. It refuses edits that
overlap.

## 5. Sequence: publish and subscribe

```mermaid
sequenceDiagram
    participant T as Test runner
    participant B as Broker
    participant S as Each service

    S->>B: subscribe to topics
    T->>B: publish encoded message
    B->>B: add a copy to each subscriber's queue
    loop until the test stops it
        S->>B: poll
        B-->>S: next message
        S->>S: decode with its own generated code
        S->>B: acknowledge with the values it read
    end
    T->>B: read the results
    B-->>T: values from every service
    T->>T: compare with the expected values
```

The broker never decodes a message, so it cannot hide a mistake in a service. A message stays in the queue until it is
acknowledged.

## 6. Sequence: human review

```mermaid
sequenceDiagram
    actor R as Reviewer
    participant W as Web page
    participant S as Dashboard server
    participant E as Evidence folder

    R->>W: open a change
    W->>S: get the change
    S->>E: read patch, results and hashes
    S-->>W: diff, checks, bundle hash
    R->>W: approve or reject one language
    W->>S: decision, name, reason, confirmations, bundle hash
    S->>E: check every file against its hash
    alt evidence changed, or a rule is broken
        S-->>W: refused, with the reason
    else
        S->>E: save the decision
        S-->>W: approved, rejected or pending
    end
```

The change is approved only when all three languages are approved. One rejection rejects it. A patch that failed its
tests can only be rejected. If the evidence changes later, the saved decisions stop counting.

The reviewer must confirm that they read the whole patch. A rejection needs a reason. If a schema comment changed, an
approval also needs confirmation that its meaning was checked. The hash check needs a review bundle. A run without one
can only be rejected.

There is also an older page that works without the dashboard. It takes one decision for the whole patch.

## 7. How a run can end

```mermaid
stateDiagram-v2
    [*] --> Analyzed
    Analyzed --> Refused: change not understood
    Analyzed --> Drafted: edits accepted
    Analyzed --> Stopped: no edit needed, or model asks a question
    Analyzed --> Failed: edits refused
    Drafted --> Failed: a check failed
    Drafted --> Passed: every check passed
    Passed --> Approved: three approvals
    Passed --> Rejected: one rejection
    Failed --> Rejected: one rejection
    Refused --> Rejected: one rejection
    Approved --> [*]
    Rejected --> [*]
    Stopped --> Rejected: one rejection
```

"Approved" is a saved record. Nothing happens to the code after it. The diagram shows a full run with the dashboard. A run
can also stop on purpose after the analysis (`adapted`), and invalid input leaves only an `error.json`.

In the reports, refused is `rejected`, stopped is `no_change` or `needs_clarification`, failed is `failed`, and passed is
`validation_passed`.

## 8. Main records

The steps pass JSON files to each other, so each step can be tested and checked alone. A run that
stops early has fewer files.

| File in the run folder | Written by | Main contents |
| --- | --- | --- |
| `request.json` | Pipeline | Commit, both schemas, intended behavior |
| `detector.json` | Detector | Each change with its label and reason, changes not supported, changed comments |
| `locator.json` | Locator | Files scanned with hashes, lines to check with reasons, problems found |
| `input.json` | Adapter | The request for the generator |
| `proposal/proposal.json` | Generator | Outcome, patch, reason, confidence, assumptions |
| `proposal/validated.patch` | Gate | The full tested patch, with generated code and test changes |
| `proposal/validation.log` | Gate | The commands it ran and their output |
| `proposal/report.json` | Generator | The result of the gate. It decides if approval is allowed |
| `report.json` | Pipeline | The final status |

The review bundle holds copies of the main files, but not the raw model requests, and a `manifest.json` with their hashes. Dashboard decisions are JSON
files in `.dashboard/`, inside the evidence folder. There is no database.

The [patch contract](patch-generation/contract.md) lists the fields of the request and the proposal.

## 9. Main design choices

| Choice | Why | What it costs | Record |
| --- | --- | --- | --- |
| Compare compiled schemas, not text or error messages | Matching by field number shows a rename as a rename | We must write a rule for each kind of change | [0004](decisions/0004-independent-descriptor-pipeline.md) |
| Flag too many lines rather than too few | A missed line can ship a bug | A person dismisses extra lines: 61 beside 137 real ones in our [benchmark](evaluation/results.md) | [0024](decisions/0024-deterministic-analysis-priority.md) |
| One model request for each file | Small prompts, and a bad answer is easy to trace | The model does not see the other files | [0002](decisions/0002-patch-generator-edits.md) |
| Checkers written by us, not the model | The model cannot pass by changing the test | Each new kind of change needs a new checker | [0003](decisions/0003-benchmark-seed-and-adapter.md) |
| Git worktree, not a container | Keeps the user's files untouched and needs no extra software | It does not protect the computer from harmful code | None yet |
| Fixed model, prompt and settings for scored runs | Results can be compared, and quiet tuning is caught | A better model needs a new decision and new tests | [0045](decisions/0045-locked-inkling-configuration.md) |
| Files, not a database | Evidence is easy to copy, hash and read | No fast search across many runs | None yet |
| Separate approval for each language | The proposal asks for it, and one language can be wrong alone | Three decisions for each change | [0046](decisions/0046-review-dashboard.md) |

## 10. Security

- The dashboard and the broker accept connections only from the same computer.
- In local tests, the current services do the same. **The benchmark builds older versions of the TypeScript service, and
  those accept connections from the network while they run.** They handle only test data.
- The locked model is reached through a local address and a tunnel to our GPU server. Older options in the code can send
  prompts to outside providers, so do not use them with private code.
- The dashboard refuses changes sent by other websites. It has no accounts, so a reviewer's name is not checked.
- The tool refuses paths outside the project, and patches that add, delete or rename files.
- Patched code runs on the user's computer without a sandbox. Use the tool only with code you trust.

## 11. Known limits

- One schema file at a time. An edit can hold several renames, removals and type changes of different fields, but the
  recipe drafts only renames and one type change ([0049](decisions/0049-several-changes-in-one-edit.md)).
- Three languages. C# lines are found by syntax only, without proof that they use the changed field.
  The proof for Python and TypeScript covers common code shapes, not all of them.
- Only the kinds of change that have a rule, and a stated intended behavior. The tool does not work out units or meaning.
- The model's confidence score has not been checked against results.
- It scans only `runtimes/` in this repository. Pointing it at another project needs new code.

The [requirements specification](requirements.md) lists the open gaps.

## 12. Differences from the team's Final Design Document

The team document from 30 November 2026 describes some parts differently. This repository is ahead of it in these places:

| Part | Team document | This repository |
| --- | --- | --- |
| Change detector | Reads messages from `buf breaking` | Compares compiled schemas |
| Impact locator | Semgrep and Tree-sitter | Tree-sitter, plus import tracking for Python and TypeScript |
| Dashboard storage | A database | JSON files |
