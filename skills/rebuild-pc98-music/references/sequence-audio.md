# Sequence audio is a program


Identify whether a music file stores samples or bytecode for a resident driver. Recover driver installation/API, channels, instrument tables, hardware ports, IRQ, clock and timer updates. One useful implementation executes the unchanged verified driver and logs timestamped chip register writes, then feeds them to a pinned chip emulator.

Derive timestamps from actual timer-register changes. Specify loop termination per active channel, natural endings, release tail and fade; a timeout is failure, not a successful truncated track. Bound instructions, output duration and event count, and fail explicitly on unsupported driver hashes, unknown services/ports or chip modes.

Retain the event log as the lossless intermediate. Document mixer, resampler, normalization and filtering choices. Validate every final WAV by full readback (format, duration, non-silence, clipping), and decode every compressed output fully. Compare file-loading and memory-loading driver APIs when available; use an isolated emulator recording to check representative timing and sound. This does not establish analog hardware waveform identity or cycle-exact I/O timing.

CINEMA's 36 EMI files are uncompressed EMD sequences, not PCM. The verified EMD 1.77 driver hash is `46da93b84c4b4953077295c4bcb3c32f9e12ecf13065bf1810a74a25f95ba921`, with YM2203 ports 0188h/018Ah. A silent diagnostic using the emulator's default 0088h was rejected. The final converter records driver timer periods, natural/loop endings and all failures. See `tools/cinema_audio_format.md` and `work/audio-decode-20260922/` for project evidence; do not copy its timer/chip assumptions into another driver.

The skill bundles no game assets, driver binaries, extracted dialogue, or copyrighted music. Project paths above are optional evidence locations.

## Loop playback and envelope dispatch

Use the sibling `pc98-runtime` directory on the project adapter's Python import path. Supply verified driver data. Keep the hardware timer conversion, native queue and voice implementation in the project.

```python
from pc98_toolkit.music import common_loop, frame_loop, smooth_repeat, volume_update, write_loop

ticks = common_loop(channel_intro_period_ticks, end_tick)
loop = frame_loop(ticks, sample_rate, timer_changes)
write_loop(source_wav, new_wav, loop)
repeat_pcm = smooth_repeat(pcm, loop, channels, sample_width)
for start, stop, repeat_after in loop.queue(total_frames, passes, elapsed_frames):
    submit_frames(repeat_pcm if repeat_after else pcm, start, stop)
```

The default common period is the least common multiple of active channel periods. Provide the renderer's chosen end tick to select its last full period. Check the returned start against the intended musical downbeat. If the renderer needs a longer common multiple, pass its verified tick interval as a `Loop` to `frame_loop` and validate it with the audit plan. Keep fractional frame carry across timer changes. Never infer a loop by removing silence.

`write_loop` requires a new destination. `read_loop(path)` returns the marked interval or None. Natural endings use the original playback path. For repeats, prequeue the next region before the current region ends. The optional smoothing copy blends at most 512 frames toward the audio immediately preceding the loop start, limited by both available intro and body. Set blend to zero to disable. Always use original PCM for the last pass. A player ignoring sampler metadata needs the explicit queue.

Use a positive total pass count or None for infinite playback. Save continuous elapsed frames and pass count on pause or source switch. Recover the original position with `loop.position(elapsed_frames, total_frames, passes)` or restart the queue with that elapsed time. Preserve per-source clocks. Test device failure cleanup, repeated switches, the exact seam, and resume inside the final release.

For a verified driver where the SSG software envelope owns volume writes, handle each logical level command as follows.

```python
channel.volume, immediate = volume_update(level, channel.kind, channel.software_envelope)
if immediate:
    channel.volume_write()
```

Keep envelope updates and key-off handlers active. Compare register traces around the first beat and short notes, then compare PCM against an isolated reference. Log only command-triggered writes under `volume_events` as described in [the validation contract](audio-contract.md).

### Only You case study

MAKO.COM SHA-256 `954ae331cf598319f9161f3689639a09e2aa86574fa576a954917f4efb34caac` updates the logical volume at 1594h for F9. At 1920h it skips the immediate write on SSG when flag 0x20 is set. On T05 this preserved level 8 in register 9 on the first beat. Treat the opcode, offsets and flag as specific to that driver. Of 33 tracks, 29 looped, 22 had over a second of trailing silence and 10 had intros on every part. The project kept the final two-second release and the four natural endings intact. Derive each project's timing from its own evidence.
