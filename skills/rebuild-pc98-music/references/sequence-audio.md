# Sequence audio is a program


Identify whether a music file stores samples or bytecode for a resident driver. Recover driver installation/API, channels, instrument tables, hardware ports, IRQ, clock and timer updates. One useful implementation executes the unchanged verified driver and logs timestamped chip register writes, then feeds them to a pinned chip emulator.

Derive timestamps from actual timer-register changes. Specify loop termination per active channel, natural endings, release tail and fade; a timeout is failure, not a successful truncated track. Bound instructions, output duration and event count, and fail explicitly on unsupported driver hashes, unknown services/ports or chip modes.

Retain the event log as the lossless intermediate. Document mixer, resampler, normalization and filtering choices. Validate every final WAV by full readback (format, duration, non-silence, clipping), and decode every compressed output fully. Compare file-loading and memory-loading driver APIs when available; use an isolated emulator recording to check representative timing and sound. This does not establish analog hardware waveform identity or cycle-exact I/O timing.

CINEMA's 36 EMI files are uncompressed EMD sequences, not PCM. The verified EMD 1.77 driver hash is `46da93b84c4b4953077295c4bcb3c32f9e12ecf13065bf1810a74a25f95ba921`, with YM2203 ports 0188h/018Ah. A silent diagnostic using the emulator's default 0088h was rejected. The final converter records driver timer periods, natural/loop endings and all failures. See `tools/cinema_audio_format.md` and `work/audio-decode-20260922/` for project evidence; do not copy its timer/chip assumptions into another driver.

The skill bundles no game assets, driver binaries, extracted dialogue, or copyrighted music. Project paths above are optional evidence locations.
