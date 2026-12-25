# Old and new services together

During a gradual rollout, updated and old services run side by side and read each other's messages. This check runs
the real Python, TypeScript and C# services from before and after each of the 20 benchmark changes. Each side
reads messages written by the other. Measured on 2026-12-25 with fixed recipes and no model.

## Results

- **works:** every answer kept its meaning.
- **loses:** something is left out, but only what the migration intends to drop.
- **breaks:** at least one answer was wrong or missing.

| Case | Tool's label | New reads old | Old reads new | Rollout | What happens |
| --- | --- | --- | --- | --- | --- |
| telemetry-precision | breaking | breaks | breaks | Not gradually | Every speed reads as 0, so nothing is ever speeding. |
| telemetry-units | renaming | breaks | breaks | Not gradually | Speeds are wrong by 3.6 times. New services miss speeding; old ones report it falsely. |
| telemetry-quantized | breaking | breaks | breaks | Not gradually | Every speed reads as 0, so nothing is ever speeding. |
| telemetry-tag-move | breaking | breaks | breaks | Not gradually | Every speed reads as 0, so nothing is ever speeding. |
| inventory-zigzag | breaking | breaks | breaks | Not gradually | Quantities are scrambled: 42 reads as 21 one way and 84 the other. |
| inventory-presence | breaking | breaks | breaks | Not gradually | Zero and "unknown" are confused, each way. |
| inventory-width | breaking | works | breaks | Readers first | Old services cut large quantities down to 32 bits. TypeScript also rejects some. |
| inventory-stock-release | safe-additive | works | breaks | Readers first | Old services do not know "released" and call the item unavailable. |
| inventory-reservation | safe-additive | works | breaks | Readers first | Old services ignore the hold and call a fully reserved item available. |
| inventory-routing-oneof | breaking | breaks | works | Senders first | If an old message sets both destinations, TypeScript shows both while Python and C# keep the last. |
| pubsub-rename | renaming | works | works | Any order |  |
| pubsub-removal | breaking | loses | loses | Any order | New services drop the name and old ones see an empty one, as the migration intends. |
| pubsub-utf8 | breaking | works | works | Any order | Our services only send valid text. Other bytes were not tried. |
| telemetry-rename | renaming | works | works | Any order |  |
| telemetry-message-rename | renaming | works | works | Any order |  |
| telemetry-json-key | breaking | works | works | Any order | Only the JSON name changes, and these messages are not JSON. |
| inventory-labels | breaking | loses | works | Any order | New services keep only the last label, as the migration intends. |
| inventory-state-rename | renaming | works | works | Any order |  |
| inventory-packed-bins | safe-additive | works | works | Any order | All three accept both list formats. |
| inventory-state-retirement | breaking | loses | works | Any order | New services show a quarantined item as UNKNOWN. It still counts as unavailable. |

**Readers first** means updating every service that reads the field before any service sends the new kind of
message. **Senders first** is the reverse. **Not gradually** means both directions break. Update everything at once with no old
messages still waiting, or add a new field and move over in steps.

The tool's label describes the schema change, not the rollout. `safe-additive` changes can still need an order,
because an old service ignores what it does not know and answers anyway.

## How it works

- Messages and correct answers are written by hand in [`mixed_versions/cases.py`](../../mixed_versions/cases.py), without generated code.
- Where the services can be asked to send a message, the check also passes on the exact bytes each one wrote.
- Each version must first read its own messages correctly. If it does not, the case is reported as unknown.
- The old version is built from the benchmark's starting commit. The new version is the validated build the benchmark left behind.

## Limits

- A few messages per case can show that an order fails. They cannot prove that one is safe.
- Entity changes go through Pub/Sub, where the services cannot be asked to send a chosen message. Those bytes are only hand-written.
- `telemetry-quantized` skips fractions, which whole numbers cannot show in any rollout.
- Services that exchange or store these messages as JSON are not covered. The renames could break those.

## Run it

It needs a finished benchmark folder. The first run also builds the old versions. Later runs take a few seconds.

```bash
.venv/bin/python -m mixed_versions.check --benchmark patchgen/evidence/my-benchmark --output /tmp/mixed.json
```

[mixed-versions.json](mixed-versions.json) lists every wrong answer behind the table and the patch each case was
measured on. The [review dashboard](../patch-generation/dashboard.md) reads it. After a new measurement of all 20
cases, add `--publish` to update it, then update the table above. An explanation is cleared if its
result changed.
