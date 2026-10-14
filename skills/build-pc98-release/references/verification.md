# Tool verification

Use an isolated Python environment and the repository requirements-dev.txt; installed-skill-only checks can use scripts/requirements-test.txt. From this skill directory:

    python -m unittest discover -s scripts -p test_pc98_suite.py -v
    python -m unittest discover -s ../localize-game-text-two-pass/scripts -p test_audit_review_ledger.py
    python ../build-pc98-fonts/scripts/font_container_adapter.py self-test
    python scripts/package_gpl_release.py verify

The integration suite uses synthetic script/audio/image data and the audited WQY source. Repository multi-source tests use the pinned BoutiqueBitmap9x9 fixture under tests/fixtures/fonts/boutique9 and its complete upstream notice. Missing required fixtures fail the repository suite. imageio-ffmpeg supplies a real decoder for the compressed-audio test. The runtime audio verifier itself accepts any explicitly available FFmpeg and reports missing capability as unverified.

Cases cover migration/identity, stale views, structural targets, scoped terminology, current independent-review metadata, complete audio readback, image/VRAM distinctions, stable fonts, dependency invalidation and extracted deterministic source packages. They establish tool behavior, not compatibility with a particular game's native engine. Preserve input hashes and scope for project-specific native tests separately.
