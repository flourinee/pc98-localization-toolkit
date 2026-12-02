# PC-98 Localization Toolkit

Ten PC-98 workflow skills, four bundled shared skills, a shared Python runtime (`pc98-runtime` / `pc98_toolkit`), and runnable tools for lossless text handling, evidence-backed translation, asset validation, fonts, disk/NE toolchains, and source releases.

The locally modified IDA-MCP 0.8.1 source is included as a separate GPL-3.0-only program in [components/ida-mcp](components/ida-mcp/README.md), with upstream provenance, tests, and plugin packaging. See [installation and offline verification](docs/ida-mcp.md). The skill installer does not install or restart that plugin, and the toolkit's GPLv2 license does not relicense it.

[中文文档](README.md) · [Installation](docs/installation.md) · [Architecture](docs/architecture.md) · [Run options](docs/run-options.md) · [Development](docs/development.md) · [Migration](docs/migration.md) · [Releases](docs/releasing.md)

## Quick start

Python 3.11+ is required. CI targets Windows/Linux and Python 3.11/3.13. Clone the repository or extract the source archive for a version from [GitHub Releases](https://github.com/flourinee/pc98-localization-toolkit/releases), then run the commands from the source root.

```sh
python -m venv .venv
# Activate the environment, or invoke its Python executable directly.
python -m pip install -r requirements-dev.txt
python scripts/doctor.py
python scripts/check.py
python scripts/run_example.py --out .artifacts/example
```

Install [requirements.txt](requirements.txt) for runtime tools only, or [requirements-dev.txt](requirements-dev.txt) for full tests and static checks. Both entry points install hash-checked universal lockfiles (`requirements.lock`, `requirements-dev.lock`, and `components/ida-mcp/requirements.lock`), regenerated with `python scripts/lock_dependencies.py`.

`scripts/check.py` runs bundle validation, six required `unittest` suites (requiring structured nonempty results with zero failures/skips), tool self-tests, and flat-install smoke tests; pass `--coverage` for shared-runtime branch coverage reports. For code maintenance, also run `python scripts/check_quality.py` (Ruff + grouped Mypy checks) and `python -m pip check`. See [development and verification](docs/development.md).

The synthetic example runs locally with no game files, online model service, IDA, or emulator. Its review records are explicitly static fixtures, not a real review.

## Skill installation

```sh
python scripts/install.py install --dry-run
python scripts/install.py install --target /path/to/skills
python scripts/install.py verify --target /path/to/skills
python scripts/run_example.py --skills-dir /path/to/skills --out .artifacts/installed-example
python scripts/install.py uninstall --target /path/to/skills
```

Git manages source history and recovery. The installer deploys all fourteen skills plus the `pc98-runtime` resource directory (without adding an extra skill entrypoint) into one flat sibling layout; no private `.codex`/`.agents` source tree is needed. It records the source commit and deployed file hashes in receipt v2, uses isolated temporary staging beside the target for rollback, skips unchanged components during updates, creates no persistent backups, and checks modified files before replacement or removal.

## Contracts and workflow options

- **Full-extraction gate**: Every translation activity must remain blocked until all original game text has been extracted and source coverage verified, including branches, native UI, and image text. This prerequisite also applies to agents, local models, and gap writeback; review/runtime options cannot waive it. See the [full-extraction gate](skills/build-pc98-text-toolchain/references/full-extraction-gate.md).
- **Task contracts and run switches**: Each skill asks about key contract items before work, reuses choices already confirmed in the session, and chooses routine implementation details autonomously. Packaging requires passing static validation. `--config` supplies default options and optional `context` paths while explicit CLI flags override them. `run_options` defines eight boolean switches (dual emulator fonts, translation subagents, skipped review/second pass, runtime checks, music, CG extraction, HDI image build, and opt-in project VCS) plus `font_deployment=emulator|embedded`. See [run options](docs/run-options.md) and [execution contracts](skills/pc98-runtime/USAGE.md).
- **Plain-text one-pass translation, quality review, and offset-based structure restoration**: The current workflow is **structure separation → one-pass plain-text translation → plain-text proofreading → offset-based structure restoration → technical validation** (the shared skill keeps its `localize-game-text-two-pass` name for compatibility).
  - One translation pass meets all four quality requirements (accurate/faithful wording → character identity and voice → natural target-language syntax and Japanese-Chinese localization → source style grounded in full-text understanding), allowing minimal tradeoffs in 4→3→2→1 order only after meeting a strict inability threshold; proofreading verifies and fixes issues without counting as a second translation pass. `require_two_pass=false` and `skip_second_pass_and_review=false` are the defaults; `require_independent_review` and `require_full_read` remain explicit optional method switches. See [Japanese-Chinese localization notes](skills/localize-game-text-two-pass/references/japanese-chinese-localization.md) and opt-in [project paragraph reflow](skills/localize-game-text-two-pass/references/project-paragraph-reflow.md).
  - Before translation, inline controls, special symbols, variables, and placeholders are split into a fingerprinted sidecar while ordinary punctuation stays in prose (`skills/localize-game-text-two-pass/scripts/text_structure.py`). After plain-text proofreading, exact items are restored at `min(saved_plain_offset, reviewed_length)` in Unicode code points, preserving source order on ties and overflow (`skills/translate-pc98-text/scripts/restore_text_structure.py` for PC-98 batches). Plain candidate directories containing `structures.json` are rejected by direct `import` until restored. See the [text structure roundtrip contract](skills/localize-game-text-two-pass/references/text-structure-roundtrip.md).
  - Before translation, ask the developer to confirm `allow_localized_adaptation=null|false|true` (default `null`) on whether faithful localization may reorder presentation/wording, add contextual slang or short notes, and adjust controls; actual structural remapping and control rewrites remain project-adapter responsibilities. See [localized adaptation](skills/translate-pc98-text/references/translation-contract.md#localized-adaptation).
  - Faithful translation and later content editing remain separate assignments, with source-attributed notes and branch-level scope review; see [faithfulness and content notes](skills/localize-game-text-two-pass/references/faithfulness-and-content-notes.md) and [branch-level scope review](skills/localize-game-text-two-pass/references/restricted-content-scope-review.md).
- **Local models, gap exchange, and project handoffs**: Translation and release coordination share typed `translation_options`, including an optional local OpenAI-compatible backend (`local-openai`). `local_model.py` produces plain-text candidates with `structures.json`, `plain-review.json`, and pending-only CSV rows. Gap tools scan missing translations, export a fingerprinted batch with a project-specific `HANDOFF.md` (and optional hash-bound project notes), and merge accepted rows with conflict checks after restoration. See [gap exchange and local models](skills/translate-pc98-text/references/gap-exchange-and-local-model.md) and [project handoff usage](skills/translate-pc98-text/references/project-gap-handoff.md).
- **Minimal five-column CSV and mandatory OP static acceptance**: `text_csv_layout=minimal` exports exactly `id`, `offset` (original file offset), `translation_draft`, `translation_second` (legacy/explicit extra-translation column, not populated by ordinary proofreading), and `translation_final`, with companion identity and decision files; masters and normal imports use structure-restored text. See [five-column exchange](skills/build-pc98-text-toolchain/references/minimal-csv.md). Static acceptance requires a current [OP report](skills/build-pc98-text-toolchain/references/op-static-audit.md) for final consumer bytes: text must not become commands, and source controls, operands, ordering, and semantic targets must remain intact. Missing or stale OP evidence blocks unified static success, localization `pack` completion, and release readiness even when runtime or review checks are omitted.
- **Embedded vs. emulator fonts**: `run_options.font_deployment` selects `emulator` (default) or `embedded` game-owned glyph resources. Embedded mode requires project-specific resource/loading/provider integration and cannot enable dual external emulator fonts. See [embedded fonts](skills/build-pc98-fonts/references/embedded-fonts.md).
- **Win16 NE branch**: PC-98 Windows 3.x / Win16 games use [build-pc98-ne-toolchain](skills/build-pc98-ne-toolchain/SKILL.md), preserving protected-mode selector/far-pointer and GDI font constraints (distinct from DOS MZ and PE), with offline `RT_STRING` rebuilding, native-string candidate scanning, relocation expansion, and code-patch auditing; see [code patch audit](skills/build-pc98-ne-toolchain/references/ne-code-patch-audit.md).
- **HDI dynamic growth and opt-in project VCS**: HDI packing supports dynamic cluster allocation and optional growth of the terminal FAT12/16 volume and image, preserving cluster identities and verified with an independent FAT reader in tests; see [growth configuration and limits](skills/build-pc98-disk-toolchain/references/hdi-growth.md). The opt-in `enable_project_vcs` switch reuses or initializes Git or local SVN for each project so updates use explicit checkpoints instead of old-file backups; see [project version control](skills/build-pc98-release/references/project-version-control.md).

Native game decoders, driver execution, chip synthesis, runtime inputs, and installer adapters remain project-specific. Tool tests do not certify a game's full playthrough or redistribution rights.

Recovered, hash-bound OP specifications can now generate a parser and static interpreter, including conservative control-flow graphs, bounded state execution and semantic event traces. Generated adapters integrate with existing OP audits. See the [specification and CLI contract](skills/build-pc98-text-toolchain/references/static-interpreter.md) and [runnable synthetic example](examples/static-interpreter/README.md).

## Versions and releases

The [GitHub repository](https://github.com/flourinee/pc98-localization-toolkit) tracks source history through commits and version tags. Identify the tag and commit for each release. GitHub Releases automatically provide `Source code (zip)` and `Source code (tar.gz)` for the tag, so uploading another copy of the same source is usually unnecessary.

Runnable release assets still need the Python scripts, skills, shared runtime, resources, dependency instructions, and applicable licenses required to use them. Binary distributions must still meet the corresponding-source requirements of the applicable GPL licenses.

For offline delivery, a per-file manifest and separate checksums, or release-tool verification, optionally build and verify a source package from a clean committed Git checkout (or a non-Git tree with `SOURCE_MANIFEST.json` / `--source-manifest`):

```sh
python scripts/build_release.py --out dist
python scripts/build_release.py --verify-dir dist
python scripts/build_release.py --verify dist/pc98-localization-toolkit-0.2.0.zip
```

This custom ZIP includes source, licenses, tests, and synthetic examples, with an internal `SOURCE_MANIFEST.json` and atomically published `SHA256SUMS`. Fixed entry order, timestamps, permissions, and stored members make it reproducible without depending on zlib versions; `--verify-dir` verifies both `SHA256SUMS` and every ZIP in the directory. GitHub's automatic source archives do not contain these extra manifests and cannot be checked with `--verify` / `--verify-dir`. See the [release procedure](docs/releasing.md).

## Open-source acknowledgments

Thank you to the authors and maintainers of these projects for the code, fonts, implementation references, and runtime or test support used by this toolkit:

| Project | Use in this toolkit |
|---|---|
| [Captain-AI-Hub/IDA-MCP](https://github.com/Captain-AI-Hub/IDA-MCP) | Upstream of the separate IDA-MCP component. The repository preserves the 0.8.1 baseline, local modifications, and GPL-3.0-only terms; see [provenance](components/ida-mcp/UPSTREAM.json). |
| [mahmoudimus/ida-sigmaker](https://github.com/mahmoudimus/ida-sigmaker) | Signature generation and scanning engine embedded in IDA-MCP. The original attribution and MIT notice remain in [_sigmaker.py](components/ida-mcp/ida_mcp/_sigmaker.py). |
| [AmusementClub/Wenquanyi-Bitmap-Song-TTF](https://github.com/AmusementClub/Wenquanyi-Bitmap-Song-TTF) and the original WenQuanYi authors | Converted bitmap Song TTF, corresponding PCF, and conversion notes used for font construction and verification. See the original [authors list](skills/build-pc98-fonts/assets/common/FONT_SOURCE_AND_LICENSES/WQY_AUTHORS.txt). |
| [scott0107000/BoutiqueBitmap9x9](https://github.com/scott0107000/BoutiqueBitmap9x9) | Unmodified version 1.93 font used for multi-source font regression tests. Thanks also to its upstream M+, BestTen-DOT, and Fusion Pixel contributors; full attribution and terms are in the [upstream notice](tests/fixtures/fonts/boutique9/OFL-BoutiqueBitmap9x9.txt). |
| [joncampbell123/dosbox-x](https://github.com/joncampbell123/dosbox-x) | Optional PC-98 runtime verification environment and source reference for HDI/FDI, IPL1, and FAT field semantics. The referenced revision is documented in the [format notes](skills/build-pc98-disk-toolchain/references/formats.md). |
| [python-pillow/Pillow](https://github.com/python-pillow/Pillow), [fonttools/fonttools](https://github.com/fonttools/fonttools) | Image processing, font reading, native glyph canvases, and glyph construction. |
| [yaml/pyyaml](https://github.com/yaml/pyyaml) | Skill metadata and YAML configuration validation. |
| [imageio/imageio-ffmpeg](https://github.com/imageio/imageio-ffmpeg), [FFmpeg/FFmpeg](https://github.com/FFmpeg/FFmpeg) | Audio decoding and output verification; tests obtain an independently installed FFmpeg through imageio-ffmpeg. |
| [nathanhi/pyfatfs](https://github.com/nathanhi/pyfatfs) | Independent FAT file readback in disk-growth regression tests. |
| [astral-sh/ruff](https://github.com/astral-sh/ruff), [python/mypy](https://github.com/python/mypy), [coveragepy/coveragepy](https://github.com/coveragepy/coveragepy), [python-jsonschema/jsonschema](https://github.com/python-jsonschema/jsonschema), [astral-sh/uv](https://github.com/astral-sh/uv) | Static diagnostics, grouped type checking, branch coverage reporting, schema contract tests, and universal dependency locking. |

The separate IDA-MCP component also uses [FastMCP](https://github.com/PrefectHQ/fastmcp), [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk), [Starlette](https://github.com/Kludex/starlette), [Uvicorn](https://github.com/Kludex/uvicorn), [Pydantic](https://github.com/pydantic/pydantic), [pytest](https://github.com/pytest-dev/pytest), and [Colorama](https://github.com/tartley/colorama). Thank you for the protocol, server, validation, and testing support.

The WQY conversion project's [upstream notes](skills/build-pc98-fonts/assets/common/FONT_SOURCE_AND_LICENSES/AMUSEMENTCLUB_README.md) also credit [pcf2bdf](https://github.com/ganaware/pcf2bdf) and [Bits’N’Picas](https://github.com/kreativekorp/bitsnpicas) in its conversion workflow.

Each project retains its own attribution and license. See [third-party notices](THIRD_PARTY_NOTICES.md) and [third_party.json](third_party.json) for bundled files and provenance hashes, and the [runtime](requirements.txt), [test](requirements-dev.txt), and [IDA-MCP](components/ida-mcp/requirements.txt) dependency declarations for versions.

## License

Original code, instructions, documentation, and synthetic fixtures are **GPL-2.0-only**. Third-party fonts retain their own terms, including the WQY font exception and the complete BoutiqueBitmap9x9 upstream composite notice. See [LICENSE](LICENSE), [NOTICE.md](NOTICE.md), and [third-party sources](THIRD_PARTY_NOTICES.md).
