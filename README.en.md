# PC-98 Localization Toolkit

[Synthetic benchmarks and backend selection](docs/performance-b8-b15.md)

[![CI](https://github.com/flourinee/pc98-localization-toolkit/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/flourinee/pc98-localization-toolkit/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/flourinee/pc98-localization-toolkit)](https://github.com/flourinee/pc98-localization-toolkit/releases)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB)](requirements.txt)
[![License: GPL-2.0-only](https://img.shields.io/badge/license-GPL--2.0--only-blue)](LICENSE)

[中文](README.md) · [Quick start](#quick-start) · [Small-project fast path](docs/workflows-0.5.md#small-project-fast-path) · [Choose skills and trim the download](docs/skill-selection.md#english-quick-guide) · [Install or update skills](#install-or-update-skills) · [GARbro](#garbro) · [Skill index](#pc-98-skills) · [Changelog](CHANGELOG.md)

Localize **PC-98 DOS and Windows 3.x (Win16) games** with 14 agent skills and a Python CLI. Extract game scripts, translate and proofread dialogue, preview text layout, and build both DOS and Win16 game files from a single reviewed translation table. After repacking, the toolkit re-parses the rebuilt binaries to verify opcodes, jump targets, and size limits.

**[v0.5.3 release](https://github.com/flourinee/pc98-localization-toolkit/releases/tag/v0.5.3)** · [cpp20 source ZIP](https://github.com/flourinee/pc98-localization-toolkit/releases/download/v0.5.3/pc98-localization-toolkit-0.5.3.zip) · [SHA256SUMS](https://github.com/flourinee/pc98-localization-toolkit/releases/download/v0.5.3/SHA256SUMS) · [Upgrade guide](docs/migration.md)

## New in 0.5.3

On Windows, installing the image skill now builds [GARbro](#garbro) automatically. No separate DLL download is needed. The installer uses the pinned submodule when available and can fetch missing source and dependencies on the first run. It reuses verified files offline.

If the optional build fails, the installer explains why and installs the base skills. Use `--garbro required` to stop on failure, or `--garbro off` for an offline base installation. [Upgrading from 0.5.2](docs/migration.md#updating-to-053)

## Start a localization project

Start with `python skills/pc98-runtime/pc98_options.py init --preset standard --out-dir work/options`. Use `poc` for a static trial, `release` for delivery checks or `trust-ai` to keep the previous project checks. To allow self-review, add `--review self`. See [stage checks](skills/build-pc98-release/references/stage-checks.md), [opcode triage](skills/build-pc98-text-toolchain/references/static-interpreter.md) and [parallel translation](skills/translate-pc98-text/references/parallel-translation.md).

Use `static_interpreter.py triage` to find the first undecodable instruction in each script. Translators can work on whole scenes in separate directories. The coordinator checks assignments, terminology and reviews before one write to the master. See the [upgrade guide](docs/migration.md#updating-to-051) for existing projects.

## Offline examples

The [offline walkthrough](docs/workflows-0.5.md) demonstrates sliding context windows over existing CSVs, local-model budget preflight checks, categorized log views, compact or full VM traces, and incremental target builds. Audio listening checks are assigned to human reviewers by default. For standard FAT12/16 disk projects with an existing script adapter, see the six-step [small-project fast path](docs/workflows-0.5.md#small-project-fast-path).

[Report views](skills/pc98-runtime/report-views.md) · [CSV windows](skills/translate-pc98-text/references/csv-window.md) · [Batch registration](skills/build-pc98-release/references/batch-registration.md) · [Target impact](skills/build-pc98-release/references/build-impact.md) · [Human listening](skills/rebuild-pc98-music/references/human-listening.md)

[Multi-page linked builds](skills/build-pc98-release/references/production.md#从主清单联合构建多页) read the text manifest, per-target translation overrides, and custom font mappings directly. Cross-page calls automatically track relocated offsets on destination pages, and each build target produces its own static opcode verification report.

## Quick start

Install Python 3.11 or newer. The bundled examples ship synthetic scripts, translations, and licensed bitmap fonts, so they run completely offline without a game disc, IDA, an emulator, or a C++ compiler.

Current branch **main**. Clone this branch to build the C++26 reflection extension. The v0.5.3 release ZIP comes from `cpp20` and also runs with Python alone.

```sh
git clone --branch main https://github.com/flourinee/pc98-localization-toolkit.git
cd pc98-localization-toolkit
```

Create and activate a virtual environment in the repository root:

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

Install the [runtime dependencies](requirements.txt), check your environment, and run the [minimal project example](examples/minimal-project/README.md):

```sh
python -m pip install -r requirements.txt
python scripts/doctor.py
python scripts/run_example.py --out .artifacts/example
```

Open `.artifacts/example/example-report.json` and confirm that all three checks are `true`:

| Field | What it verifies |
|---|---|
| `ok` | Rebuilding scripts, auditing translations, and generating font glyphs all succeeded. |
| `no_edit_identity` | Rebuilding with no text edits reproduces the original file byte for byte. |
| `semantic_reference_preserved` | Jump and call targets still point to the intended records after text length changes. |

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

The [two-target example](examples/production/plan.json) replaces `NO` with `LONG`. The rebuilt script grows from 26 to 28 bytes, shifting its branch target from offset 12 to 14 and its subroutine call target from 23 to 25. Build both targets, then trace both execution branches on the rebuilt DOS script:

```sh
python skills/build-pc98-release/scripts/production.py build --plan examples/production/plan.json --out .artifacts/targets
python skills/build-pc98-text-toolchain/scripts/static_interpreter.py explore --spec examples/static-interpreter/op-spec.json --input .artifacts/targets/dos/stream.bin --file-name SCENE.BIN --plan examples/production/routes.json --output .artifacts/routes.json
```

- Inspect output sizes and SHA-256 hashes in `.artifacts/targets/targets.json`. Each target folder includes a `relocation.json` listing old and new record offsets and pointer updates.
- Open `.artifacts/routes.json` to inspect rendered dialogue, variable state, and cursor positions for both values of `choice` (`YES` when `true`, `LONG` when `false`). Both branches should finish with `halted` and an empty `unobserved` list.
- Real games require verified opcode rules, archive layouts, and text-window dimensions; see [relocation rules](skills/build-pc98-text-toolchain/references/static-interpreter.md) and [state exploration](skills/build-pc98-text-toolchain/references/state-exploration.md).

### Open the layout editor

Preview the three Chinese lines from the quick-start run. Save the following window profile as `.artifacts/windows.json` (dimensions in pixels):

```json
{"initial": "body", "windows": {"body": {"width": 416, "height": 64}}}
```

```sh
python skills/build-pc98-text-toolchain/scripts/layout_editor.py --manifest .artifacts/example/text-manifest.json --profile .artifacts/windows.json --out .artifacts/edition
```

The Tk editor confirms the current row with `Ctrl+Enter` and exports to a fresh directory with `Ctrl+S` (add `--export` for headless environments). Pass the exported `reviewed.json` to the matching project's build plan. Because the two bundled examples use different record IDs, keep their translation tables separate.

[Editor controls and name samples](skills/build-pc98-text-toolchain/references/layout-editor.md) · [Screen checks, save migration, patches, and disc tools](skills/build-pc98-release/references/production.md)

## Choose a branch

| Branch | Purpose |
|---|---|
| [`cpp20`](https://github.com/flourinee/pc98-localization-toolkit/tree/cpp20) | Recommended branch for daily work and the source for v0.5.3. Includes the optional C++20 native accelerator. |
| [`python`](https://github.com/flourinee/pc98-localization-toolkit/tree/python) | Python-only branch with the same localization commands and no C++ source or build steps. |
| [`main`](https://github.com/flourinee/pc98-localization-toolkit/tree/main) | Experimental C++26 branch using `<meta>` static reflection for record field names and tuple conversion. |

## Install or update skills

Windows installations that include image support may access GitHub and NuGet. Use [the GARbro options](#garbro) to control this step. A dry run stays offline.

To install only script extraction and layout tools, pass `--skill build-pc98-text-toolchain`. For translation and proofreading, pass `--skill translate-pc98-text`; required dependencies are added automatically. See [task presets, smaller installs, and sparse checkouts](docs/skill-selection.md#english-quick-guide).

You do not need to install skills just to run the examples above. By default, `scripts/install.py` deploys all 14 skills plus `pc98-runtime` to `$CODEX_HOME/skills` (or `~/.codex/skills` when `CODEX_HOME` is unset). Each run updates a single target directory; if you also use `~/.agents/skills`, run the install and verify commands a second time with `--target "$HOME/.agents/skills"`.

### Python-only installation

Use these commands for a fresh pure-Python install or when removing a previously installed native extension. **To keep C++26 acceleration, follow the [native extension steps](#install-or-update-the-c26-extension) below instead.** Check `remove_native` in the dry-run preview before applying changes.

```sh
python scripts/install.py install --dry-run
python scripts/install.py install
python scripts/install.py verify
```

### Install or update the C++26 extension

Build from a clean, committed Git checkout with CMake 3.25+, Ninja, a C++26 compiler, and matching CPython development headers (CI tests Linux x64 GCC 14 and Windows x64 MSYS2 UCRT64 GCC 14 on CPython 3.11 and 3.13; switch to the default `cpp20` branch for standard C++20 toolchains). On Windows with MinGW-w64, place your compiler's `bin` directory at the front of `PATH` so CTest loads the matching runtime DLLs.

```sh
python -m pip install -r components/pc98-native/requirements-build.txt
python scripts/build_native.py
python scripts/check_native.py
python scripts/install.py install --native-manifest .artifacts/native/package/native-manifest.json --dry-run
python scripts/install.py install --native-manifest .artifacts/native/package/native-manifest.json
python scripts/install.py verify
```

The native manifest ties the compiled extension to the exact Git commit, platform, and Python ABI. See [build options and benchmarks](docs/cpp-migration.md) when switching compilers or Python versions.

Version 0.5.3 uses native API version 2. After pulling updates, rebuild the extension and invoke the **installed** tools in a fresh Python process. Control backend selection via `PC98_BACKEND`:

| Value | Behavior |
|---|---|
| `auto` (default) | Uses a compatible native extension for LZSS compression, planar VRAM decoding, indexed image comparison, PCM statistics, MODE1/2352 sector checks, QNT, four-plane VSP, and PMS16. PMS8 stays on Python unless `native` is requested. |
| `python` | Skips loading the extension and uses pure-Python code everywhere. |
| `native` | Requires native execution for the operations above plus LZSS decompression, bitmap verification, binary diff runs, and batch relocation, raising an error if unavailable. |

[Reflected PC-98 boundaries](docs/reflected-engines.md) documents 23 read-only profiles covering all five Ayayo script layouts, CMF events, MDR, MSD, SC, INS, EDT instructions, and CINEMA text tables.

To require static reflection at configure time, pass `-DPC98_REQUIRE_REFLECTION=ON` to CMake (configuration fails if the compiler lacks reflection support); see [reflection builds and tests](docs/cpp-migration.md).

### Verify an installation

`verify` reports `"ok": true` and `"changed_skills": []` when deployed files match the installation receipt (and runs the native binary hash and self-test checks when installed). Running `install --dry-run` again with the same flags should report `"updated_components": []`.

The installer stages updates in a temporary directory for atomic rollback and records the source commit and file hashes in `.pc98-toolkit-install.json`. Use Git for version history, and commit any local changes you want to keep before passing `--replace`. See [installation and removal](docs/installation.md) for custom directories and uninstallation.

## PC-98 skills

| Skill | Main purpose |
|---|---|
| [build-pc98-disk-toolchain](skills/build-pc98-disk-toolchain/SKILL.md) | Inspect, extract, and repack HDI/FDI disk images, expand trailing FAT12/16 partitions in HDIs, and [migrate in-image saves](skills/build-pc98-disk-toolchain/references/commands.md) |
| [build-pc98-ne-toolchain](skills/build-pc98-ne-toolchain/SKILL.md) | Inspect Win16 NE resources, strings, and relocations, then [extend segments and audit binary patches](skills/build-pc98-ne-toolchain/references/extend.md) |
| [reverse-pc98-ida](skills/reverse-pc98-ida/SKILL.md) | Trace loaders, script interpreters, and asset readers in IDA to document opcode rules with address evidence |
| [build-pc98-text-toolchain](skills/build-pc98-text-toolchain/SKILL.md) | Build text manifests, edit window layout, relocate pointers, and [explore execution paths and state](skills/build-pc98-text-toolchain/references/state-exploration.md) |
| [rebuild-pc98-music](skills/rebuild-pc98-music/SKILL.md) | Check music-driver register traces, volume envelopes, loop seams, and rendered audio |
| [rebuild-pc98-images](skills/rebuild-pc98-images/SKILL.md) | Decode and rebuild [DRI, ALD, VSP, PMS, QNT, and ZL](skills/rebuild-pc98-images/references/alicesoft-formats.md) indexed images while comparing pixels and palettes. See also [GARbro](#garbro) |
| [translate-pc98-text](skills/translate-pc98-text/SKILL.md) | Manage terminology and scene context, run one translation pass plus independent review, and [reinsert inline controls](skills/localize-game-text-two-pass/references/text-structure-roundtrip.md) |
| [build-pc98-fonts](skills/build-pc98-fonts/SKILL.md) | Assign collision-free character codes, build multi-source bitmap fonts, and generate [dual-cmap Win16 TTFs](skills/build-pc98-fonts/scripts/build_win16_ttf.py) |
| [debug-pc98-dosbox-x](skills/debug-pc98-dosbox-x/SKILL.md) | Run offline [16-bit Unicorn CPU probes](skills/debug-pc98-dosbox-x/references/x86-probe.md) and compare VRAM dumps and event traces across DOSBox-X and NP21/W |
| [build-pc98-release](skills/build-pc98-release/SKILL.md) | Coordinate [multi-target builds](skills/build-pc98-release/references/production.md), save migration, patch installation/rollback, CD images, voice matching, and route guides |

Four shared skills support the primary modules: [`ida-mcp-reverse`](skills/ida-mcp-reverse/SKILL.md), [`localize-game-text-two-pass`](skills/localize-game-text-two-pass/SKILL.md), [`game-compression-codecs`](skills/game-compression-codecs/SKILL.md), and [`compose-native-font-canvas`](skills/compose-native-font-canvas/SKILL.md). The `pc98-runtime` folder houses the shared `pc98_toolkit` package while keeping existing standalone script entry points working.

Open [FontCanvas](skills/compose-native-font-canvas/assets/canvas-board.html) locally in any browser to paint pixel art, import sprites, tune transparency, and export PNGs or glyph tiles offline. Use a [v2 composition recipe](skills/compose-native-font-canvas/references/recipe-and-output.md) to layer pixel art with native bitmap text and slice RGBA or 1bpp tiles.

## Workflow and configuration options

- Start translation only after the text toolchain completes [whole-game extraction verification](skills/build-pc98-text-toolchain/references/full-extraction-gate.md).
- Confirm project-level build switches upfront using the [kickoff questions](skills/pc98-runtime/USAGE.md#技能的第一步) and reuse confirmed answers throughout the session. See the [run-options overview](docs/run-options.md) for per-skill settings.
- Standard text workflow: separate inline controls → translate plain prose once → run independent proofreading (`require_independent_review=true` by default) → reinsert inline controls → rebuild game scripts and verify the encoded bytes.
  - Translators and reviewers follow the shared [translation quality guidelines](skills/localize-game-text-two-pass/references/translation-quality.md), [Japanese–Chinese localization notes](skills/localize-game-text-two-pass/references/japanese-chinese-localization.md), and optional [paragraph reflow rules](skills/localize-game-text-two-pass/references/project-paragraph-reflow.md).
  - Reinsert pauses, line breaks, and speaker tags with `restore_text_structure.py` (pass `--anchors` when attaching controls to explicit phrase boundaries; see [control separation and restoration](skills/localize-game-text-two-pass/references/text-structure-roundtrip.md)).
  - Record the project owner's `allow_localized_adaptation` decision before translating; cross-line reordering or control edits use a project adapter with an explicit [mapping and change plan](skills/translate-pc98-text/references/translation-contract.md#localized-adaptation).
  - Keep faithful translation separate from later content edits, attributing project notes to their sources and reviewing restricted or disputed lines per branch and semantic unit; see [faithfulness and content notes](skills/localize-game-text-two-pass/references/faithfulness-and-content-notes.md) and [branch-level scope review](skills/localize-game-text-two-pass/references/restricted-content-scope-review.md).

### Local models and untranslated gaps

Translation and release scripts share `translation_options`, supporting either `agent` or an OpenAI-compatible local server (`local-openai`):

1. Scan for untranslated or suspect rows and export a hash-checked batch. `HANDOFF.md` summarizes scope, review settings, and merge commands; see [project gap handoff](skills/translate-pc98-text/references/project-gap-handoff.md).
2. When using a [local model](skills/translate-pc98-text/references/gap-exchange-and-local-model.md), `local_model.py` produces a candidate CSV, `structures.json`, and `plain-review.json`. Draft rows stay `pending` until reviewed, and reruns reuse cached batches whose request and response hashes still match.
3. After proofreading and reinserting inline controls, check for baseline conflicts and import `accept` rows. With `text_csv_layout=minimal`, keep the sidecar identity and `decisions.json` files next to the [five-column CSV](skills/build-pc98-text-toolchain/references/minimal-csv.md).
4. Run [static opcode verification](skills/build-pc98-text-toolchain/references/op-static-audit.md) on the rebuilt script files so translation audits, asset packing, and release verification all check the same output bytes.

### Project-specific options

- [Font deployment](skills/build-pc98-fonts/references/embedded-fonts.md) (`run_options.font_deployment`) selects either external emulator fonts (`emulator`, default) or in-game bitmap resources (`embedded`, handled by a project adapter and mutually exclusive with building dual external emulator fonts).
- The [Win16 NE toolchain](skills/build-pc98-ne-toolchain/SKILL.md) inspects Windows 3.x segments, far pointers, GDI fonts, and string tables via `ne_tool.py`, including relocation and [binary patch audits](skills/build-pc98-ne-toolchain/references/ne-code-patch-audit.md).
- [Dynamic HDI growth](skills/build-pc98-disk-toolchain/references/hdi-growth.md) allocates clusters from a change manifest and expands a trailing FAT12/16 partition when needed without renumbering existing clusters.
- [Project version control](skills/build-pc98-release/references/project-version-control.md) is opt-in (`enable_project_vcs=true` with `project_vcs_backend` set to `auto`, `git`, or `svn`) so project updates are tracked in commits instead of ad-hoc backup files.

## External tools

Copy [config.example.json](config.example.json) to `config.local.json` (ignored by Git), fill in local tool paths, and run:

```sh
python scripts/doctor.py --config config.local.json
```

Commands such as `ffmpeg` can also be resolved directly from `PATH`.

Provide IDA, DOSBox-X, original game files, and project adapters when doing reverse engineering or emulator verification. The optional [upstream IDA-MCP](https://github.com/Captain-AI-Hub/IDA-MCP) submodule is pinned to [v5.2.0](https://github.com/Captain-AI-Hub/IDA-MCP/releases/tag/v5.2.0) and routes calls across open databases by `instance_id`. Normal installs and release archives do not require or bundle the submodule checkout. Run `python scripts/doctor.py --check-ida` to inspect live instances; see [IDA-MCP setup](docs/ida-mcp.md).

Bundled synthetic tests verify toolkit behavior; each game project still needs its own native decoding checks, playthrough testing, and distribution authorization.

## GARbro

**Optional, Windows only.** Use [the built-in tools](skills/rebuild-pc98-images/references/alicesoft-formats.md) for known formats. GARbro lets you list archive entries, export resources and PNGs, and cross-check ALD payloads. Original files stay read-only.

**1. Install and test.** Both full installations and image-only installations build GARbro by default. The installer uses the pinned submodule when available. Otherwise it fetches that revision from GitHub into a temporary folder. Missing packages come from NuGet. Automatic builds need Visual Studio Build Tools with MSBuild and a .NET Framework 4.7–4.8.1 targeting pack. The bridge uses the .NET Framework compiler at runtime. No C++ extension is needed.

The example below uses an isolated target. If setup fails, the installer reports the reason and keeps the base skills usable. Use `--garbro required` to stop on failure or `--garbro off` to omit the libraries. See [installation details](docs/installation.md#garbro).

```powershell
$skills = Join-Path $PWD '.artifacts/garbro-skills'
python scripts/install.py install --target $skills --skill rebuild-pc98-images
python scripts/check_garbro.py --skills-dir $skills
$tool = Join-Path $skills 'rebuild-pc98-images/scripts/garbro.py'
```

In the installer output, `garbro.status` shows `built` for a new build, `reused` for an existing one, or `unavailable` with the reason for a failed build. To use the managed DLLs, omit `--garbro-dir` and clear any old `garbro_directory` setting.

**2. Inspect your archive.** Set the path, run `list`, then look up entry numbers in `work/catalog/manifest.json`. The following example assumes that entry 0 is an image. Use a new output directory for each run.

```powershell
$archive = 'game/GA.ALD'
python $tool list $archive --out-dir work/catalog
python $tool extract $archive --index 0 --out-dir work/entry
python $tool extract $archive --index 0 --png --out-dir work/preview
python $tool verify-ald $archive --out-dir work/check
```

`extract` saves the stream returned by the plugin as `000000.bin`. Add `--png` to decode the image. Repeat `--index` for more entries. Numbers start at zero. Original names stay in the manifest. Use `image` for a standalone image.

`verify-ald` compares names, offsets, sizes and payload hashes for every physical entry in an ALD archive. The original archive stays read-only. See the [GARbro guide](skills/rebuild-pc98-images/references/garbro.md) for bulk export, limits and configuration.

**Check with C++26 reflection.** [Build and install the main extension](#install-or-update-the-c26-extension) and confirm that `reflection` is true in `native-manifest.json`. In a fresh PowerShell session, set `$env:PC98_BACKEND = "native"`, then run `verify-ald` using the **installed** `garbro.py`. Check for `verification.directory_validator = "cpp26-reflection"`. The default Python comparison reports `"python"`.

## Development and testing

Install [development dependencies](requirements-dev.txt) with `python -m pip install -r requirements-dev.txt`, then run one of the check tiers:

| Tier | Command | Coverage |
|---|---|---|
| Fast | `python scripts/check.py --tier fast` | In-process parser, option, codec, and small-fixture unit tests |
| Integration | `python scripts/check.py --tier integration` | Full unit test suite, repository validation, tool self-tests, temporary install/uninstall, and synthetic example |
| Full | `python scripts/check.py --tier full` | Integration checks plus branch coverage, Ruff, mypy, lockfile check, standalone example, C++26 native build & differential tests, and release ZIP verification |

Integration and full tiers use up to four worker processes by default (`--jobs 1` runs serially) and write timing reports to `.artifacts/checks/<tier>/report.json`. Full checks require a clean Git working tree and the [C++26 build toolchain](docs/cpp-migration.md); temporary builds and archives are cleaned up automatically.

The [main CI workflow](https://github.com/flourinee/pc98-localization-toolkit/actions/workflows/ci.yml?query=branch%3Amain) runs on Windows and Linux with Python 3.11 and 3.13. `--require-full` enforces 100% Python line and branch coverage, and `--merge-coverage` combines SVN and native differential coverage across environments; see [development and coverage](docs/development.md).

## Versions and releases

[v0.5.3](https://github.com/flourinee/pc98-localization-toolkit/releases/tag/v0.5.3) is tagged on `cpp20`. Both the release notes and `SOURCE_MANIFEST.json` record the exact Git commit. Place the release ZIP and `SHA256SUMS` together in a folder such as `dist/` and verify them from the repository root:

```sh
python scripts/build_release.py --verify-dir dist
```

Release ZIPs include `SOURCE_MANIFEST.json`; GitHub's automatic source tarballs/ZIPs omit it, so run `python scripts/validate.py` after extracting those instead.

[Architecture](docs/architecture.md) · [Installation and removal](docs/installation.md) · [Build and release procedure](docs/releasing.md) · [Distribution notices](NOTICE.md)

## Open-source acknowledgments

Thanks to the authors and maintainers of these projects for code, fonts, format references, and test tooling:

| Project | Role in this toolkit |
|---|---|
| [Captain-AI-Hub/IDA-MCP](https://github.com/Captain-AI-Hub/IDA-MCP) | Optional stdio server, CLI, and multi-instance database routing for the IDA skill. |
| [AmusementClub/Wenquanyi-Bitmap-Song-TTF](https://github.com/AmusementClub/Wenquanyi-Bitmap-Song-TTF) and the original WenQuanYi authors | Converted bitmap Song TTF, PCF, and conversion notes used for font builds and tests; see [WQY_AUTHORS.txt](skills/build-pc98-fonts/assets/common/FONT_SOURCE_AND_LICENSES/WQY_AUTHORS.txt). |
| [scott0107000/BoutiqueBitmap9x9](https://github.com/scott0107000/BoutiqueBitmap9x9) | Unmodified v1.93 font used in multi-source font regression tests, along with upstream M+, BestTen-DOT, and Fusion Pixel contributors; see the [upstream notice](tests/fixtures/fonts/boutique9/OFL-BoutiqueBitmap9x9.txt). |
| [joncampbell123/dosbox-x](https://github.com/joncampbell123/dosbox-x) | Optional PC-98 emulator test environment and reference for HDI/FDI, IPL1, and FAT field layout; see [format notes](skills/build-pc98-disk-toolchain/references/formats.md). |
| [morkt/GARbro](https://github.com/morkt/GARbro) | Optional Windows archive and image reader. The installer can build the DLLs from pinned upstream source. |
| [python-pillow/Pillow](https://github.com/python-pillow/Pillow), [fonttools/fonttools](https://github.com/fonttools/fonttools) | Image I/O, font parsing, bitmap canvas composition, and glyph building. |
| [yaml/pyyaml](https://github.com/yaml/pyyaml) | Skill frontmatter and YAML configuration validation. |
| [imageio/imageio-ffmpeg](https://github.com/imageio/imageio-ffmpeg), [FFmpeg/FFmpeg](https://github.com/FFmpeg/FFmpeg) | Audio decoding and output verification; tests use the standalone FFmpeg binary from imageio-ffmpeg. |
| [Unicorn](https://github.com/unicorn-engine/unicorn) | Offline 16-bit x86 execution and I/O port tracing for COM, MZ, and Win16 NE probes. |
| [nathanhi/pyfatfs](https://github.com/nathanhi/pyfatfs) | Independent FAT filesystem readback in HDI expansion regression tests. |
| [pybind11](https://github.com/pybind/pybind11) | Python bindings for the optional C++26 native accelerator. |
| [astral-sh/ruff](https://github.com/astral-sh/ruff), [python/mypy](https://github.com/python/mypy), [coveragepy/coveragepy](https://github.com/coveragepy/coveragepy), [python-jsonschema/jsonschema](https://github.com/python-jsonschema/jsonschema), [astral-sh/uv](https://github.com/astral-sh/uv) | Formatting, linting, static type checking, branch coverage, JSON Schema tests, and cross-platform dependency locking. |

The WQY conversion project's [upstream README](skills/build-pc98-fonts/assets/common/FONT_SOURCE_AND_LICENSES/AMUSEMENTCLUB_README.md) also credits [pcf2bdf](https://github.com/ganaware/pcf2bdf) and [Bits’N’Picas](https://github.com/kreativekorp/bitsnpicas).

Each upstream project retains its own copyright and license. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) and [third_party.json](third_party.json) for bundled files and SHA-256 hashes, and [requirements.txt](requirements.txt) / [requirements-dev.txt](requirements-dev.txt) for pinned Python packages.

## License

Original code, skill instructions, documentation, and synthetic fixtures are licensed under **GPL-2.0-only**. Bundled third-party fonts keep their own terms, including the WenQuanYi font exception and the BoutiqueBitmap9x9 composite upstream notice. See [LICENSE](LICENSE), [NOTICE.md](NOTICE.md), and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
