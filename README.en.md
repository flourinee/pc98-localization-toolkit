# PC-98 Localization Toolkit

Ten PC-98 workflow skills, four bundled shared skills, and runnable Python tools for lossless text handling, evidence-backed translation, asset validation, fonts and source releases.

The locally modified IDA-MCP 0.8.1 source is included as a separate GPL-3.0-only program in [components/ida-mcp](components/ida-mcp/README.md), with upstream provenance, tests and plugin packaging. See [installation and offline verification](docs/ida-mcp.md). The skill installer does not install or restart that plugin, and the toolkit's GPLv2 license does not relicense it.

See the [Chinese guide](README.md) for module links and complete examples.

HDI packing supports dynamic cluster allocation and optional growth of the terminal FAT12/16 volume and image, including FAT tables and directory capacity. It preserves cluster identities and verifies complete file readback with an independent FAT reader in tests. See the [growth configuration and limits](skills/build-pc98-disk-toolchain/references/hdi-growth.md).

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

The synthetic example runs locally with no game files, online model service, IDA or emulator. Its review records are explicitly static fixtures, not a real independent review.

```sh
python scripts/install.py install --dry-run
python scripts/install.py install --target /path/to/skills
python scripts/install.py verify --target /path/to/skills
python scripts/run_example.py --skills-dir /path/to/skills --out .artifacts/installed-example
python scripts/install.py uninstall --target /path/to/skills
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

Recovered, hash-bound OP specifications can now generate a parser and static interpreter, including conservative control-flow graphs, bounded state execution and semantic event traces. Generated adapters integrate with existing OP audits. See the [specification and CLI contract](skills/build-pc98-text-toolchain/references/static-interpreter.md) and [runnable synthetic example](examples/static-interpreter/README.md).

## Versions and releases

The [GitHub repository](https://github.com/flourinee/pc98-localization-toolkit) tracks source history through commits and version tags. Identify the tag and commit for each release. GitHub Releases automatically provide `Source code (zip)` and `Source code (tar.gz)` for the tag, so uploading another copy of the same source is usually unnecessary.

Runnable release assets still need the Python scripts, skills, shared runtime, resources, dependency instructions and applicable licenses required to use them. Binary distributions must still meet the corresponding-source requirements of the applicable GPL licenses.

For offline delivery, a per-file manifest and separate checksums, or release-tool verification, optionally build a source package:

```sh
python scripts/build_release.py --out dist
python scripts/build_release.py --verify dist/pc98-localization-toolkit-0.2.0.zip
```

This custom ZIP includes source, licenses, tests and synthetic examples, with an internal `SOURCE_MANIFEST.json` and external `SHA256SUMS`. Fixed entry order, timestamps, permissions and stored members make it reproducible without depending on zlib versions. GitHub's automatic source archives do not contain these extra manifests and cannot be checked with this `--verify` command. See the [release procedure](docs/releasing.md).

## Open-source acknowledgments

Thank you to the authors and maintainers of these projects for the code, fonts, implementation references and runtime or test support used by this toolkit:

| Project | Use in this toolkit |
|---|---|
| [Captain-AI-Hub/IDA-MCP](https://github.com/Captain-AI-Hub/IDA-MCP) | Upstream of the separate IDA-MCP component. The repository preserves the 0.8.1 baseline, local modifications and GPL-3.0-only terms; see [provenance](components/ida-mcp/UPSTREAM.json). |
| [mahmoudimus/ida-sigmaker](https://github.com/mahmoudimus/ida-sigmaker) | Signature generation and scanning engine embedded in IDA-MCP. The original attribution and MIT notice remain in [_sigmaker.py](components/ida-mcp/ida_mcp/_sigmaker.py). |
| [AmusementClub/Wenquanyi-Bitmap-Song-TTF](https://github.com/AmusementClub/Wenquanyi-Bitmap-Song-TTF) and the original WenQuanYi authors | Converted bitmap Song TTF, corresponding PCF and conversion notes used for font construction and verification. See the original [authors list](skills/build-pc98-fonts/assets/common/FONT_SOURCE_AND_LICENSES/WQY_AUTHORS.txt). |
| [scott0107000/BoutiqueBitmap9x9](https://github.com/scott0107000/BoutiqueBitmap9x9) | Unmodified version 1.93 font used for multi-source font regression tests. Thanks also to its upstream M+, BestTen-DOT and Fusion Pixel contributors; full attribution and terms are in the [upstream notice](tests/fixtures/fonts/boutique9/OFL-BoutiqueBitmap9x9.txt). |
| [joncampbell123/dosbox-x](https://github.com/joncampbell123/dosbox-x) | Optional PC-98 runtime verification environment and source reference for HDI/FDI, IPL1 and FAT field semantics. The referenced revision is documented in the [format notes](skills/build-pc98-disk-toolchain/references/formats.md). |
| [python-pillow/Pillow](https://github.com/python-pillow/Pillow), [fonttools/fonttools](https://github.com/fonttools/fonttools) | Image processing, font reading, native glyph canvases and glyph construction. |
| [yaml/pyyaml](https://github.com/yaml/pyyaml) | Skill metadata and YAML configuration validation. |
| [imageio/imageio-ffmpeg](https://github.com/imageio/imageio-ffmpeg), [FFmpeg/FFmpeg](https://github.com/FFmpeg/FFmpeg) | Audio decoding and output verification; tests obtain an independently installed FFmpeg through imageio-ffmpeg. |
| [nathanhi/pyfatfs](https://github.com/nathanhi/pyfatfs) | Independent FAT file readback in disk-growth regression tests. |

The separate IDA-MCP component also uses [FastMCP](https://github.com/PrefectHQ/fastmcp), [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk), [Starlette](https://github.com/Kludex/starlette), [Uvicorn](https://github.com/Kludex/uvicorn), [Pydantic](https://github.com/pydantic/pydantic), [pytest](https://github.com/pytest-dev/pytest) and [Colorama](https://github.com/tartley/colorama). Thank you for the protocol, server, validation and testing support.

The WQY conversion project's [upstream notes](skills/build-pc98-fonts/assets/common/FONT_SOURCE_AND_LICENSES/AMUSEMENTCLUB_README.md) also credit [pcf2bdf](https://github.com/ganaware/pcf2bdf) and [Bits’N’Picas](https://github.com/kreativekorp/bitsnpicas) in its conversion workflow.

Each project retains its own attribution and license. See [third-party notices](THIRD_PARTY_NOTICES.md) and [third_party.json](third_party.json) for bundled files and provenance hashes, and the [runtime](requirements.txt), [test](requirements-dev.txt) and [IDA-MCP](components/ida-mcp/requirements.txt) dependency declarations for versions.
