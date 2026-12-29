# PC-98 Localization Toolkit

[Synthetic benchmarks and backend selection](docs/performance-b8-b15.md)

[![CI](https://github.com/flourinee/pc98-localization-toolkit/actions/workflows/ci.yml/badge.svg?branch=cpp20)](https://github.com/flourinee/pc98-localization-toolkit/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/flourinee/pc98-localization-toolkit)](https://github.com/flourinee/pc98-localization-toolkit/releases)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB)](requirements.txt)
[![License: GPL-2.0-only](https://img.shields.io/badge/license-GPL--2.0--only-blue)](LICENSE)

[中文](README.md) · [Quick start](#quick-start) · [Choose skills and trim the download](docs/skill-selection.md#english-quick-guide) · [Install or update skills](#install-or-update-skills) · [Skill index](#pc-98-skills) · [Changelog](CHANGELOG.md)

Localize **PC-98 DOS and Windows 3.x (Win16) games** with 14 agent skills and a Python CLI. Extract scripts, review translations, preview text layout and build separate DOS and Win16 resources from one reviewed translation table. The toolkit parses the output again to check commands, jump targets and size limits.

**[v0.5.0 release](https://github.com/flourinee/pc98-localization-toolkit/releases/tag/v0.5.0)** · [Source ZIP](https://github.com/flourinee/pc98-localization-toolkit/releases/download/v0.5.0/pc98-localization-toolkit-0.5.0.zip) · [SHA256SUMS](https://github.com/flourinee/pc98-localization-toolkit/releases/download/v0.5.0/SHA256SUMS) · [Upgrade guide](docs/migration.md)

## New in 0.5.0

The [offline walkthrough](docs/workflows-0.5.md) covers sliding windows on existing CSVs, grouped logs, original text or compact VM traces and incremental builds. Listening assignments go to people by default.

[Report views](skills/pc98-runtime/report-views.md) · [CSV windows](skills/translate-pc98-text/references/csv-window.md) · [Batch registration](skills/build-pc98-release/references/batch-registration.md) · [Target impact](skills/build-pc98-release/references/build-impact.md) · [Human listening](skills/rebuild-pc98-music/references/human-listening.md)

[Linked builds](skills/build-pc98-release/references/production.md#从主清单联合构建多页) read the text master, ordered target overrides and custom font slots. Calls follow records on the destination page. Each target includes its own OP audit report.

## Quick start

Use Python 3.11 or later. The synthetic examples include scripts, translations and fonts. After dependency installation they run offline without a game disc, IDA, an emulator or a C++ compiler.

Current branch **cpp20** · If you downloaded the source ZIP, extract it and skip the clone step.

```sh
git clone --branch cpp20 https://github.com/flourinee/pc98-localization-toolkit.git
cd pc98-localization-toolkit
```

Create and activate a virtual environment at the source root. Choose the commands for your shell.

**Windows PowerShell**

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

**Linux**

```sh
python3 -m venv .venv
. .venv/bin/activate
```

Install the [runtime dependencies](requirements.txt), check the environment and run the [minimal project](examples/minimal-project/README.md).

```sh
python -m pip install -r requirements.txt
python scripts/doctor.py
python scripts/run_example.py --out .artifacts/example
```

Open `.artifacts/example/example-report.json`. All three fields should be `true`.

| Field | What it checks |
|---|---|
| `ok` | The build, translation audit and glyph generation completed successfully. |
| `no_edit_identity` | Rebuilding without edits produces exactly the original bytes. |
| `semantic_reference_preserved` | References still reach the same logical targets after the text changes length. |

## Build and layout examples

```mermaid
flowchart LR
    A["Extract scripts"] --> B["Translate and review layout"]
    B --> C["DOS build"]
    B --> D["Win16 build"]
    C --> E["Verify bytes and routes"]
    D --> E
    E --> F["Release patch"]
```

### Check longer translations and both branches

The [two-target example](examples/production/plan.json) replaces `NO` with `LONG`. The script grows from 26 to 28 bytes. Its branch target moves from 12 to 14 and its call target from 23 to 25. Build both targets, then run both paths against the rebuilt DOS stream.

```sh
python skills/build-pc98-release/scripts/production.py build --plan examples/production/plan.json --out .artifacts/targets
python skills/build-pc98-text-toolchain/scripts/static_interpreter.py explore --spec examples/static-interpreter/op-spec.json --input .artifacts/targets/dos/stream.bin --file-name SCENE.BIN --plan examples/production/routes.json --output .artifacts/routes.json
```

- Check both output sizes and hashes in `.artifacts/targets/targets.json`. Each target has a `relocation.json` with the old and new record positions and address fixes.
- Open `.artifacts/routes.json` to inspect the text, state and drawing positions for each value of `choice`. Expect `YES` for `true` and `LONG` for `false`. Both paths should end with `halted`, and `unobserved` should be empty.
- Both targets use the same synthetic script with separate limits of 28 and 32 bytes. A real project needs verified opcode rules, file layouts and window metrics. See [relocation rules](skills/build-pc98-text-toolchain/references/static-interpreter.md) and [state exploration](skills/build-pc98-text-toolchain/references/state-exploration.md).

### Open the layout editor

Preview the three Chinese translations from the quick start. Save this sample window profile as `.artifacts/windows.json`. Dimensions are in pixels.

```json
{"initial": "body", "windows": {"body": {"width": 416, "height": 64}}}
```

```sh
python skills/build-pc98-text-toolchain/scripts/layout_editor.py --manifest .artifacts/example/text-manifest.json --profile .artifacts/windows.json --out .artifacts/edition
```

The editor uses Tk. Press `Ctrl+Enter` to confirm a row and `Ctrl+S` to export to a separate directory. Append `--export` to run without a display. Use the exported `reviewed.json` in the matching project's build plan. The two examples use different record IDs, so keep their translation tables separate.

[Editor controls and name samples](skills/build-pc98-text-toolchain/references/layout-editor.md) · [Screen audits, save migration, patches and disc commands](skills/build-pc98-release/references/production.md)

## Choose a branch

| Branch | Use |
|---|---|
| [`cpp20`](https://github.com/flourinee/pc98-localization-toolkit/tree/cpp20) | Default for everyday use and the source of the v0.5.0 ZIP. The C++20 extension is optional. |
| [`python`](https://github.com/flourinee/pc98-localization-toolkit/tree/python) | Python-only distribution of the shared workflows, with no C++ build jobs. |
| [`main`](https://github.com/flourinee/pc98-localization-toolkit/tree/main) | C++26 experiments. Compilers with `<meta>` use static reflection for field names and tuple conversion. |

## Install or update skills

For scripts and layout, select `--skill build-pc98-text-toolchain`. For translation and review, select `--skill translate-pc98-text`. The installer resolves dependencies. See [task presets, smaller installs and sparse checkouts](docs/skill-selection.md#english-quick-guide).

The examples work without installing the skills. The installer deploys all fourteen skills and the shared `pc98-runtime` directory to `$CODEX_HOME/skills`, defaulting to `~/.codex/skills` when `CODEX_HOME` is unset. Each invocation targets one directory. If you also maintain `~/.agents/skills`, repeat the install and verify commands with `--target "$HOME/.agents/skills"` on each invocation.

### Python-only installation

Use these commands for a fresh Python installation or to remove the extension. **To keep C++20 acceleration, follow the [native update instructions](#install-or-update-the-c20-extension).** The preview field `remove_native` tells you whether the installer will remove an existing extension.

```sh
python scripts/install.py install --dry-run
python scripts/install.py install
python scripts/install.py verify
```

### Install or update the C++20 extension

Start from a clean Git checkout with CMake 3.25+, Ninja, a C++20 compiler and matching CPython development headers (CI verifies Linux x64 GCC and Windows x64 MSYS2 UCRT64 MinGW-w64 on CPython 3.11 and 3.13). On Windows with MinGW-w64, put the selected compiler's `bin` directory first on the current shell's `PATH` so CTest loads the matching runtime libraries.

```sh
python -m pip install -r components/pc98-native/requirements-build.txt
python scripts/build_native.py
python scripts/check_native.py
python scripts/install.py install --native-manifest .artifacts/native/package/native-manifest.json --dry-run
python scripts/install.py install --native-manifest .artifacts/native/package/native-manifest.json
python scripts/install.py verify
```

The native manifest binds the extension to a source commit, platform and Python ABI. See [build options and benchmarks](docs/cpp-migration.md) for using a separate build directory when changing compilers or interpreters.

Version 0.5.0 retains native API 2. Rebuild the extension after upgrading and run the **installed** tools in a fresh process. Select a backend with `PC98_BACKEND`.

| Value | Behavior |
|---|---|
| `auto` (default) | Use a compatible extension for LZSS compression, planar VRAM decoding, indexed image comparison, PCM statistics, MODE1/2352, QNT, four-plane VSP and PMS16. PMS8 remains opt-in. |
| `python` | Skip extension loading and use the Python implementations. |
| `native` | Require native support for the four operations above plus LZSS decompression, bitmap verification, byte difference runs and batch relocation. Missing capabilities raise an error. |

### Verify an installation

A successful `verify` returns `"ok": true` and `"changed_skills": []` when deployed files match their receipt. For a native installation it also checks the binary hash and capabilities and runs the extension self-test. Repeat the same install command with `--dry-run`. An empty `updated_components` list means the target matches the selected build.

The installer stages changes in a temporary directory for rollback. Its receipt records the source commit and deployed file hashes. Keep source history in Git and commit any local changes you want to retain before using `--replace`. See [installation and removal](docs/installation.md) for custom targets, testing the installed copy and uninstalling.

## PC-98 skills

| Skill | Main task |
|---|---|
| [build-pc98-disk-toolchain](skills/build-pc98-disk-toolchain/SKILL.md) | Extract and repack HDI/FDI images, grow the final FAT12/16 volume in an HDI and [migrate saves](skills/build-pc98-disk-toolchain/references/commands.md) |
| [build-pc98-ne-toolchain](skills/build-pc98-ne-toolchain/SKILL.md) | Inspect Win16 resources, strings and relocations, then [extend segments and verify patches](skills/build-pc98-ne-toolchain/references/extend.md) |
| [reverse-pc98-ida](skills/reverse-pc98-ida/SKILL.md) | Trace loaders, interpreters and resource readers to document opcode behavior |
| [build-pc98-text-toolchain](skills/build-pc98-text-toolchain/SKILL.md) | Build manifests, edit layout, relocate references and [trace paths and state](skills/build-pc98-text-toolchain/references/state-exploration.md) |
| [rebuild-pc98-music](skills/rebuild-pc98-music/SKILL.md) | Check driver events, volume envelopes, loops and decoded audio |
| [rebuild-pc98-images](skills/rebuild-pc98-images/SKILL.md) | Read and rebuild [DRI, ALD, VSP, PMS, QNT and ZL](skills/rebuild-pc98-images/references/alicesoft-formats.md) and compare pixels and palettes |
| [translate-pc98-text](skills/translate-pc98-text/SKILL.md) | Manage terms and context, translate, review and [restore inline controls](skills/localize-game-text-two-pass/references/text-structure-roundtrip.md) by offset or anchor |
| [build-pc98-fonts](skills/build-pc98-fonts/SKILL.md) | Assign stable codes, build bitmap fonts and reuse the same masks for a [dual-cmap Win16 TTF](skills/build-pc98-fonts/scripts/build_win16_ttf.py) |
| [debug-pc98-dosbox-x](skills/debug-pc98-dosbox-x/SKILL.md) | Run [bounded Unicorn probes](skills/debug-pc98-dosbox-x/references/x86-probe.md) and compare events and frames captured in DOSBox-X and NP21/W |
| [build-pc98-release](skills/build-pc98-release/SKILL.md) | [Build multiple targets](skills/build-pc98-release/references/production.md), migrate saves, apply or restore patches, inspect discs, review voice matches and create route guides |

The four shared skills are [`ida-mcp-reverse`](skills/ida-mcp-reverse/SKILL.md), [`localize-game-text-two-pass`](skills/localize-game-text-two-pass/SKILL.md), [`game-compression-codecs`](skills/game-compression-codecs/SKILL.md) and [`compose-native-font-canvas`](skills/compose-native-font-canvas/SKILL.md). The `pc98-runtime` directory supplies the `pc98_toolkit` package and preserves the existing script entry points.

Open the local [FontCanvas editor](skills/compose-native-font-canvas/assets/canvas-board.html) in a browser to paint, import images, adjust alpha and export PNGs or tiles offline. A [v2 recipe](skills/compose-native-font-canvas/references/recipe-and-output.md) combines pixel art with native bitmap text and optionally exports 1bpp tiles alongside RGBA.

## Contracts and workflow options

- Translation starts from the text toolchain’s accepted [whole-game extraction handoff](skills/build-pc98-text-toolchain/references/full-extraction-gate.md).
- Agree on the build with the author using the [kickoff questions](skills/pc98-runtime/USAGE.md#技能的第一步). The [option index](docs/run-options.md) lists the settings available to each skill.
- Translate the separated prose once, proofread it, restore the inline structure and audit the final consumer bytes.
  - Translation and proofreading share the [quality and tradeoff criteria](skills/localize-game-text-two-pass/references/translation-quality.md). See also [Japanese–Chinese localization](skills/localize-game-text-two-pass/references/japanese-chinese-localization.md) and [opt-in paragraph reflow](skills/localize-game-text-two-pass/references/project-paragraph-reflow.md).
  - PC-98 batches use `restore_text_structure.py` before import. Use `--anchors` for phrase or sentence boundaries. See the [offset and restoration contract](skills/localize-game-text-two-pass/references/text-structure-roundtrip.md).
  - Record the author’s `allow_localized_adaptation` choice and any project-specific [mapping and control changes](skills/translate-pc98-text/references/translation-contract.md#localized-adaptation).
  - Faithful translation and later content editing remain separate assignments, with source-attributed notes and branch-level scope review; see [faithfulness and content notes](skills/localize-game-text-two-pass/references/faithfulness-and-content-notes.md) and [branch-level scope review](skills/localize-game-text-two-pass/references/restricted-content-scope-review.md).

### Local models and missing translations

Translation and release tools share `translation_options`. Select `agent` or an OpenAI-compatible local service (`local-openai`).

1. Scan for missing translations and export a batch bound to its sources. The [project handoff](skills/translate-pc98-text/references/project-gap-handoff.md) in `HANDOFF.md` records scope, review settings and import steps.
2. With a [local model](skills/translate-pc98-text/references/gap-exchange-and-local-model.md), `local_model.py` writes a candidate CSV, `structures.json` and `plain-review.json`. New candidates stay `pending`. A repeat run can reuse completed batches with matching request and response fingerprints.
3. After proofreading and restoring structure, check for conflicts and merge accepted rows. With `text_csv_layout=minimal`, keep the identity and decision files alongside the [five-column CSV](skills/build-pc98-text-toolchain/references/minimal-csv.md).
4. Run the [static OP audit](skills/build-pc98-text-toolchain/references/op-static-audit.md) on the final encoded bytes. Use the same report for translation checks, packing and release.

### Project-specific tools

- [Font deployment](skills/build-pc98-fonts/references/embedded-fonts.md) uses `run_options.font_deployment` to select emulator fonts (`emulator`, the default) or game-owned glyphs (`embedded`). Embedded mode requires a project loader and glyph provider and excludes dual external emulator fonts.
- The [Win16 NE toolchain](skills/build-pc98-ne-toolchain/SKILL.md) handles Windows 3.x segments, far pointers, GDI fonts and resources. Use `ne_tool.py` for string candidate scans, relocation checks and [code patch audits](skills/build-pc98-ne-toolchain/references/ne-code-patch-audit.md).
- [HDI growth](skills/build-pc98-disk-toolchain/references/hdi-growth.md) allocates clusters from the change plan and can expand the last FAT12/16 volume and image while preserving existing cluster numbers.
- [Project version control](skills/build-pc98-release/references/project-version-control.md) is opt-in. Set `enable_project_vcs=true` and select `auto`, `git` or `svn` through `project_vcs_backend` to record project changes in commits.

## External tools

Copy [config.example.json](config.example.json) to the Git-ignored `config.local.json`, enter local tool paths and run the following check. Executable names such as `ffmpeg` can resolve through `PATH`.

```sh
python scripts/doctor.py --config config.local.json
```

Supply IDA, DOSBox-X, game inputs and project adapters as needed for native testing. The optional [upstream IDA-MCP](https://github.com/Captain-AI-Hub/IDA-MCP) submodule pins [v5.2.0](https://github.com/Captain-AI-Hub/IDA-MCP/releases/tag/v5.2.0). Its stdio server routes database calls by `instance_id`. Toolkit builds and skill installation work without a submodule checkout. Source archives exclude the upstream code. Run `python scripts/doctor.py --check-ida` to inspect the CLI and live instances. See [setup and instance selection](docs/ida-mcp.md).

Synthetic tests verify tool behavior. Each project supplies evidence for native decoding, timing, playthrough coverage and distribution rights.

## Development and testing

Tests and fixtures live under `tests/`. Install the [development dependencies](requirements-dev.txt) with `python -m pip install -r requirements-dev.txt` and choose a tier.

| Tier | Command | Scope |
|---|---|---|
| Fast | `python scripts/check.py --tier fast` | In-process parser, contract and codec tests with small fixtures |
| Integration | `python scripts/check.py --tier integration` | All tests, bundle validation, tool self-tests, temporary installation, example and removal |
| Full | `python scripts/check.py --tier full` | Integration with coverage, Ruff, mypy, dependency checks, standalone example, native build and differential tests, source release build and verification |

Integration and full checks default to at most four test processes. Use `--jobs 1` for serial execution. Each tier records timings in `.artifacts/checks/<tier>/report.json`. Full acceptance requires committed sources and the [C++20 toolchain](docs/cpp-migration.md). Temporary extensions and ZIPs are removed after verification. The original `python scripts/check.py` and `--coverage` commands remain available.

The [cpp20 CI workflow](https://github.com/flourinee/pc98-localization-toolkit/actions/workflows/ci.yml?query=branch%3Acpp20) covers Windows and Linux with Python 3.11 and 3.13. For release checks, `--require-full` fails on any missed executable Python line or branch. Use `--merge-coverage` to combine SVN and native differential data from separate environments. See [development and coverage](docs/development.md).

## Versions and releases

[v0.5.0](https://github.com/flourinee/pc98-localization-toolkit/releases/tag/v0.5.0) was tagged on `cpp20`. The release notes and `SOURCE_MANIFEST.json` identify the source commit. Put the attached ZIP and `SHA256SUMS` together in a directory such as `dist/`. From the source root, run the following check.

```sh
python scripts/build_release.py --verify-dir dist
```

The attached ZIP includes a per-file `SOURCE_MANIFEST.json`. GitHub's automatic source archives omit this manifest. To check their layout, extract the archive and run `python scripts/validate.py`.

[Architecture](docs/architecture.md) · [Installation and removal](docs/installation.md) · [Build and release procedure](docs/releasing.md) · [Distribution notices](NOTICE.md)

## Open-source acknowledgments

These projects supply code, fonts, reference implementations and testing tools.

| Project | Use in this toolkit |
|---|---|
| [Captain-AI-Hub/IDA-MCP](https://github.com/Captain-AI-Hub/IDA-MCP) | Optional stdio server, CLI and multi-instance management for the IDA skill. |
| [AmusementClub/Wenquanyi-Bitmap-Song-TTF](https://github.com/AmusementClub/Wenquanyi-Bitmap-Song-TTF) and the original WenQuanYi authors | Converted bitmap Song TTF, corresponding PCF, and conversion notes used for font construction and verification. See the original [authors list](skills/build-pc98-fonts/assets/common/FONT_SOURCE_AND_LICENSES/WQY_AUTHORS.txt). |
| [scott0107000/BoutiqueBitmap9x9](https://github.com/scott0107000/BoutiqueBitmap9x9) | Unmodified version 1.93 font used for multi-source font regression tests. Thanks also to its upstream M+, BestTen-DOT, and Fusion Pixel contributors; full attribution and terms are in the [upstream notice](tests/fixtures/fonts/boutique9/OFL-BoutiqueBitmap9x9.txt). |
| [joncampbell123/dosbox-x](https://github.com/joncampbell123/dosbox-x) | Optional PC-98 runtime verification environment and source reference for HDI/FDI, IPL1, and FAT field semantics. The referenced revision is documented in the [format notes](skills/build-pc98-disk-toolchain/references/formats.md). |
| [python-pillow/Pillow](https://github.com/python-pillow/Pillow), [fonttools/fonttools](https://github.com/fonttools/fonttools) | Image processing, font reading, native glyph canvases, and glyph construction. |
| [yaml/pyyaml](https://github.com/yaml/pyyaml) | Skill metadata and YAML configuration validation. |
| [imageio/imageio-ffmpeg](https://github.com/imageio/imageio-ffmpeg), [FFmpeg/FFmpeg](https://github.com/FFmpeg/FFmpeg) | Audio decoding and output verification; tests obtain an independently installed FFmpeg through imageio-ffmpeg. |
| [Unicorn](https://github.com/unicorn-engine/unicorn) | Offline x86 execution and port tracing for COM, MZ and Win16 NE probes. |
| [nathanhi/pyfatfs](https://github.com/nathanhi/pyfatfs) | Independent FAT file readback in disk-growth regression tests. |
| [pybind11](https://github.com/pybind/pybind11) | Python bindings for the optional native core. |
| [astral-sh/ruff](https://github.com/astral-sh/ruff), [python/mypy](https://github.com/python/mypy), [coveragepy/coveragepy](https://github.com/coveragepy/coveragepy), [python-jsonschema/jsonschema](https://github.com/python-jsonschema/jsonschema), [astral-sh/uv](https://github.com/astral-sh/uv) | Static diagnostics, grouped type checking, branch coverage reporting, schema contract tests, and universal dependency locking. |

The WQY conversion project's [upstream notes](skills/build-pc98-fonts/assets/common/FONT_SOURCE_AND_LICENSES/AMUSEMENTCLUB_README.md) also credit [pcf2bdf](https://github.com/ganaware/pcf2bdf) and [Bits’N’Picas](https://github.com/kreativekorp/bitsnpicas) in its conversion workflow.

Each project retains its own attribution and license. See [third-party notices](THIRD_PARTY_NOTICES.md) and [third_party.json](third_party.json) for bundled files and provenance hashes, and the [runtime](requirements.txt) and [test](requirements-dev.txt) dependency declarations for versions.

## License

Original code, instructions, documentation, and synthetic fixtures are **GPL-2.0-only**. Third-party fonts retain their own terms, including the WQY font exception and the complete BoutiqueBitmap9x9 upstream composite notice. See [LICENSE](LICENSE), [NOTICE.md](NOTICE.md), and [third-party sources](THIRD_PARTY_NOTICES.md).
