# PC-98 Localization Toolkit

Ten PC-98 workflow skills, four bundled shared skills, a shared Python runtime (`pc98-runtime` / `pc98_toolkit`), and runnable tools for lossless text handling, evidence-backed translation, asset validation, fonts, disk/NE toolchains, and source releases.

The [IDA-MCP component](components/ida-mcp/README.md) is a separately installed GPL-3.0-only program. Its [installation and offline checks](docs/ida-mcp.md) use an independent environment.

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

For runtime tools use [requirements.txt](requirements.txt). For development use [requirements-dev.txt](requirements-dev.txt). The toolkit, development environment, native build and IDA-MCP have separate hash-checked locks.

`scripts/check.py` validates the bundle, discovers all tests under `tests/`, checks nonempty results with zero failures and skips, runs self-tests and exercises a flat installation. Add `--coverage` for branch coverage. Run `python scripts/check_quality.py` and `python -m pip check` for [development checks](docs/development.md).

Synthetic tests verify tool behavior. Each project supplies evidence for native decoding, timing, playthrough coverage and distribution rights.

Copy [config.example.json](config.example.json) to the Git-ignored `config.local.json` and run `python scripts/doctor.py --config config.local.json` to check the local tools and paths. Executable names such as `ffmpeg` can resolve through PATH.

## Skill installation

```sh
python scripts/install.py install --dry-run
python scripts/install.py install --target /path/to/skills
python scripts/install.py verify --target /path/to/skills
python scripts/run_example.py --skills-dir /path/to/skills --out .artifacts/installed-example
python scripts/install.py uninstall --target /path/to/skills
```

The installer deploys fourteen skills and the shared runtime as sibling directories. The v2 receipt records the Git revision and file hashes. Updates use temporary staging for rollback and skip unchanged components. Keep source history in Git and project files outside the installation.

## Optional C++26 core

Use a clean checkout, CMake, Ninja, a C++26 compiler and matching CPython headers. See [build instructions and benchmarks](docs/cpp-migration.md).

```sh
python -m pip install -r components/pc98-native/requirements-build.txt
python scripts/build_native.py
python scripts/check_native.py
python scripts/install.py install --target .artifacts/accelerated --native-manifest .artifacts/native/package/native-manifest.json
python scripts/install.py verify --target .artifacts/accelerated
```

Run the deployed scripts in a fresh process. `PC98_BACKEND=auto` selects LZSS compression, planar decoding, indexed comparison and PCM statistics. `native` forces the extension, including LZSS decompression and bitmap checks. `python` uses the reference implementation. Installation and verification check binary hashes and capabilities. Startup checks platform, ABI and API compatibility.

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

## Contracts and workflow options

- Translation starts from the text toolchain’s accepted [whole-game extraction handoff](skills/build-pc98-text-toolchain/references/full-extraction-gate.md).
- Agree on the build with the author using the [kickoff questions](skills/pc98-runtime/USAGE.md#技能的第一步). The [option index](docs/run-options.md) lists the settings available to each skill.
- Translate the separated prose once, proofread it, restore the inline structure and audit the final consumer bytes.
  - Translation and proofreading share the [quality and tradeoff criteria](skills/localize-game-text-two-pass/references/translation-quality.md). See also [Japanese–Chinese localization](skills/localize-game-text-two-pass/references/japanese-chinese-localization.md) and [opt-in paragraph reflow](skills/localize-game-text-two-pass/references/project-paragraph-reflow.md).
  - PC-98 batches use `restore_text_structure.py` before import. See the [offset and restoration contract](skills/localize-game-text-two-pass/references/text-structure-roundtrip.md).
  - Record the author’s `allow_localized_adaptation` choice and any project-specific [mapping and control changes](skills/translate-pc98-text/references/translation-contract.md#localized-adaptation).
  - Faithful translation and later content editing remain separate assignments, with source-attributed notes and branch-level scope review; see [faithfulness and content notes](skills/localize-game-text-two-pass/references/faithfulness-and-content-notes.md) and [branch-level scope review](skills/localize-game-text-two-pass/references/restricted-content-scope-review.md).
- **Local models, gap exchange, and project handoffs**: Translation and release coordination share typed `translation_options`, including an optional local OpenAI-compatible backend (`local-openai`). `local_model.py` produces plain-text candidates with `structures.json`, `plain-review.json`, and pending-only CSV rows. Gap tools scan missing translations, export a fingerprinted batch with a project-specific `HANDOFF.md` (and optional hash-bound project notes), and merge accepted rows with conflict checks after restoration. See [gap exchange and local models](skills/translate-pc98-text/references/gap-exchange-and-local-model.md) and [project handoff usage](skills/translate-pc98-text/references/project-gap-handoff.md).
- Projects can exchange a [five-column CSV and its identity files](skills/build-pc98-text-toolchain/references/minimal-csv.md). Translation audit, packing and release consume a current [OP static audit](skills/build-pc98-text-toolchain/references/op-static-audit.md).
- **Embedded vs. emulator fonts**: `run_options.font_deployment` selects `emulator` (default) or `embedded` game-owned glyph resources. Embedded mode requires project-specific resource/loading/provider integration and cannot enable dual external emulator fonts. See [embedded fonts](skills/build-pc98-fonts/references/embedded-fonts.md).
- **Win16 NE branch**: PC-98 Windows 3.x / Win16 games use [build-pc98-ne-toolchain](skills/build-pc98-ne-toolchain/SKILL.md), preserving protected-mode selector/far-pointer and GDI font constraints (distinct from DOS MZ and PE), with offline `RT_STRING` rebuilding, native-string candidate scanning, relocation expansion, and code-patch auditing; see [code patch audit](skills/build-pc98-ne-toolchain/references/ne-code-patch-audit.md).
- **HDI dynamic growth and opt-in project VCS**: HDI packing supports dynamic cluster allocation and optional growth of the terminal FAT12/16 volume and image, preserving cluster identities and verified with an independent FAT reader in tests; see [growth configuration and limits](skills/build-pc98-disk-toolchain/references/hdi-growth.md). The opt-in `enable_project_vcs` switch reuses or initializes Git or local SVN for each project so updates use explicit checkpoints instead of old-file backups; see [project version control](skills/build-pc98-release/references/project-version-control.md).

Recovered, hash-bound OP specifications can now generate a parser and static interpreter, including conservative control-flow graphs, bounded state execution and semantic event traces. Generated adapters integrate with existing OP audits. See the [specification and CLI contract](skills/build-pc98-text-toolchain/references/static-interpreter.md) and [runnable synthetic example](examples/static-interpreter/README.md).

## Versions and releases

The [GitHub repository](https://github.com/flourinee/pc98-localization-toolkit) tracks source history through commits and version tags. Identify the tag and commit for each release. GitHub Releases automatically provide `Source code (zip)` and `Source code (tar.gz)` for the tag, so uploading another copy of the same source is usually unnecessary.

Runnable release assets still need the Python scripts, skills, shared runtime, resources, dependency instructions, and applicable licenses required to use them. Binary distributions must still meet the corresponding-source requirements of the applicable GPL licenses.

For offline delivery, a per-file manifest and separate checksums, or release-tool verification, optionally build and verify a source package from a clean committed Git checkout (or a non-Git tree with `SOURCE_MANIFEST.json` / `--source-manifest`):

```sh
python scripts/build_release.py --out dist
python scripts/build_release.py --verify-dir dist
python scripts/build_release.py --verify dist/pc98-localization-toolkit-0.3.0.zip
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
| [pybind11](https://github.com/pybind/pybind11) | Python bindings for the optional C++26 core. |
| [astral-sh/ruff](https://github.com/astral-sh/ruff), [python/mypy](https://github.com/python/mypy), [coveragepy/coveragepy](https://github.com/coveragepy/coveragepy), [python-jsonschema/jsonschema](https://github.com/python-jsonschema/jsonschema), [astral-sh/uv](https://github.com/astral-sh/uv) | Static diagnostics, grouped type checking, branch coverage reporting, schema contract tests, and universal dependency locking. |

The separate IDA-MCP component also uses [FastMCP](https://github.com/PrefectHQ/fastmcp), [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk), [Starlette](https://github.com/Kludex/starlette), [Uvicorn](https://github.com/Kludex/uvicorn), [Pydantic](https://github.com/pydantic/pydantic), [pytest](https://github.com/pytest-dev/pytest), and [Colorama](https://github.com/tartley/colorama). Thank you for the protocol, server, validation, and testing support.

The WQY conversion project's [upstream notes](skills/build-pc98-fonts/assets/common/FONT_SOURCE_AND_LICENSES/AMUSEMENTCLUB_README.md) also credit [pcf2bdf](https://github.com/ganaware/pcf2bdf) and [Bits’N’Picas](https://github.com/kreativekorp/bitsnpicas) in its conversion workflow.

Each project retains its own attribution and license. See [third-party notices](THIRD_PARTY_NOTICES.md) and [third_party.json](third_party.json) for bundled files and provenance hashes, and the [runtime](requirements.txt), [test](requirements-dev.txt), and [IDA-MCP](components/ida-mcp/requirements.txt) dependency declarations for versions.

## License

Original code, instructions, documentation, and synthetic fixtures are **GPL-2.0-only**. Third-party fonts retain their own terms, including the WQY font exception and the complete BoutiqueBitmap9x9 upstream composite notice. See [LICENSE](LICENSE), [NOTICE.md](NOTICE.md), and [third-party sources](THIRD_PARTY_NOTICES.md).
