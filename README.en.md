# PC-98 Localization Toolkit

[![CI](https://github.com/flourinee/pc98-localization-toolkit/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/flourinee/pc98-localization-toolkit/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/flourinee/pc98-localization-toolkit)](https://github.com/flourinee/pc98-localization-toolkit/releases)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB)](requirements.txt)
[![License: GPL-2.0-only](https://img.shields.io/badge/license-GPL--2.0--only-blue)](LICENSE)

Agent skills and a Python runtime for PC-98 (DOS and Windows 3.x/Win16) game localization: ten PC-98 workflow skills and four shared skills cover reverse engineering, script extraction, two-pass translation and review, bitmap fonts, image/audio repacking and release verification. Prose is separated from inline control codes before translation, and rebuilt streams undergo pointer-relocation and static OP byte audits so variable-length text never corrupts control flow, glyph slots or FAT disk layouts. The offline [synthetic project](#quick-start) (`python scripts/run_example.py --out .artifacts/example`) runs on Python alone, with an optional local C++ extension for compute-heavy kernels.

[中文文档](README.md) · [Installation](docs/installation.md) · [Architecture](docs/architecture.md) · [Run options](docs/run-options.md) · [Development](docs/development.md) · [Migration](docs/migration.md) · [Releases](docs/releasing.md) · [Changelog](CHANGELOG.md)

```mermaid
flowchart LR
  A["1. Reverse & Extract (IDA / Disk / NE / Manifest)"] --> B["2. Separate & Translate (Prose Split / Glossary / Review)"]
  B --> C["3. Fonts & Media (16x16 Glyphs / Indexed CG / Audio)"]
  C --> D["4. Static Audit & Release (OP Audit / DOSBox-X / Pack)"]
```

## 0.4.0 production tools

Start with the [multi-target and path examples](docs/production.md). Compile reviewed translations for separate consumers, relocate direct references, inspect full screens and migrate save positions. Try the [layout editor](skills/build-pc98-text-toolchain/references/layout-editor.md), [resource codecs](docs/alicesoft-formats.md), [NE segment extension](skills/build-pc98-ne-toolchain/references/extend.md) and [bounded x86 probes](skills/debug-pc98-dosbox-x/references/x86-probe.md).

## Choose a branch

| Branch | Version and purpose |
|---|---|
| [`cpp20`](https://github.com/flourinee/pc98-localization-toolkit/tree/cpp20) | **0.4.0, default branch**. Use this for new projects and routine updates. The full workflow runs on Python alone, and the optional native extension requires only a C++20 compiler. |
| [`main`](https://github.com/flourinee/pc98-localization-toolkit/tree/main) | **C++26 experimental branch**. Uses static reflection for field metadata and tuple conversion on compilers with `<meta>`. Shares 0.4.0 features. |
| [`python`](https://github.com/flourinee/pc98-localization-toolkit/tree/python) | **Python-only branch**. Shares the 0.4.0 tools, contracts and tests, with the Python backend and no C++ source component or compiler jobs. |

The commands below target the experimental `main` branch (use the default [`cpp20`](https://github.com/flourinee/pc98-localization-toolkit/tree/cpp20) branch for routine projects and C++20 builds). Start with the [example](#quick-start) or go straight to [updating an installation](#install-or-update-skills). To disable acceleration temporarily, set `PC98_BACKEND=python` in a fresh process.

## Quick start

Use Python 3.11 or later. CI covers Windows x64 and Linux x64 with CPython 3.11 and 3.13. Clone the repository or extract a source archive from [GitHub Releases](https://github.com/flourinee/pc98-localization-toolkit/releases).

```sh
git clone -b main https://github.com/flourinee/pc98-localization-toolkit.git
cd pc98-localization-toolkit
```

From the source root, create and activate a virtual environment in your shell.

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

Install the [runtime dependencies](requirements.txt), check your environment and run the [synthetic project](examples/minimal-project/README.md).

```sh
python -m pip install -r requirements.txt
python scripts/doctor.py
python scripts/run_example.py --out .artifacts/example
```

In `.artifacts/example/example-report.json`, check that `ok`, `no_edit_identity` and `semantic_reference_preserved` are all `true`. The same directory contains the text manifest, CSV, OP and translation audits, rebuilt binary and glyph assets. The example runs offline with bundled fixtures.

The [static interpreter example](examples/static-interpreter/README.md) shows how to generate a parser, control-flow graph and event traces from an [evidence-bound OP specification](skills/build-pc98-text-toolchain/references/static-interpreter.md), then use the generated adapter in an OP audit.

## Install or update skills

The installer deploys all fourteen skills and the shared `pc98-runtime` directory to `$CODEX_HOME/skills`, defaulting to `~/.codex/skills` when `CODEX_HOME` is unset. Each invocation targets one directory. If you also maintain `~/.agents/skills`, repeat the install and verify commands with `--target "$HOME/.agents/skills"` on each invocation.

### Python-only installation

Use these commands for a fresh Python installation or to remove the extension. **To keep C++26 acceleration, follow the [native update instructions](#install-or-update-the-c26-extension).** The preview field `remove_native` tells you whether the installer will remove an existing extension.

```sh
python scripts/install.py install --dry-run
python scripts/install.py install
python scripts/install.py verify
```

### Install or update the C++26 extension

Start from a clean Git checkout with CMake 3.25+, Ninja, a C++26 compiler and matching CPython development headers (CI verifies Linux x64 GCC 14 and Windows x64 MSYS2 UCRT64 GCC 14 on CPython 3.11 and 3.13; switch to the default `cpp20` branch for standard C++20 toolchains). On Windows with MinGW-w64, put the selected compiler's `bin` directory first on the current shell's `PATH` so CTest loads the matching runtime libraries.

```sh
python -m pip install -r components/pc98-native/requirements-build.txt
python scripts/build_native.py
python scripts/check_native.py
python scripts/install.py install --native-manifest .artifacts/native/package/native-manifest.json --dry-run
python scripts/install.py install --native-manifest .artifacts/native/package/native-manifest.json
python scripts/install.py verify
```

The native manifest binds the extension to a source commit, platform and Python ABI. After updating the checkout, rebuild and install with the regenerated manifest. See [build options and benchmarks](docs/cpp-migration.md) for using a separate build directory when changing compilers or interpreters.

Run the deployed scripts in a fresh process. Set `PC98_BACKEND` to choose the implementation.

| Value | Behavior |
|---|---|
| `auto` (default) | A compatible extension accelerates LZSS compression, planar VRAM decoding, indexed image comparison and PCM statistics. LZSS decompression and bitmap checks use Python. |
| `python` | Use Python for all operations and skip extension loading. |
| `native` | Require native implementations for all eight supported operations. A missing capability raises an error. |

### Verify an installation

A successful `verify` returns `"ok": true` and `"changed_skills": []` when deployed files match their receipt. For a native installation it also checks the binary hash and capabilities and runs the extension self-test. Repeat the same install command with `--dry-run`. An empty `updated_components` list means the target matches the selected build.

The installer stages changes in a temporary directory for rollback. Its receipt records the source commit and deployed file hashes. Keep source history in Git and commit any local changes you want to retain before using `--replace`. See [installation and removal](docs/installation.md) for custom targets, testing the installed copy and uninstalling.

## Development and testing

Tests and fixtures live in the repository under `tests/`. Install the [development dependencies](requirements-dev.txt) and run the checks.

```sh
python -m pip install -r requirements-dev.txt
python -m pip check
python scripts/check_quality.py
python scripts/check.py --coverage --report .artifacts/checks/report.json
```

`check_quality.py` runs Ruff and mypy. `check.py` validates the bundle, runs tests and self-checks, then exercises installation, the example and removal in a temporary directory. The test suite must run at least one test with zero failures and skips. Coverage reports go to `.artifacts/checks/coverage/`.

## PC-98 skills

| Skill | Main task |
|---|---|
| [build-pc98-disk-toolchain](skills/build-pc98-disk-toolchain/SKILL.md) | Inspect FDI and HDI containers, edit FAT12/16 and grow terminal HDI volumes |
| [build-pc98-ne-toolchain](skills/build-pc98-ne-toolchain/SKILL.md) | Inspect Win16 NE resources, strings and relocation records |
| [reverse-pc98-ida](skills/reverse-pc98-ida/SKILL.md) | Recover loaders, script semantics and resource consumers |
| [build-pc98-text-toolchain](skills/build-pc98-text-toolchain/SKILL.md) | Build manifests, interpreters and OP acceptance reports |
| [rebuild-pc98-music](skills/rebuild-pc98-music/SKILL.md) | Track driver events and validate audio, loops and volume |
| [rebuild-pc98-images](skills/rebuild-pc98-images/SKILL.md) | Rebuild indexed assets and compare palettes and pixels |
| [translate-pc98-text](skills/translate-pc98-text/SKILL.md) | Prepare context, translate prose, proofread and restore structure |
| [build-pc98-fonts](skills/build-pc98-fonts/SKILL.md) | Assign stable codes and build emulator or embedded glyphs |
| [debug-pc98-dosbox-x](skills/debug-pc98-dosbox-x/SKILL.md) | Collect isolated probe outputs and compare state, events and VRAM |
| [build-pc98-release](skills/build-pc98-release/SKILL.md) | Track evidence, capacity, dependencies and release materials |

The four shared skills are [`ida-mcp-reverse`](skills/ida-mcp-reverse/SKILL.md), [`localize-game-text-two-pass`](skills/localize-game-text-two-pass/SKILL.md), [`game-compression-codecs`](skills/game-compression-codecs/SKILL.md) and [`compose-native-font-canvas`](skills/compose-native-font-canvas/SKILL.md). The `pc98-runtime` directory supplies the `pc98_toolkit` package and preserves the existing script entry points.

## Contracts and workflow options

- Translation starts from the text toolchain’s accepted [whole-game extraction handoff](skills/build-pc98-text-toolchain/references/full-extraction-gate.md).
- Agree on the build with the author using the [kickoff questions](skills/pc98-runtime/USAGE.md#技能的第一步). The [option index](docs/run-options.md) lists the settings available to each skill.
- Translate the separated prose once, proofread it, restore the inline structure and audit the final consumer bytes.
  - Translation and proofreading share the [quality and tradeoff criteria](skills/localize-game-text-two-pass/references/translation-quality.md). See also [Japanese–Chinese localization](skills/localize-game-text-two-pass/references/japanese-chinese-localization.md) and [opt-in paragraph reflow](skills/localize-game-text-two-pass/references/project-paragraph-reflow.md).
  - PC-98 batches use `restore_text_structure.py` before import. See the [offset and restoration contract](skills/localize-game-text-two-pass/references/text-structure-roundtrip.md).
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

## Versions and releases

The [GitHub repository](https://github.com/flourinee/pc98-localization-toolkit) tracks source history through commits and version tags. Identify the tag and commit for each release. GitHub Releases automatically provide `Source code (zip)` and `Source code (tar.gz)` for the tag, so uploading another copy of the same source is usually unnecessary.

Runnable release assets still need the Python scripts, skills, shared runtime, resources, dependency instructions, and applicable licenses required to use them. Binary distributions must still meet the corresponding-source requirements of the applicable GPL licenses.

For offline delivery, a per-file manifest and separate checksums, or release-tool verification, optionally build and verify a source package from a clean committed Git checkout (or a non-Git tree with `SOURCE_MANIFEST.json` / `--source-manifest`):

```sh
python scripts/build_release.py --out dist
python scripts/build_release.py --verify-dir dist
python scripts/build_release.py --verify dist/pc98-localization-toolkit-0.4.0.zip
```

This custom ZIP includes source, licenses, tests, and synthetic examples, with an internal `SOURCE_MANIFEST.json` and atomically published `SHA256SUMS`. Fixed entry order, timestamps, permissions, and stored members make it reproducible without depending on zlib versions; `--verify-dir` verifies both `SHA256SUMS` and every ZIP in the directory. GitHub's automatic source archives do not contain these extra manifests and cannot be checked with `--verify` / `--verify-dir`. See the [release procedure](docs/releasing.md).

## Open-source acknowledgments

Thank you to the authors and maintainers of these projects for the code, fonts, implementation references, and runtime or test support used by this toolkit:

| Project | Use in this toolkit |
|---|---|
| [Captain-AI-Hub/IDA-MCP](https://github.com/Captain-AI-Hub/IDA-MCP) | Optional stdio server, CLI and multi-instance management for the IDA skill. |
| [AmusementClub/Wenquanyi-Bitmap-Song-TTF](https://github.com/AmusementClub/Wenquanyi-Bitmap-Song-TTF) and the original WenQuanYi authors | Converted bitmap Song TTF, corresponding PCF, and conversion notes used for font construction and verification. See the original [authors list](skills/build-pc98-fonts/assets/common/FONT_SOURCE_AND_LICENSES/WQY_AUTHORS.txt). |
| [scott0107000/BoutiqueBitmap9x9](https://github.com/scott0107000/BoutiqueBitmap9x9) | Unmodified version 1.93 font used for multi-source font regression tests. Thanks also to its upstream M+, BestTen-DOT, and Fusion Pixel contributors; full attribution and terms are in the [upstream notice](tests/fixtures/fonts/boutique9/OFL-BoutiqueBitmap9x9.txt). |
| [joncampbell123/dosbox-x](https://github.com/joncampbell123/dosbox-x) | Optional PC-98 runtime verification environment and source reference for HDI/FDI, IPL1, and FAT field semantics. The referenced revision is documented in the [format notes](skills/build-pc98-disk-toolchain/references/formats.md). |
| [python-pillow/Pillow](https://github.com/python-pillow/Pillow), [fonttools/fonttools](https://github.com/fonttools/fonttools) | Image processing, font reading, native glyph canvases, and glyph construction. |
| [yaml/pyyaml](https://github.com/yaml/pyyaml) | Skill metadata and YAML configuration validation. |
| [imageio/imageio-ffmpeg](https://github.com/imageio/imageio-ffmpeg), [FFmpeg/FFmpeg](https://github.com/FFmpeg/FFmpeg) | Audio decoding and output verification; tests obtain an independently installed FFmpeg through imageio-ffmpeg. |
| [nathanhi/pyfatfs](https://github.com/nathanhi/pyfatfs) | Independent FAT file readback in disk-growth regression tests. |
| [pybind11](https://github.com/pybind/pybind11) | Python bindings for the optional C++26 core. |
| [astral-sh/ruff](https://github.com/astral-sh/ruff), [python/mypy](https://github.com/python/mypy), [coveragepy/coveragepy](https://github.com/coveragepy/coveragepy), [python-jsonschema/jsonschema](https://github.com/python-jsonschema/jsonschema), [astral-sh/uv](https://github.com/astral-sh/uv) | Static diagnostics, grouped type checking, branch coverage reporting, schema contract tests, and universal dependency locking. |

The WQY conversion project's [upstream notes](skills/build-pc98-fonts/assets/common/FONT_SOURCE_AND_LICENSES/AMUSEMENTCLUB_README.md) also credit [pcf2bdf](https://github.com/ganaware/pcf2bdf) and [Bits’N’Picas](https://github.com/kreativekorp/bitsnpicas) in its conversion workflow.

Each project retains its own attribution and license. See [third-party notices](THIRD_PARTY_NOTICES.md) and [third_party.json](third_party.json) for bundled files and provenance hashes, and the [runtime](requirements.txt) and [test](requirements-dev.txt) dependency declarations for versions.

## License

Original code, instructions, documentation, and synthetic fixtures are **GPL-2.0-only**. Third-party fonts retain their own terms, including the WQY font exception and the complete BoutiqueBitmap9x9 upstream composite notice. See [LICENSE](LICENSE), [NOTICE.md](NOTICE.md), and [third-party sources](THIRD_PARTY_NOTICES.md).
