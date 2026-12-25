# Random-input checks

These checks send the same random messages to the Python, TypeScript and C# services and
compare every answer with one worked out separately, by a small encoder and rules in
[`random_inputs/check.py`](../random_inputs/check.py) that use no generated code.

Build the services first, then run the checks (macOS/Linux; on Windows use
`.venv\Scripts\python.exe`):

```bash
python3 run_local.py test
```

```bash
.venv/bin/python -m random_inputs.check
```

A run takes about two seconds. It prints a seed; `--seed N` repeats that run exactly, with
the same `--count` and `--relay-count`. `--count 50000` tests more messages, and
`--output FILE` saves every failure as JSON. The random checks pick free ports, so they can run beside the testbed.

## What is random

- **Telemetry and inventory:** text with emoji, line breaks, NUL and right-to-left marks;
  numbers at their limits; speeds one step either side of 30; unknown states; repeated labels.
- **Entity:** sent over HTTP through the Python, TypeScript and C# relay.
- **Encoding, for all three:** fields in any order, default values written out or
  left out, unknown fields from a newer schema, and
  repeated single fields, where the last one must win.

These checks cover the current schemas, not the schemas the migration cases produce. They
also do not cover the Pub/Sub path.

## Known differences

The runtimes disagree on a few inputs. The random messages avoid these, and the `KNOWN` table
checks each one separately, so a change in behavior is noticed.

| Input | Python | TypeScript | C# |
|---|---|---|---|
| `int32` number stored in 6 to 9 bytes | correct | **rejects it, or loses the fields after it** | correct |
| Text that is not valid UTF-8 | rejects | replaces with one `\ufffd` | replaces with two |
| Field number 0 (illegal) | rejects | accepts | rejects |
| Speed is NaN or infinite | prints `NaN` / `Infinity`, which is not valid JSON | prints `null` | fails |
| Sending a speed of minus zero | keeps the sign | sends nothing | sends nothing |
| Sending a speed too small for 32 bits | sends nothing | sends a zero | sends nothing |

### The first one matters for migrations

A sender that has already moved a field from `int32` to `int64` can send a value of 2^35
(about 34 billion) or more. A TypeScript service still on `int32` then reads too many bytes.
It may fail, or it may return a normal-looking answer with later fields missing. In one of the
checks a quarantined item comes back as in stock, because the lost field is the quarantine. Python and
C# keep the low 32 bits and read the other fields correctly.

The cause is `Reader.uint32` in protobufjs 7.6.6, the version pinned here. It assumes any
number longer than 5 bytes takes 10. Version 8.8.1 read all the sizes we tried correctly. The pin is
unchanged because the recorded experiments depend on it. When widening a field, update the
TypeScript readers before any sender starts using the larger values.
