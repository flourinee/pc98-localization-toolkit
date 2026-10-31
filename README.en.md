# PC-98 Localization Toolkit

Ten PC-98 workflow skills, four bundled shared skills, and runnable Python tools for lossless text handling, evidence-backed translation, asset validation, fonts and source releases.

The locally modified IDA-MCP 0.8.1 source is included as a separate GPL-3.0-only program in [components/ida-mcp](components/ida-mcp/README.md), with upstream provenance, tests and plugin packaging. See [installation and offline verification](docs/ida-mcp.md). The skill installer does not install or restart that plugin, and the toolkit's GPLv2 license does not relicense it.

See the [Chinese guide](README.md) for module links and complete examples.

HDI packing supports dynamic cluster allocation and optional growth of the terminal FAT12/16 volume and image, including FAT tables and directory capacity. It preserves cluster identities and verifies complete file readback with an independent FAT reader in tests. See the [growth configuration and limits](skills/build-pc98-disk-toolchain/references/hdi-growth.md).

## Quick start

Python 3.11+ is required. CI targets Windows/Linux and Python 3.11/3.13.

```sh
python -m venv .venv
# Activate the environment, or invoke its Python executable directly.
python -m pip install -r requirements-dev.txt
python scripts/doctor.py
python scripts/check.py
python scripts/run_example.py --out .artifacts/example
```

The synthetic example runs locally with no game files, online model service, IDA or emulator. Its review records are explicitly static fixtures, not a real independent review.

```sh
python scripts/install.py install --dry-run
python scripts/install.py install --target /path/to/skills
python scripts/install.py verify --target /path/to/skills
python scripts/run_example.py --skills-dir /path/to/skills --out .artifacts/installed-example
python scripts/install.py uninstall --target /path/to/skills
python scripts/build_release.py --out dist
```

Git manages source history and recovery. The installer records the source commit and deployed file hashes, uses temporary transaction staging and creates no persistent backups. It checks modified files before replacement or removal. All fourteen skills use one flat sibling layout; no private .codex/.agents source tree is needed.

[Installation](docs/installation.md) · [Architecture](docs/architecture.md) · [Migration](docs/migration.md) · [Releases](docs/releasing.md)

Original code, instructions, documentation and synthetic fixtures are GPL-2.0-only. Third-party fonts retain their own terms, including the WQY font exception and the complete BoutiqueBitmap9x9 upstream composite notice. See [LICENSE](LICENSE), [NOTICE](NOTICE.md) and [third-party sources](THIRD_PARTY_NOTICES.md).

Native game decoders, driver execution, chip synthesis, runtime inputs and installer adapters remain project-specific. Tool tests do not certify a game's full playthrough or redistribution rights.

Each PC-98 skill starts with run-option confirmation and reuses choices already stated in the session. See [Run options](docs/run-options.md) for ten independent configs, CLI binding, plan/profile overrides and shared-skill inheritance. The installer includes pc98-runtime as a resource directory without adding a skill entrypoint.

`run_options.font_deployment` selects `emulator` (the compatible default) or `embedded` game-owned glyph resources. Embedded mode requires project-specific resource/loading/provider integration and cannot enable dual external emulator fonts. It retains source-pixel and OP checks; generating neutral glyphs does not prove game integration or independence from customized emulator fonts. See [provider contracts, memory and verification](skills/build-pc98-fonts/references/embedded-fonts.md).

Translation and release coordination share typed `translation_options`, including an optional local OpenAI-compatible drafting backend. Gap tools scan for missing translations, export a bound CSV and merge accepted rows with conflict checks. Review subagents must read the full text and complete glossary; faithful, reliable and accurate meaning takes priority in both translation and review. Local model output remains pending and does not prove review completion. See the [detailed usage guide](skills/translate-pc98-text/references/gap-exchange-and-local-model.md).

Every translation activity must remain blocked until all original game text has been extracted and source coverage verified, including branches, native UI and image text. This prerequisite also applies to agents, local models and gap writeback; review/runtime options cannot waive it. See the [full-extraction gate](skills/build-pc98-text-toolchain/references/full-extraction-gate.md).

Gap exports include a project-specific HANDOFF.md with source identity, scope, review settings and writeback instructions. Optional project notes are copied and bound to that batch; old v1 batches remain readable. See [project handoff usage](skills/translate-pc98-text/references/project-gap-handoff.md).

The opt-in enable_project_vcs switch reuses or initializes Git/local SVN for each project. All enabled project updates use explicit file checkpoints rather than old-file backups; see [setup and history](skills/build-pc98-release/references/project-version-control.md).

text_csv_layout=minimal provides exactly ID, original offset, draft, second-pass and final translation columns, with companion identity and gap-decision files. See [five-column exchange](skills/build-pc98-text-toolchain/references/minimal-csv.md).

Static acceptance requires a current [OP report](skills/build-pc98-text-toolchain/references/op-static-audit.md) for final consumer bytes: text must not become commands, and source controls, operands, ordering and semantic targets must remain intact. Missing/stale evidence blocks unified static success and localization release readiness even when runtime or review is omitted.
