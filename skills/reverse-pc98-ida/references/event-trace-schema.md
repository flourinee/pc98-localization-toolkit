# Interpreter event trace schema

Emit one JSON event per semantic action, in execution order. A trace may be a JSON array or an object containing `events`.

```json
{
  "format": "pc98-engine-event-trace-v1",
  "scene": "REVIVE_KATIE",
  "events": [
    {
      "index": 17,
      "kind": "control",
      "name": "wait_frames",
      "opcode_hex": "21 03",
      "file_offset": 4660,
      "parameters": {"frames": 30},
      "state_before": {"timer": 0, "cursor_x": 12},
      "state_after": {"timer": 30, "cursor_x": 12}
    }
  ]
}
```

Recommended `kind` values:

- `text`: text emission; keep length/glyph count and cursor effects separate from localized wording;
- `control`: script opcode or macro;
- `cursor`: cursor/line/page change;
- `wait`: frame/time/input wait;
- `animation`: animation start, frame, counter, stop;
- `branch`: condition, value, target, taken state;
- `call` / `return`: script or engine call flow;
- `audio`: music, PCM, FM, stop/fade;
- `resource`: image/animation/script load;
- `state`: other named state mutation.

Trace both `state_before` and `state_after` for timing-critical events. Preserve opcode bytes and script offsets as evidence, but compare semantics separately from relocation-dependent addresses.

## Comparison profiles

Default comparison ignores localized text content and unstable evidence fields such as timestamps and runtime addresses while retaining event kind/order, parameters, and state transitions. Use full comparison when validating a no-edit round trip.

For two analogous scenes, align by semantic phase first—preparation, injection, countdown, reaction, result—then compare within each phase. A missing wait/animation event is more informative than a large raw byte diff after variable-length translation.

## Regression acceptance

- no unexpected insertion, deletion, or reordering of controls;
- branch conditions and taken targets agree for the same test state;
- waits and animation counters agree;
- cursor state agrees after each rendered unit or macro;
- call/return balance agrees;
- audio/resource cues occur in the same semantic phase;
- all intended differences are recorded and reviewed.
