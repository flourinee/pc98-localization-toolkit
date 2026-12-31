# Installation and removal

[Choose a skill set by task](skill-selection.md#english-quick-guide) for a smaller download, an isolated trial or a change to an existing installation. [中文裁剪说明](skill-selection.md)

## GARbro

When a Windows installation includes `rebuild-pc98-images` directly or through another skill, the default `--garbro auto` builds the DLLs. Other selections and non-Windows installs skip this step. A dry run never downloads or compiles anything. A planned build excludes the unknown library size from the preview.

- Install Visual Studio Build Tools with MSBuild, desktop .NET support and a .NET Framework 4.7–4.8.1 targeting pack. The bridge uses the .NET Framework compiler at runtime. No C++ extension is needed.
- `git submodule update --init -- components/garbro` is optional. Without a local copy of the pinned commit, the installer fetches it from GitHub into a temporary folder. It checks the source fingerprint and the hashes of NuGet packages against `scripts/garbro.lock.json`. The repository and submodule remain untouched.
- `auto` warns and continues with the basic tools if the build or reader self-test fails. `--garbro required` fails before replacing the previous installation. `--garbro off` omits managed DLLs and removes them on update. Use it for an offline base installation. You can still pass an external `--garbro-dir` to the reader.
- The receipt tracks the upstream revision, build recipe and each deployed file. A matching installation is reused offline. Run `python scripts/install.py verify` to check hashes and open a synthetic ALD. See the [reader guide](../skills/rebuild-pc98-images/references/garbro.md) for a full image and archive test.

## Python environment

Create an isolated Python 3.11+ environment. requirements.txt pins runtime/build dependencies; requirements-dev.txt adds the compressed-audio decoder and independent FAT reader used by tests. The installer itself uses only the standard library.

The repository is the canonical source. Installing creates deployment copies rather than moving development files into a user profile.

The [IDA-MCP integration](ida-mcp.md) uses an optional Git submodule. The default installation works with the submodule uninitialized. To check out its pinned source, run `git submodule update --init -- components/ida-mcp` from the repository root. The upstream server and optional IDA GUI bridge are installed separately.

## Optional native kernels

Use a clean checkout with CMake 3.25+, Ninja, a C++26 compiler and CPython development headers. The C++ compiler is needed only to build the extension. The [migration notes](cpp-migration.md) cover measured workloads and backend selection.

```sh
python -m pip install -r components/pc98-native/requirements-build.txt
python scripts/build_native.py
python scripts/check_native.py
python scripts/install.py install --native-manifest .artifacts/native/package/native-manifest.json --target .artifacts/accelerated
python scripts/install.py verify --target .artifacts/accelerated
```

Use binaries from a trusted local build. The manifest pins the source revision, ABI, file hash and capabilities. Installation and verification check the extension hash and capability list. The installer runs a staged self-test before replacing the runtime. Startup checks platform, filename and API compatibility. Run the deployed scripts to use the extension.

| Function | Default `PC98_BACKEND=auto` with a compatible extension |
| --- | --- |
| `lzss_compress`, `decode_planar`, `compare_indexed`, `pcm_stats` | Native |
| `lzss_decompress`, `verify_bitmap`, `relocate_fields`, `difference_runs` | Python |

With no compatible extension, auto mode uses Python. Set `PC98_BACKEND=native` to require native implementations of the requested functions, or `PC98_BACKEND=python` to skip loading the extension. Start a new process after changing deployments. Reinstall the same selection without `--native-manifest` to return to a Python-only deployment.

## Targets and selection

install.py uses --target when supplied. Otherwise it reads CODEX_HOME/skills, falling back to the user's .codex/skills directory. It never changes CODEX_HOME or installs Python packages globally.

All ten PC-98 and four shared skills are installed by default. --skill may be repeated; declared code dependencies are added automatically. Consult toolkit.json for the dependency graph. Documentation may describe optional workflows outside a selected subset; install the whole bundle for the complete ten-module flow.

Keep all selected skills as siblings so Python imports and Markdown references resolve. When migrating an older installation split across .codex/skills and .agents/skills, reconcile any local edits into Git and resolve duplicate skill names. The installer does not silently modify a second discovery root.

To exercise an installed copy, run the example launcher from the repository and select the installed skills explicitly:

```sh
python scripts/install.py install --target .artifacts/installed-skills
python scripts/run_example.py --skills-dir .artifacts/installed-skills --out .artifacts/installed-example
python scripts/install.py uninstall --target .artifacts/installed-skills
```

The launcher and synthetic source data stay in the checkout; `--skills-dir` selects the deployed tool implementations.

### Understand a preview

`install --dry-run` reports `selection.components`, keyed by skill or resource. The `kind` field distinguishes an explicit request, a dependency, a default selection, the shared runtime and the runtime needed by the native extension. `required_by` lists direct selected consumers. Follow these names to see which skill brought in a transitive dependency.

`selection.installed_bytes` is the combined payload size for the selection, including the extension and its manifest if supplied. `selection.staged_bytes` counts only incoming files in components that will be replaced. Neither value includes receipts, existing rollback copies, caches, filesystem allocation units, external programs or Python dependencies. Check the component-level `files`, `bytes` and `updated` values before installing. If `remove_native` is true, read `selection.warnings` and supply a current native manifest to retain acceleration.

Any deployment with `pc98-runtime` can run the [standalone plan tools](skill-selection.md#仅使用共享运行库中的命令). A release-coordinator installation is unnecessary for single actions such as wrapping, screen checks, save conversion and file patches.

## Git history and deployment

Develop and commit changes in this repository. Recover a source version using Git, then run the installer from the selected checkout. Routine installation and removal do not create persistent archives.

- --dry-run reports the selection without creating the target or staging directories.
- Existing unmanaged directories or edited installed files require --replace, which discards those deployment copies. Move desired edits into the repository and commit them first.
- Receipt v2 records installed hashes and the source Git commit plus dirty state when installing from a Git checkout. A source ZIP has no Git metadata. It contains no executable skill instructions.
- Clean managed installations can be updated. Adding skills/dependencies is supported during update; removing installed skills requires uninstalling first.
- Updates compare file hashes and only stage/replace changed components, leaving unchanged directories in place. The result lists updated_components, and the receipt still records the entire selected deployment and current source commit. This avoids failing on an unchanged directory held open by another application.
- verify checks deployed files against their recorded hashes.
- uninstall removes the managed deployment. It refuses local modifications by default; --force explicitly discards them. It does not restore old directory copies.
- Replacement/removal uses temporary staging beside the target. Completed operations and successful rollbacks remove that staging. If rollback itself fails, the error identifies the retained transaction files for recovery.
- Legacy v1 receipts remain readable. Updating writes v2; removal does not depend on old archive paths. Existing historical archives are not touched.

Keep the receipt for deployment verification. Avoid placing an installation target inside the repository's source skills directory. For a clean update after committing:

```sh
python scripts/install.py install
python scripts/install.py verify
```

## Optional editor and CPU probe

Run `python scripts/doctor.py` in the Python environment that runs the toolkit. The `optional_capabilities` report covers Tk imports and Unicorn x86 support. Missing optional features leave the default check usable. Add `--require-tk`, `--require-unicorn` or both to make them mandatory for that run.

- The [layout editor](../skills/build-pc98-text-toolchain/references/layout-editor.md) uses the Tk bindings supplied by your Python distribution. The check opens no windows. A graphical session is still needed for interactive editing. `--export` works without Tk.
- The [offline CPU probe](../skills/debug-pc98-dosbox-x/references/x86-probe.md) uses Unicorn for execution. The development dependencies pin version 2.1.4. Its static `--check` mode works without Unicorn.

## Project options after installation

- In a `voices` plan, punctuation-only dialogue remains in the review queue with `reason: no-lexical-text`. To distinguish a new visit to the same location from repeated polling, set a new `visit_id` on entry and pass the same ID on `position` and `finished` events for that visit.
- The `guide` report groups observations by decisions, conditions, route status, step and return stack. Expand an entry to see each input and its observed state. In `roles` plans, `match` defaults to `substring`. Use `exact` for a whole line, or `boundary` to prevent a source term like 君 from matching 暴君. This checks adjacent characters without segmenting Japanese prose.
- The [Win16 font builder](../skills/build-pc98-fonts/references/options.md) checks Shift-JIS slot structure. Use `--code-format jis` for a JIS map, `--advance-mode cell` for a fixed-width consumer, or `win16_advance` for measured per-glyph spacing. Verify glyph selection and spacing on the target system.

## Native tool configuration

Copy [config.example.json](../config.example.json) to `config.local.json`. Configure the IDA and Python executables, `ida.cli` for `idamcp-hub`, the DOSBox-X executable and font, and optional FFmpeg. Relative paths resolve beside the config file. Bare executable names also resolve through PATH. Configure the MCP client separately for stdio.

By default `doctor.py` checks paths offline. Use `--require-native` to require all IDA and DOSBox-X paths. Run `python scripts/doctor.py --check-ida` to query the upstream CLI. An idle server has no open databases. For a specific database, use `--instance-id ID` and optionally `--ida-input FILE` to compare the input path and SHA-256. See [IDA session checks](ida-mcp.md).

Each project still supplies its hash-verified inputs, recovered layout and engine adapter.

## Run-option resource

The toolkit includes `pc98-runtime` for all ten PC-98 skills and the shared canvas, translation and address tools. Tests stay in the repository. It has no SKILL.md and is not an extra entrypoint. The receipt tracks its hashes alongside the skills. Updating a managed 0.1.0 selection adds this resource without changing the selected skills. Keep project configs outside installed directories; see [run options](run-options.md).
