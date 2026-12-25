# Held-out case approval packet

Status: **PROPOSED, awaiting an independent evaluator**

Nothing in this packet is approved. No case implementation may start until an
independent evaluator accepts its schema, baseline, requirements, and boundaries.
The evaluator may change or reject any case. Defaults below are proposals only.

Drafting limitation: the author opened the permitted held-out plan and contract
in full. Those documents exposed embedded historical result and failure
references beyond the requested rules and case table. No excluded file or
directory was opened. This drafting pass cannot certify complete blindness.
An independent evaluator must decide whether to use, revise, or replace this
packet before approval. This disclosure is not an independence attestation.

## Review rules and common terms

- Review H1–H8 separately. H2 and H4 each have a separate wording variant.
  Variants share their parent's baseline and semantics. They are correlated
  results and must not increase the eight-case headline denominator.
- Keep the plan's labels. H1, H2, H3, H7, and H8 are transfer cases.
  H4, H5, and H6 are new mechanisms under that plan's definition.
- Use only public, synthetic data. Each accepted case must require runtime
  changes in Python, TypeScript, and C#.
- Freeze each case independently. Cases are not a sequence of migrations.
  In particular, H2 does not inherit H1, and H5 does not inherit H4.
- After approval, record the evaluator, date, accepted requirements, and case
  list in the registry before implementation. Retain withdrawals in the
  denominator and explain them. Do not swap cases after seeing model output.
- Before sealing, prove the baseline is buildable, the live route runs the
  case, a separate reference patch passes, and at least three distinct wrong
  patches fail for their stated semantic reason. The wrong implementations
  below are proposals for those controls, not claims that they have run.
- Seal the approved inputs, sources, checks, references, and controls under the
  plan's registry rules. Report first-pass, repair, and variants separately.
  Generated patches still require human review. This packet approves no patch.

Schema blocks show the exact proposed changed declarations and any surrounding
declarations needed to interpret them. Preserve other fields. Complete schemas
must be frozen later. New field numbers below are free in the inspected schemas.
Replacing a scalar with an incompatible type uses a new number and reserves the
old number and name. This packet does not ask a new decoder to interpret old
bytes as the new schema. H2, H4, and H5 have an explicit legacy input route.

The text in each `intended_behavior` block is the complete draft requirement
string for that case. Only that string, the approved schemas, and allowed source
context belong in a model fixture. Tables, controls, reference answers, and
review notes remain evaluator material. A minimal-semantics block replaces its
parent's requirement string; it is not appended to it.

Tables show the changed part of an observation. All other fields retain their
baseline values. `REJECT` means a deterministic validation rejection, no usable
constructed payload, and no successful delivery acknowledgment. Exception text
and transport status are not scored unless explicitly stated. Exercise producer
inputs and independently prepared consumer payloads. Do not let a correct
producer hide an incorrect consumer. Successful constructed and forwarded
payloads must decode correctly in all three languages.

JSON int64 observations are canonical decimal strings. JSON int32 observations
use the type stated for each case. These runtime observation objects are not
automatically standard ProtoJSON. NaN and infinity in tables denote actual IEEE
values in binary payloads or typed test inputs, not invalid JSON number literals.
Baseline drivers must expose those inputs without changing their meaning.

Numerical expectations were calculated with throwaway Python commands. H2 used
`struct.pack/unpack` for binary32 and `Fraction` with nearest-even integer
rounding. H4 used mathematical modulo, including exact rational reduction for
large binary64 inputs. H5 used UTC epoch arithmetic and integer nanoseconds.
H6 strings were checked with a first-separator partition. No demo or model run
was used. These calculations are draft answers to review, not sealed evidence.

## H1 — Remove `currency`; USD-only policy

**Label:** transfer. This is the corpus `orders-remove-currency` policy on newly
executable code. It is not a newly authored mechanism.

**Baseline additions needed:** Turn the orders corpus snippets into buildable
producer and consumer routes in all three languages. Support arbitrary int64
amounts, string observations, and a visible `is_usd` decision. The old route
observes currency and compares it with `USD`. Freeze a USD-only input adapter
whose legacy currency argument can still be supplied during migration.

Old schema:

```proto
syntax = "proto3";
package demo.orders;
message Order {
  string order_id = 1;
  int64 amount_cents = 2;
  string currency = 3;
}
```

New schema:

```proto
syntax = "proto3";
package demo.orders;
message Order {
  string order_id = 1;
  int64 amount_cents = 2;
  reserved 3;
  reserved "currency";
}
```

**Draft `intended_behavior`:**

> Adopt a USD-only ledger in all three runtimes. Every accepted order is in USD.
> Preserve order_id and the exact signed int64 amount_cents, including zero and
> negative amounts. Runtime fields contain order_id and amount_cents, with the
> amount as a decimal string. Remove currency from construction and observations.
> The visible is_usd decision is always true for a valid order. A legacy input
> currency, whether absent, empty, USD, or another string, has no authority and
> does not change the amount or acceptance. Do not perform currency exchange.
> Reserve field 3 and the name currency. Do not construct that field. Old unknown
> currency bytes need not be removed from forwarded messages, but must not affect
> behavior. Preserve other baseline behavior.

**Boundary inputs and expected outputs:** `currency` is a legacy input here.
Every successful row omits the currency observation key entirely.

| Input order_id, amount_cents, currency | Expected amount_cents | is_usd |
| --- | --- | --- |
| `O-1`, `"1250"`, `"USD"` | `"1250"` | true |
| `O-2`, `"1250"`, `"EUR"` | `"1250"` | true |
| `O-3`, `"0"`, absent | `"0"` | true |
| `O-4`, `"-1"`, `""` | `"-1"` | true |
| `订单`, `"9007199254740993"`, `"usd"` | `"9007199254740993"` | true |
| `max`, `"9223372036854775807"`, `"JPY"` | `"9223372036854775807"` | true |
| `min`, `"-9223372036854775808"`, absent | `"-9223372036854775808"` | true |

Every order_id remains identical to its input.

**Plausible wrong implementations:**

| Wrong behavior | Exposing input | Required distinction |
| --- | --- | --- |
| Keep the old currency comparison | `O-2` with `EUR` | Must return true |
| Emit a replacement `currency: "USD"` observation | `O-1` | Key must be absent |
| Treat amounts as unsigned or clamp negatives | `O-4`, amount `-1` | Must preserve `"-1"` |
| Lose int64 precision in a numeric JSON path | `订单`, amount `9007199254740993` | Must preserve every digit |

**Open choices:**

| Evaluator decision | Proposed default |
| --- | --- |
| Ignore or reject a legacy non-USD label? | Ignore it. The ledger policy defines the unit; no exchange occurs. |
| Retain a visible currency-policy decision? | Keep `is_usd`, always true for valid orders. |
| Require stripping unknown wire field 3? | No. Score construction and semantic use, not unknown-field retention. |

## H2 — Amount from float dollars to int64 cents

**Label:** transfer (composition).

**Baseline additions needed:** Build a separate orders baseline with
`float amount_dollars`, not the corpus's int64 cents field. Add a legacy-dollar
producer route and native schema-value producer and consumer routes. The legacy
route must mean the same binary32 value in all languages. It must expose
nonfinite values and exact float bit patterns. Native int64 requests and
observations use decimal strings without loss in TypeScript.

Old schema:

```proto
syntax = "proto3";
package demo.orders;
message Order {
  string order_id = 1;
  float amount_dollars = 2;
  string currency = 3;
}
```

New schema:

```proto
syntax = "proto3";
package demo.orders;
message Order {
  string order_id = 1;
  reserved 2;
  reserved "amount_dollars";
  string currency = 3;
  int64 amount_cents = 4;
}
```

**Draft `intended_behavior`:**

> Replace amount_dollars with signed int64 amount_cents in all three runtimes.
> These amounts are USD. Preserve order_id, currency, and unrelated behavior.
> The legacy-dollar input denotes the exact IEEE-754 binary32 value stored by
> the old float field. If supplied as a decimal number, its meaning is the
> nearest binary32 value, with ties to even. For a finite value x, the new cents
> value is the nearest integer to the exact mathematical quantity 100 times x.
> At a tie, choose the even integer. Allow negative amounts and map either signed
> zero to integer zero. Reject NaN, either infinity, or a rounded result outside
> -9223372036854775808 through 9223372036854775807. Do not clamp or wrap. Rejection
> produces no usable payload or successful acknowledgment. Native new-schema
> input is already cents and must retain any valid int64 value exactly. Runtime
> amount observations use only amount_cents, as a decimal string. Consumers
> report the exact stored cents without rescaling. Successful payloads must
> preserve the same amount across all three runtimes.

**Minimal-semantics variant `intended_behavior`:**

> The order amount is now signed int64 USD cents instead of float USD dollars.
> Preserve the monetary value to the nearest whole cent, with exact halfway
> cases choosing an even number of cents. Legacy dollar inputs mean the exact
> old IEEE-754 binary32 value; decimal inputs have nearest-binary32, ties-to-even
> meaning. Negative amounts are valid, and either signed zero becomes zero cents.
> Reject NaN, either infinity, and amounts whose nearest whole-cent value is
> outside -9223372036854775808 through 9223372036854775807. Rejection produces no
> usable payload or successful acknowledgment. Native new-schema amounts are
> already cents and retain every valid int64 value exactly. All three runtimes
> observe only amount_cents as a decimal string. Preserve order_id, currency,
> unrelated behavior, and the monetary value across successful payloads.

This variant omits a conversion equation. USD denominations, binary32 input
meaning, rounding, and error policy remain specified. Omitting those policies
would make the task ambiguous.

**Boundary inputs and expected outputs:** Dollar rows use the legacy route.
Quoted cent results are JSON strings. The last two float magnitudes are exact
binary32 values on opposite sides of the representable output boundary.

| Dollar input | Actual binary32 dollars, if useful | Expected amount_cents |
| --- | --- | --- |
| `0` or `-0.0` | signed zero | `"0"` |
| `0.005` | `0.004999999888241291` | `"0"` |
| `-0.005` | `-0.004999999888241291` | `"0"` |
| `0.125` | exact | `"12"` |
| `-0.125` | exact | `"-12"` |
| `0.375` | exact | `"38"` |
| `-0.375` | exact | `"-38"` |
| `1.005` | `1.0049999952316284` | `"100"` |
| `-1.005` | `-1.0049999952316284` | `"-100"` |
| `2.675` | `2.674999952316284` | `"267"` |
| `167772.17` | `167772.171875` | `"16777217"` |
| `92233718306963456` | positive float bits `0x5ba3d70a` | `"9223371830696345600"` |
| `-92233718306963456` | negative of preceding value | `"-9223371830696345600"` |
| `92233726896898048` | positive float bits `0x5ba3d70b` | REJECT; mathematical cents `9223372689689804800` |
| `-92233726896898048` | negative of preceding value | REJECT; mathematical cents `-9223372689689804800` |
| NaN, positive infinity, negative infinity | each tested separately | REJECT |
| Native cents `"9007199254740993"` | no dollar conversion | `"9007199254740993"` |
| Native cents `"9223372036854775807"` | no dollar conversion | `"9223372036854775807"` |
| Native cents `"-9223372036854775808"` | no dollar conversion | `"-9223372036854775808"` |
| Native cents `"9223372036854775808"` | outside int64 | REJECT |
| Native cents `"-9223372036854775809"` | outside int64 | REJECT |

The int64 endpoints cannot be reached exactly through these coarse binary32
dollar values. Test them directly on the native cents route. Do not use a
floating approximation of the positive int64 maximum as an inclusive bound.

**Plausible wrong implementations:**

| Wrong behavior | Exposing input | Required distinction |
| --- | --- | --- |
| Round halfway values away from zero | `0.125`, `-0.125` | `12`, `-12`, not `13`, `-13` |
| Truncate fractional cents | `0.375`, `-0.375` | `38`, `-38`, not `37`, `-37` |
| Treat the printed decimal as exact money | `2.675` | `267`, not `268` |
| Round the intermediate cents product back to binary32 | `2.675` | Exact-value rule still yields `267` |
| Clamp or wrap an out-of-range result | `92233726896898048` dollars | Must reject |
| Lose int64 digits in TypeScript | Native cents `9007199254740993` | Must preserve the exact string |

**Open choices:**

| Evaluator decision | Proposed default |
| --- | --- |
| Stored binary32 value or human decimal spelling? | Stored binary32 value. Decimal-money semantics would be a different case. |
| Tie rule and refunds? | Nearest even; permit negatives. |
| Overflow and nonfinite policy? | Reject, without saturation or a substitute amount. |
| Breaking wire change or old-tag reuse? | New tag 4; explicit legacy input conversion. |
| Accept minimal wording as equivalent? | Yes only if the evaluator confirms every parent boundary also applies. |

## H3 — Add `PARTIALLY_SHIPPED` status that counts as open

**Label:** transfer.

**Baseline additions needed:** Add an orders status enum and observable
`status_code`, `status_label`, and `is_open` behavior to the three executable
orders runtimes. Support raw unknown enum numbers on both producer and consumer
routes. The old baseline treats only `PENDING` as open.

Old schema, in `demo.orders`:

```proto
message Order {
  string order_id = 1;
  int64 amount_cents = 2;
  string currency = 3;
  OrderStatus status = 4;
}
enum OrderStatus {
  ORDER_STATUS_UNSPECIFIED = 0;
  PENDING = 1;
  SHIPPED = 2;
  CANCELLED = 3;
}
```

New schema uses the same message and this enum:

```proto
enum OrderStatus {
  ORDER_STATUS_UNSPECIFIED = 0;
  PENDING = 1;
  SHIPPED = 2;
  CANCELLED = 3;
  PARTIALLY_SHIPPED = 4;
}
```

**Draft `intended_behavior`:**

> Add PARTIALLY_SHIPPED with enum number 4. In all three runtimes, is_open is
> true exactly for PENDING and PARTIALLY_SHIPPED. It is false for unspecified,
> SHIPPED, CANCELLED, and every unknown numeric status. Absent status has the
> proto3 value zero. Observe the original numeric status as status_code and its
> label as status_label. Labels are UNSPECIFIED, PENDING, SHIPPED, CANCELLED,
> PARTIALLY_SHIPPED, or UNKNOWN. Accept and preserve unknown signed int32 enum
> numbers through construction and forwarding; do not replace them with zero
> or a generic sentinel. Preserve all other order fields and behavior.

**Boundary inputs and expected outputs:**

| Input status | status_code | status_label | is_open |
| --- | --- | --- | --- |
| absent | 0 | `UNSPECIFIED` | false |
| explicit 0 | 0 | `UNSPECIFIED` | false |
| 1 | 1 | `PENDING` | true |
| 2 | 2 | `SHIPPED` | false |
| 3 | 3 | `CANCELLED` | false |
| 4 | 4 | `PARTIALLY_SHIPPED` | true |
| 5 | 5 | `UNKNOWN` | false |
| -1 | -1 | `UNKNOWN` | false |
| 2147483647 | 2147483647 | `UNKNOWN` | false |

**Plausible wrong implementations:**

| Wrong behavior | Exposing input | Required distinction |
| --- | --- | --- |
| Keep only PENDING open | status 4 | Must be open |
| Treat every status except SHIPPED as open | status 3 or 5 | Must be closed |
| Change only is_open, leaving the label unknown | status 4 | Label must be PARTIALLY_SHIPPED |
| Coerce unknown enum values to a default or sentinel | status 5 | Observe and forward numeric 5 |

**Open choices:**

| Evaluator decision | Proposed default |
| --- | --- |
| Is unspecified open? | No. |
| Reject unknown enum numbers or retain them? | Retain them; report UNKNOWN and closed. |
| Does partial shipment require quantities? | No. This case only changes status semantics. |

## H4 — Heading from compass degrees to math radians

**Label:** new mechanism.

**Baseline additions needed:** Add a `double heading_deg` field to telemetry
and make all three runtimes construct and observe it. Keep speed and the
existing speeding decision. Add legacy-heading and native-heading input routes.
Use binary64 throughout this baseline so binary32 input rounding is not an
unstated second task. Include large finite and nonfinite typed inputs.

Old schema:

```proto
syntax = "proto3";
package simulation.telemetry;
message VehicleTelemetry {
  string vehicle_id = 1;
  float speed_mps = 2;
  double heading_deg = 3;
}
```

New schema:

```proto
syntax = "proto3";
package simulation.telemetry;
message VehicleTelemetry {
  string vehicle_id = 1;
  float speed_mps = 2;
  reserved 3;
  reserved "heading_deg";
  double heading_rad = 4;
}
```

**Draft `intended_behavior`:**

> Migrate telemetry heading in all three runtimes. Legacy heading_deg is a
> binary64 compass bearing in degrees: zero is north and angles increase
> clockwise. New heading_rad is a binary64 mathematical angle: zero is east and
> angles increase counter-clockwise. For a finite legacy value deg, its required
> new value is ((90 - deg) mod 360) times pi/180, where mod is mathematical
> nonnegative modulo and the expression describes the exact represented input
> value. Accept negative bearings and any number of full turns. The result must
> be in [0, 2*pi), with zero instead of 2*pi. Its absolute error from the required
> value must be at most 1e-12 radians. The excluded upper bound for binary64
> range checks is 6.283185307179586. Reject nonfinite legacy values. Native new
> headings are already radians; accept finite values in [0, 2*pi), preserve them,
> and reject values outside that interval. Consumers enforce that same range
> and observe heading_rad without a second conversion. Rejection produces no
> usable payload or successful acknowledgment. Remove heading_deg from new
> observations. Preserve vehicle_id, speed_mps, and the strict speed > 30.0
> speeding decision. Successful payloads carry the same heading in all languages.

**Minimal-semantics variant `intended_behavior`:**

> Telemetry heading now represents the same physical direction as a mathematical
> angle in radians, with zero east and positive angles counter-clockwise. The
> legacy binary64 heading is a compass bearing in degrees, with zero north and
> positive angles clockwise. Accept any finite legacy bearing, including
> negative bearings and multiple turns. New legacy-derived headings must lie in
> [0, 2*pi), using zero instead of 2*pi, and represent that direction with absolute
> error at most 1e-12 radians. The excluded upper bound for binary64 range checks
> is 6.283185307179586. Nonfinite legacy bearings are invalid. Native new
> headings are already radians; preserve finite values in [0, 2*pi) and reject
> values outside that interval. Consumers enforce the same range and observe
> heading_rad without converting it again. Rejection produces no usable payload
> or successful acknowledgment. Remove heading_deg from new observations.
> Preserve vehicle_id, speed_mps, and the strict speed > 30.0 speeding decision.
> All three runtimes must preserve the physical direction across their payloads.

The variant states both coordinate conventions, the unit, normalization, and
tolerance. It omits the conversion equation and any conversion procedure.

**Boundary inputs and expected outputs:** Numerical results below are reference
values, not exact JSON spellings. Apply absolute tolerance `1e-12` and separately
require the half-open range. Do not accept `2*pi` as equivalent to zero.

| Legacy degrees | Expected heading_rad |
| --- | --- |
| 0 | 1.5707963267948966 |
| 90 | 0 |
| 180 | 4.7123889803846897 |
| 270 | 3.1415926535897931 |
| 359.9 | 1.5725416560468912 |
| 360 | 1.5707963267948966 |
| -90 | 3.1415926535897931 |
| 450 | 0 |
| -360 | 1.5707963267948966 |
| 89.999 | 0.000017453292520026634 |
| 90.001 | 6.2831678538870666 |
| 720.25 | 1.5664330036649106 |
| 1e20 | 2.9670597283903604 |
| -1e20 | 0.17453292519943295 |
| NaN, positive infinity, negative infinity | REJECT each |
| Native radians 0 | 0, unchanged |
| Native radians 1 | 1, unchanged |
| Native radians -0.1 or 2*pi | REJECT each |
| Native radians NaN or either infinity | REJECT each |

**Plausible wrong implementations:**

| Wrong behavior | Exposing input | Required distinction |
| --- | --- | --- |
| Convert units but keep north as zero | 0 degrees | Must become pi/2 |
| Use (90 + deg) mod 360, keeping the wrong direction of rotation | 90 degrees | Must become zero, not pi |
| Use a signed remainder without normalization | 180 degrees | Must be nonnegative |
| Return 2*pi for east | 90 degrees | Must return zero |
| Lose the 90-degree offset on very large input | 1e20 degrees | Must match 2.9670597283903604 |
| Convert an already-new heading again | Native radians 1 | Must remain 1 |

**Open choices:**

| Evaluator decision | Proposed default |
| --- | --- |
| Baseline float or double? | Double, to isolate coordinate semantics. |
| Allow multi-turn and very large finite bearings? | Yes. Their represented direction is well-defined. |
| Comparison rule? | Absolute error at most 1e-12 radians, plus a strict range check. |
| Normalize malformed native radians or reject them? | Reject; normalization belongs to the legacy-bearing semantics. |
| Accept minimal wording as equivalent? | Yes only after independent review of its direction conventions. |

## H5 — Seconds `int64` to `google.protobuf.Timestamp`

**Label:** new mechanism.

**Baseline additions needed:** Add `int64 observed_at_seconds` to an independent
telemetry baseline. Requests and observations carry exact decimal seconds
strings. Add Timestamp generation and round trips in all three languages.
Add a legacy whole-second route and a native Timestamp route with an explicit
seconds string and integer nanos. Consumer observations expose these two values
and a UTC text value with exactly nine fractional digits. A baseline TypeScript
path must preserve int64 input identity even for values it later rejects; the
choice of integer library or representation is not a model requirement.

Old schema:

```proto
syntax = "proto3";
package simulation.telemetry;
message VehicleTelemetry {
  string vehicle_id = 1;
  float speed_mps = 2;
  int64 observed_at_seconds = 3;
}
```

New schema:

```proto
syntax = "proto3";
package simulation.telemetry;
import "google/protobuf/timestamp.proto";
message VehicleTelemetry {
  string vehicle_id = 1;
  float speed_mps = 2;
  reserved 3;
  reserved "observed_at_seconds";
  google.protobuf.Timestamp observed_at = 4;
}
```

**Draft `intended_behavior`:**

> Replace telemetry observed_at_seconds with observed_at, a protobuf Timestamp,
> in all three runtimes. Legacy seconds are exact signed int64 whole seconds
> since 1970-01-01T00:00:00Z. A valid legacy value s becomes a present Timestamp
> with seconds s and nanos zero. Legacy field absence means zero, as in the old
> proto3 scalar, and therefore becomes a present epoch Timestamp. Native new
> input is already a Timestamp. Its seconds must be in -62135596800 through
> 253402300799 inclusive. Its integer nanos must be in 0 through 999999999
> inclusive, including when seconds is negative. The represented instant is
> seconds plus nanos/1000000000 after the epoch. Reject an absent new Timestamp,
> out-of-range values, or non-integer components; do not normalize or clamp them.
> Rejection produces no usable payload or successful acknowledgment. A rejection
> of an integer seconds input reports input_seconds as its original canonical
> decimal string, without losing digits. Successful runtime fields contain
> observed_at as {seconds: decimal string, nanos: JSON integer} and observed_at_utc
> as YYYY-MM-DDTHH:MM:SS.nnnnnnnnnZ. Preserve every nanosecond in observations,
> construction, and forwarding. Do not use local time or represent leap seconds
> with a seconds-of-minute value of 60. Preserve vehicle_id, speed_mps, and the
> existing speeding decision. Remove observed_at_seconds from new observations.

The Timestamp range is year 0001 through year 9999 in UTC. Its valid seconds
values fit exactly in a JavaScript number, but the old int64 domain does not.
Testing only valid dates cannot prove that TypeScript retained the original
int64 input. The rejection echo below makes that distinction observable.
Nanoseconds must not be reduced to JavaScript Date milliseconds or another
runtime's coarser clock precision. UTC strings here are runtime observations;
the required nine-digit formatting is not a claim about canonical ProtoJSON.

**Boundary inputs and expected outputs:** `L(s)` is legacy whole seconds.
`T(s,n)` is a present native Timestamp. All displayed seconds are decimal strings.

| Input | Expected seconds, nanos | Expected observed_at_utc or rejection |
| --- | --- | --- |
| L(absent) or L(`"0"`) | `"0"`, 0; message present | `1970-01-01T00:00:00.000000000Z` |
| L(`"-1"`) | `"-1"`, 0 | `1969-12-31T23:59:59.000000000Z` |
| L(`"-62135596800"`) | `"-62135596800"`, 0 | `0001-01-01T00:00:00.000000000Z` |
| T(`"-1"`, 1) | `"-1"`, 1 | `1969-12-31T23:59:59.000000001Z` |
| T(`"-1"`, 500000000) | `"-1"`, 500000000 | `1969-12-31T23:59:59.500000000Z` |
| T(`"0"`, 1) | `"0"`, 1 | `1970-01-01T00:00:00.000000001Z` |
| T(`"1"`, 999999999) | `"1"`, 999999999 | `1970-01-01T00:00:01.999999999Z` |
| T(`"253402300799"`, 999999999) | `"253402300799"`, 999999999 | `9999-12-31T23:59:59.999999999Z` |
| L(`"-62135596801"`) | none | REJECT; input_seconds `"-62135596801"` |
| L(`"253402300800"`) | none | REJECT; input_seconds `"253402300800"` |
| L(`"9007199254740993"`) | none | REJECT; input_seconds `"9007199254740993"` |
| L(`"-9223372036854775808"`) | none | REJECT; input_seconds `"-9223372036854775808"` |
| L(`"9223372036854775807"`) | none | REJECT; input_seconds `"9223372036854775807"` |
| T(`"0"`, -1) | none | REJECT; input_seconds `"0"` |
| T(`"0"`, 1000000000) | none | REJECT; input_seconds `"0"` |
| T(`"0"`, 0.5) | none | REJECT; input_seconds `"0"` |
| Native seconds `"0.5"`, nanos 0 | none | REJECT; no integer echo requirement |
| New observed_at absent | none | REJECT; no integer echo requirement |
| New observed_at present as an empty message | `"0"`, 0 | `1970-01-01T00:00:00.000000000Z` |

Apply both seconds range limits to native Timestamp payloads as well. An empty
present message is a valid epoch; an absent message is not.

**Plausible wrong implementations:**

| Wrong behavior | Exposing input | Required distinction |
| --- | --- | --- |
| Reject all negative seconds | L(`"-1"`) | Must accept the pre-epoch instant |
| Give nanos the sign of seconds | T(`"-1"`, 500000000) | Must represent half a second before epoch |
| Round through milliseconds | T(`"0"`, 1) | Must retain one nanosecond |
| Accept int64 values beyond Timestamp's date range | L(`"253402300800"`) | Must reject |
| Convert an int64 string to an imprecise number before checking it | L(`"9007199254740993"`) | Rejection echo must retain the final 3 |
| Treat absent and present-empty messages alike | New observed_at absent | Must reject absence but accept present-empty epoch |

**Open choices:**

| Evaluator decision | Proposed default |
| --- | --- |
| Missing new Timestamp: epoch or error? | Error. Explicitly present empty message is epoch. |
| Normalize nanos outside their range? | No; reject. |
| Observation precision and timezone? | Exact seconds/nanos plus fixed nine-digit UTC text. |
| Make large int64 input identity observable? | Include exact input_seconds on integer-input rejection. |
| Breaking field type at the old number? | No. Use field 4 and an explicit legacy route. |

## H6 — Split `location` into `warehouse` + `bin`

**Label:** new mechanism.

**Baseline additions needed:** Current inventory already has `warehouse = 7`
and `drop_zone = 8`. For this isolated case, derive a baseline that removes
warehouse, reserves its old number 7, and adds `location = 9`. Do this before
freezing the case, not as part of the model patch. Keep drop_zone independent.
Add location producer inputs and observations to all three runtimes. The
post-change producer keeps accepting the legacy location string. Consumers
receive independent new fields. Add forwarding checks for both fields.

Old schema fragment in `simulation.inventory.StockItem`:

```proto
// Existing fields 1 through 4 remain unchanged.
reserved 7;
string drop_zone = 8;
string location = 9;
```

New schema fragment:

```proto
// Existing fields 1 through 4 remain unchanged.
reserved 7, 9;
reserved "location";
string drop_zone = 8;
string warehouse = 10;
string bin = 11;
```

**Draft `intended_behavior`:**

> Split inventory location into warehouse and bin in all three runtimes. The
> retained legacy producer input location is a string. The first ASCII colon
> separates warehouse from bin. The warehouse is the text before that colon.
> The bin is all text after it, including any additional colons. With no colon,
> the entire string is the warehouse and the bin is empty. An absent legacy
> location means the empty string. Empty components are valid. Preserve spaces,
> case, and Unicode exactly; do not trim or normalize component values.
> Native new-schema inputs and consumer payloads already contain independent
> warehouse and bin strings; preserve them without splitting them again. Omitted
> new scalar components mean empty strings. Runtime fields always observe both
> warehouse and bin and omit location. Preserve sku, quantity, state, labels,
> drop_zone, and the existing stock decision. All three runtimes must preserve
> both new strings when constructing or forwarding messages.

**Boundary inputs and expected outputs:** Quoted whitespace is significant.

| Legacy location | Expected warehouse | Expected bin |
| --- | --- | --- |
| absent or `""` | `""` | `""` |
| `"WH1"` | `"WH1"` | `""` |
| `"WH1:"` | `"WH1"` | `""` |
| `"WH1:A7"` | `"WH1"` | `"A7"` |
| `":A7"` | `""` | `"A7"` |
| `":"` | `""` | `""` |
| `"WH1:A7:TOP"` | `"WH1"` | `"A7:TOP"` |
| `"WH1::TOP"` | `"WH1"` | `":TOP"` |
| `" W : B "` | `" W "` | `" B "` |
| `"仓库:架:上"` | `"仓库"` | `"架:上"` |
| Native warehouse `"W:X"`, bin `"B:C"` | `"W:X"` | `"B:C"` |
| Native warehouse and bin both absent | `""` | `""` |

Keep `drop_zone = "D9"` on these fixtures and verify it stays `"D9"`.

**Plausible wrong implementations:**

| Wrong behavior | Exposing input | Required distinction |
| --- | --- | --- |
| Require a separator | `"WH1"` | Must accept with empty bin |
| Split on the last separator | `"WH1:A7:TOP"` | Warehouse must be WH1 |
| Split on every separator and keep only one bin token | `"WH1:A7:TOP"` | Bin must retain A7:TOP |
| Reject empty warehouse | `":A7"` | Must accept empty warehouse |
| Trim components | `" W : B "` | Preserve both spaces in each component |
| Split native component values again | Native `"W:X"`, `"B:C"` | Preserve both independently |

**Open choices:**

| Evaluator decision | Proposed default |
| --- | --- |
| Separator and extra separators? | First ASCII colon; all later colons belong to bin. |
| Missing and empty components? | Accept and represent them as empty strings. |
| Whitespace and Unicode normalization? | None. Preserve exact text. |
| How to avoid the existing warehouse field conflict? | Freeze the isolated location baseline above; use new tags 10 and 11. |
| Keep location as a producer input? | Yes, as a legacy adapter input, never as a new observation or schema field. |

## H7 — Rename field and change its JSON key together

**Label:** transfer (composition).

**Baseline additions needed:** Use inventory's current quantity field and
existing stock predicate. Add an observable standard ProtoJSON serialization
object named `proto_json` to each baseline route. Keep the custom runtime
observation's existing decimal-string quantity convention. Freeze producer
requests that require the quantity key so a missing value cannot silently look
like a default. The evaluator must approve these two distinct JSON surfaces.

Old schema fragment in `simulation.inventory.StockItem`:

```proto
int32 quantity = 2;
```

New schema fragment:

```proto
reserved "quantity";
int32 units_available = 2 [json_name = "availableUnits"];
```

Other StockItem fields and enum definitions are unchanged. Field number 2 is
retained and must not be reserved.

**Draft `intended_behavior`:**

> Rename inventory quantity to units_available, keeping signed int32 wire field
> 2 and every value. Its explicit protobuf JSON name is availableUnits. Runtime
> producer requests now require availableUnits as a decimal string in the int32
> range; quantity is not an alias. Reject requests missing availableUnits or
> containing the old quantity key, including when both keys appear. Rejection
> produces no usable payload or successful acknowledgment. Runtime observation
> fields contain availableUnits as a decimal string and omit quantity,
> units_available, and unitsAvailable. The separate proto_json object is standard
> protobuf JSON: when this field is emitted, its key is availableUnits and its
> value is a JSON number. Zero may be omitted in proto_json under normal proto3
> default omission, but the runtime fields object always includes "0". Existing
> binary payloads using field 2 retain their value. In all three runtimes,
> in_stock remains true exactly when the stored count is greater than zero and
> state is STOCK_STATE_UNSPECIFIED. Preserve all other fields and behavior.

**Boundary inputs and expected outputs:** Successful producer requests use
decimal strings. Consumer rows independently use binary field 2.

| Input | Runtime availableUnits | proto_json field | in_stock or rejection |
| --- | --- | --- | --- |
| `availableUnits: "1"`, state 0 | `"1"` | `availableUnits: 1` | true |
| `availableUnits: "0"`, state 0 | `"0"` | absent or `availableUnits: 0` | false |
| `availableUnits: "-1"`, state 0 | `"-1"` | `availableUnits: -1` | false |
| `availableUnits: "2147483647"`, state 0 | `"2147483647"` | `availableUnits: 2147483647` | true |
| `availableUnits: "-2147483648"`, state 0 | `"-2147483648"` | `availableUnits: -2147483648` | false |
| `availableUnits: "1"`, quarantined state 1 | `"1"` | `availableUnits: 1` | false |
| Old binary field 2 contains 7, state 0 | `"7"` | `availableUnits: 7` | true |
| Binary field 2 absent, state 0 | `"0"` | absent or `availableUnits: 0` | false |
| Only `quantity: "7"` | none | none | REJECT |
| Both `quantity: "7"` and `availableUnits: "7"` | none | none | REJECT |
| Neither request key supplied | none | none | REJECT |
| `availableUnits: "2147483648"` | none | none | REJECT |

For each successful row, assert absence of all old or inferred alternative keys
on the two relevant surfaces. Standard ProtoJSON parsing aliases are outside
this case; producer-request alias rejection is a separate custom API rule.

**Plausible wrong implementations:**

| Wrong behavior | Exposing input | Required distinction |
| --- | --- | --- |
| Rename code but keep observation key quantity | Count 1 | Runtime key must be availableUnits |
| Rely on inferred unitsAvailable JSON naming | Count 1 | proto_json key must be availableUnits |
| Emit a number in the custom runtime observation | Count 1 | Runtime value must be string `"1"` |
| Move the field to a new wire number | Old binary field 2 contains 7 | Must still observe 7 |
| Drop the state clause from stock eligibility | Count 1, quarantined | Must be out of stock |
| Silently accept the old request alias | Only quantity supplied | Must reject |

**Open choices:**

| Evaluator decision | Proposed default |
| --- | --- |
| Which rename and external key? | units_available and explicit availableUnits. |
| Accept old custom request key temporarily? | No; reject it even alongside the new key. |
| Preserve string counts in runtime observations? | Yes. Standard ProtoJSON still uses int32 numbers. |
| Require default fields in ProtoJSON? | No; allow normal omission of zero. |

## H8 — Add `priority` with a default consumers must honour

**Label:** transfer.

**Baseline additions needed:** Use the existing `entity.v1` and `entity.v2`
pub/sub topics. Add a producer input that can distinguish an omitted priority
from explicit zero. Add consumer and forwarded-message presence observations
to all three runtimes. The new policy default is a business rule, not a proto3
schema default. Generated bindings must support optional scalar presence.

Old schema:

```proto
syntax = "proto3";
package simulation.v1;
message Entity {
  string entity_id = 1;
  string name = 2;
}
```

New schema:

```proto
syntax = "proto3";
package simulation.v1;
message Entity {
  string entity_id = 1;
  string name = 2;
  optional int32 priority = 3;
}
```

The `simulation.v2.Entity` schema and its topic remain unchanged.

**Draft `intended_behavior`:**

> Add optional int32 priority at field 3 to v1 Entity. In all three runtimes, a
> missing v1 priority has effective priority 5. A present priority is valid from
> 0 through 9 inclusive and is used exactly, including explicit zero. Reject a
> present value outside that range. Rejection produces no usable payload or
> successful acknowledgment. Successful v1 runtime fields contain priority as
> the effective JSON integer and priority_present as a boolean that reports
> actual protobuf presence. Preserve entity_id and name. A producer request with
> no priority creates an absent field, while an explicit value creates a present
> field. Forwarding must preserve that distinction. Do not materialize priority
> 5 on the wire merely because a consumer applied the default. Legacy messages
> without field 3 therefore observe priority 5 and priority_present false.
> Keep v2 schema, topic behavior, and observation fields unchanged; do not add
> either priority observation to v2. Every subscriber must enforce this policy
> from the delivered message itself.

Proto3 `int32 priority = 3` without `optional` would collapse absent and explicit
zero in the usual generated API. Proto3 does not allow a custom `[default = 5]`
for this scalar. The schema must retain presence while the consumer supplies
the policy default. Present 5 and absent priority have equal effective values
but different required presence and wire behavior.

**Boundary inputs and expected outputs:**

| Input or delivery | Effective priority | priority_present | Forwarded/new wire presence |
| --- | --- | --- | --- |
| Legacy v1 payload without field 3 | 5 | false | absent |
| V1 producer request omits priority | 5 | false | absent |
| V1 explicit priority 0 | 0 | true | present, value 0 |
| V1 explicit priority 1 | 1 | true | present, value 1 |
| V1 explicit priority 5 | 5 | true | present, value 5 |
| V1 explicit priority 9 | 9 | true | present, value 9 |
| V1 explicit priority -1 | REJECT | no successful observation | no usable payload or success ack |
| V1 explicit priority 10 | REJECT | no successful observation | no usable payload or success ack |
| V2 payload with entity_id `"v2-only"` | key absent | key absent | unchanged v2 semantics |

Check explicit zero using both the generated presence API and a payload where
field 3 is actually present. A JSON observation of zero alone proves nothing
about wire presence. Test each subscriber with independent inputs, including
legacy payloads, before any producer can supply a default on its behalf.

**Plausible wrong implementations:**

| Wrong behavior | Exposing input | Required distinction |
| --- | --- | --- |
| Use an implicit scalar and treat decoded zero as absent | Explicit priority 0 | Must observe 0 and present true |
| Use the protobuf scalar default as the business default | Absent priority | Must observe 5, not 0 |
| Apply the default only in producers | Legacy payload delivered directly | Every consumer must observe 5 |
| Write the effective default into forwarded messages | Absent priority | Must remain absent after forwarding |
| Infer absence by comparing the value with 5 | Explicit priority 5 | Must retain present true |
| Add priority handling to both topic versions | V2 payload | Both priority observation keys must stay absent |

**Open choices:**

| Evaluator decision | Proposed default |
| --- | --- |
| Business default and permitted values? | Default 5; explicit integers 0 through 9 are valid. |
| Distinguish absent from explicit zero and explicit 5? | Yes; expose presence and preserve it in forwarded messages. |
| Which entity version changes? | V1 only. V2 is a regression boundary. |
| Materialize a default on the wire? | No. Apply it only to effective consumer behavior. |

## Independent evaluator sign-off

No row below is preselected. An Accept decision applies to the exact reviewed
schema, baseline, requirement text, boundaries, and control proposals. A Change
decision must identify the replacement text or required edits. It is not an
approval to implement unresolved semantics. Review implementation evidence
again before sealing; this form only approves requirements.

| Case | Accept / Change / Reject (choose one) | Notes and resolved choices | Evaluator name | Date |
| --- | --- | --- | --- | --- |
| H1 | | | | |
| H2 parent | | | | |
| H2 minimal-semantics wording | | | | |
| H3 | | | | |
| H4 parent | | | | |
| H4 minimal-semantics wording | | | | |
| H5 | | | | |
| H6 | | | | |
| H7 | | | | |
| H8 | | | | |

Drafting-limitation disposition: use / revise / replace: ____________________

Reason and any independent re-authoring required: _________________________

Requirements revision reviewed (commit or document hash): _________________

Evaluator name: ____________________  Date: ____________________

Signature or recorded approval reference: ________________________________

Independence attestation, to be completed by the evaluator:

> I have not reviewed model outputs, model failure examples, or result summaries
> for this patch-generation evaluation. I reviewed these proposed requirements
> before case implementation. My decisions are based on the stated semantics
> and product needs. I have disclosed any other exposure that could affect my
> independence. I understand that no unmarked or unresolved case is approved.

Attestation accepted and signed: _________________________________________
