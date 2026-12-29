# Audio validation plan

audit_audio.py accepts --plan, --report and optional --ffmpeg. A pc98-audio-validation-v1 plan has nonempty tracks. Paths resolve relative to the plan or may be absolute.

Each track requires path, sha256, ending (natural/loop), expected_duration_seconds, and ending_evidence {path,sha256}. The evidence must be the hash-bound driver/event report for that end. Loop tracks require active_channels and loops_per_channel with exactly those channels and positive counts. budget_exhausted is failure.

Optional tail_seconds/fade_seconds describe the render; expected_duration_seconds includes the complete deliverable. duration_tolerance_seconds defaults to one output sample; justify changes for lossy/container timing. decode_timeout_seconds defaults to 120, with timeout recorded as failure. max_full_scale_samples defaults to zero and is a review tolerance.

The PCM scanner fully reads integer 8/16/24/32-bit WAV, verifies declared frame size, and reports peak/RMS/nonzero/full-scale counts. Truncated or silent output fails. Full-scale samples are clipping-review candidates rather than proof of analog clipping. Other formats use strict FFmpeg decode of all audio streams to WAV; missing decoding capability is unverified, never verified.

File checks validate declared ending-evidence identity, not its semantic truth. Retain driver hashes, actual timer changes, channel events, chip clocks, instruction/event/duration budgets and unsupported-service failures. The skill supplies this contract and verifier, not a universal driver runtime or cycle-accurate claim.

## Optional per-track checks for v1

Legacy plans may omit the optional fields. A verified track passed the requested checks. Record device playback and driver evidence in the project. A damaged RIFF/WAVE input fails PCM validation. Other formats use FFmpeg when available.

For PCM WAV use `"loop": null` on natural endings to check absence of a sampler loop. On loop tracks supply the following fields alongside the existing file, duration and evidence entries. This synthetic example uses 8 kHz, 12 frames, and two release frames.

```json
{
  "ending": "loop",
  "active_channels": ["a", "b"],
  "loops_per_channel": {"a": 3, "b": 2},
  "tail_seconds": 0.00025,
  "loop": {
    "start": 3, "end_exclusive": 10,
    "loop_ticks": [2, 8],
    "channel_intro_period_ticks": {"a": [0, 2], "b": [2, 3]},
    "timers": [[0, 0.0001875], [4, 0.000125]]
  }
}
```

- `start` and `end_exclusive` count sample frames. Require one forward, whole-frame, infinite WAV `smpl` loop with inclusive end equal to `end_exclusive - 1`. All frames after that boundary must match `tail_seconds` rounded to frames (default zero). Include fade occurring inside the release only once.
- Provide both tick fields for period checks. Each active channel supplies intro length and period in ticks. A valid loop starts after all intros and spans an integral number of every period. Optional `timers` replay up to 10 million ticks using strictly increasing pairs of tick and seconds per tick, starting at zero. Preprocess hardware updates into effective durations using the same clock and rounding as the renderer.
- The report gives intro, loop and tail lengths in frames, signed first-minus-last PCM differences per channel and timing coverage (`unverified`, `periods`, or `periods_and_frames`). A sample delta alone cannot establish an audible click.

For a confirmed envelope-owned SSG profile, add logical volume commands in execution order. Capture only the immediate volume-register writes caused by each command. Exclude later envelope ticks, key-off and mixer changes. Retain the raw trace with the hashed ending evidence.

```json
{
  "volume_events": [
    {"tick":0,"channel":"4","kind":"ssg","software_envelope":true,"level":64,"writes":[]}
  ],
  "volume_events_before": [
    {"tick":0,"channel":"4","kind":"ssg","software_envelope":true,"level":64,"writes":[0]}
  ]
}
```

The optional baseline must match every command identity in order. Current mismatches fail the track. Historical issues remain diagnostic. The check detects unexpected immediate writes (including zero) and missing writes on FM or ordinary SSG. Driver-specific gain conversion and actual note timing still require trace comparison.
