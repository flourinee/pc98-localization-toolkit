# Audio validation plan

audit_audio.py accepts --plan, --report and optional --ffmpeg. A pc98-audio-validation-v1 plan has nonempty tracks. Paths resolve relative to the plan or may be absolute.

Each track requires path, sha256, ending (natural/loop), expected_duration_seconds, and ending_evidence {path,sha256}. The evidence must be the hash-bound driver/event report for that end. Loop tracks require active_channels and loops_per_channel with exactly those channels and positive counts. budget_exhausted is failure.

Optional tail_seconds/fade_seconds describe the render; expected_duration_seconds includes the complete deliverable. duration_tolerance_seconds defaults to one output sample; justify changes for lossy/container timing. decode_timeout_seconds defaults to 120, with timeout recorded as failure. max_full_scale_samples defaults to zero and is a review tolerance.

The PCM scanner fully reads integer 8/16/24/32-bit WAV, verifies declared frame size, and reports peak/RMS/nonzero/full-scale counts. Truncated or silent output fails. Full-scale samples are clipping-review candidates rather than proof of analog clipping. Other formats use strict FFmpeg decode of all audio streams to WAV; missing decoding capability is unverified, never verified.

File checks validate declared ending-evidence identity, not its semantic truth. Retain driver hashes, actual timer changes, channel events, chip clocks, instruction/event/duration budgets and unsupported-service failures. The skill supplies this contract and verifier, not a universal driver runtime or cycle-accurate claim.
