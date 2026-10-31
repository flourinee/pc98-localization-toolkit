# Tool verification

Use an isolated Python environment and the repository requirements-dev.txt; installed-skill-only checks can use scripts/requirements-test.txt. From this skill directory:

    python -m unittest discover -s scripts -p test_pc98_suite.py -v
    python -m unittest discover -s ../localize-game-text-two-pass/scripts -p test_audit_review_ledger.py
    python ../build-pc98-fonts/scripts/font_container_adapter.py self-test
    python scripts/package_gpl_release.py verify

The integration suite uses synthetic script/audio/image data and the audited WQY source. Repository multi-source tests use the pinned BoutiqueBitmap9x9 fixture under tests/fixtures/fonts/boutique9 and its complete upstream notice. Missing required fixtures fail the repository suite. imageio-ffmpeg supplies a real decoder for the compressed-audio test. The runtime audio verifier itself accepts any explicitly available FFmpeg and reports missing capability as unverified.

Cases cover migration/identity, stale views, structural targets, scoped terminology, current independent-review metadata, complete audio readback, image/VRAM distinctions, stable fonts, dependency invalidation and extracted deterministic source packages. They establish tool behavior, not compatibility with a particular game's native engine. Preserve input hashes and scope for project-specific native tests separately.

From the repository root, python scripts/check.py runs the entire toolkit suite and an installed-copy example. OP tests cover cross-character command formation, valid command-looking trail bytes, swallowed/lost/inserted/reordered controls, operand changes, structural targets, missing/stale reports and disabled runtime checks. Minimal CSV tests cover exactly five fields, old masters/batches, stale identities and three-phase accepted-only writeback. Project VCS tests use real Git history, including unrelated staged-file preservation and literal paths; when svn/svnadmin are present they also create a local SVN repository, commit changes/deletion and read back an old revision. Linux CI installs SVN for that path; unsupported environments verify unavailable behavior. No game or emulator is required.

On 2026-10-23, the Windows/Python 3.11.6 toolkit run passed 195 unit/integration tests with zero skips, plus codec/font checks and installation/example/uninstallation checks. A separate WSL run used temporary extracted SVN 1.14.5 binaries to create revisions 1–3, read back the original version and verify deletion without .bak files. This records local tool coverage; the configured CI matrix and real game behavior are separate evidence scopes. The unchanged IDA-MCP component retains its separately dated offline verification in the repository's docs/ida-mcp.md.

On 2026-10-31, the same Windows/Python version passed 233 unit/integration tests with zero skips, plus the codec/font and deployment/example checks. The run includes 9 font-deployment cases (legacy defaults, mode conflicts, profile binding, preparation dependencies, explicit mode and downstream invalidation) and 29 synchronized NE candidate/relocation/patch-audit cases. These tests do not execute an embedded game renderer, prove ROM independence or establish a new native-game compatibility result; use the project-specific acceptance matrix in [embedded-fonts.md](../../build-pc98-fonts/references/embedded-fonts.md#验收与交付).
