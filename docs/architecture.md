# Repository layout and interfaces

The [optional C++20 core](cpp-migration.md) provides in-memory kernels including MODE1/2352, QNT, VSP4, PMS16, binary difference runs and checked relocation batches through a private pybind11 extension. Python retains the CLI, project adapters, validation, file I/O and reference implementations. The runtime selects a backend per operation. Standard installation remains Python-only.

The shared runtime exposes `pc98_toolkit`. Its binary, graphics and font codec modules provide bounded integers, range differences, planar decoding, indexed comparisons, packed masks and stable encoding. Translation, font and release tools use the same contracts. Text manifests, project manifests, run options, project history and OP adapters use relative imports inside that namespace. Historical script paths remain CLI/import facades, and the installer still deploys the same flat skill layout. Use one deployment per interpreter; the standalone example selects its requested runtime before importing toolkit code.

`pc98_toolkit.io` owns deterministic JSON, streaming SHA-256 and atomic JSON replacement via temporary sibling files. Conditional writes compare the expected fingerprint while holding a local, per-user OS lock through replacement. Staged multi-file publications replace only their named artifacts and roll back on write failure. Editable workspaces can reuse matching contents. Host filesystem paths and DOS filesystem paths keep separate validation rules.

OP audits execute in-process via `create_adapter(profile, file_entry)` with isolated unique module loading and `sys.modules` cleanup so multiple project adapters never collide.

```text
skills/       Ten PC-98 entrypoints plus four shared dependencies
scripts/      Install, validate, example, test and source-release commands
tests/        Distribution regressions and licensed font fixture
examples/     Original synthetic source data and an executable adapter
docs/         Setup, migration and release instructions
LICENSES/     Verbatim third-party license notices
components/   Independent programs with their own source provenance and licenses
```

toolkit.json records version, primary/shared roles and code dependencies. Skills stay in a flat layout after installation. Optional workflow links do not force a circular Python dependency.

Text uses pc98-text-manifest-v2 as the master; CSV and controls are derived views. Semantic fixups use stable consumer identities. Translation projects keep terminology, character notes and actual independent-review evidence separately. Effective override layers have explicit precedence and exact fingerprints.

The image comparison core is shared with the verified DOSBox-X four-plane decoder. Audio readback verifies files and declared evidence identity; driver/clock correctness comes from native project evidence.

Multi-source fonts retain stable map assignments and per-glyph source parameters. WQY v1 tools remain available. The release skill's font-source packager is separate from the repository source packager in scripts/build_release.py.

The [linked build plan](../skills/build-pc98-release/references/production.md) resolves every page before writing any direct address. The VM, CFG and OP audit share the same stable page and record identities. Final readback reconstructs these identities from actual files and checks mapped text separately from original byte preservation. An omitted page cannot contribute to a full-project proof.

Project manifest v2 supports dependency graphs and marks affected results stale. Consistent pending work is distinct from a complete deliverable.

The shared IDA skill handles database identity and address mapping. [IDA-MCP](ida-mcp.md) comes from an optional upstream Git submodule with its own environment. The skill installer deploys the instructions and local address helper. The font canvas, translation and codec helpers remain general-purpose shared skills.

The test suite is self-contained: WQY sources are bundled with the font skill, and the second native bitmap font is a pinned repository fixture with its original notice. No external PC-88 skill installation is required.

Each primary skill owns config/defaults.json, config/options.json and references/options.md. skills/pc98-runtime contains the shared option resolver CLI without SKILL.md. toolkit.json lists it as a resource required by PC-98 entrypoints, independently of the fourteen discoverable skills. See [run options](run-options.md).

The disk skill preserves linear HDI/FDI container bytes and edits explicitly selected FAT12/16 volumes. IPL1 CHS and FAT logical-sector sizes are distinct. The release coordinator controls optional HDI construction with build_hdi_image and retains native-boot verification as a separate scope.

The grow-hdi capacity policy plans allocation across the full change set and expands a terminal HDI volume when necessary. It retains the FAT type, cluster size and cluster numbers, records layout relocations, and updates the BPB/container/IPL1 capacity fields. Fixed-capacity mode remains the default. Independent PyFat readback is a development check; project boot/runtime evidence remains separate.

The NE skill is the PC-98 Windows 3.x/Win16 branch. It identifies the secondary executable signature, reports segmented loader metadata, and exports or conservatively rebuilds Windows NE RT_STRING blocks. The resource path preserves code/data segments and fixups. Explicit segment extension is a separate operation with checked relocations, including non-additive 16:16 pointers. Unknown relocation types and unsupported stack or DGROUP changes remain blocked. Runtime selectors and GDI font selection are distinct from DOS real-mode addresses and CGROM replacement.

Core Python operations consume established contracts: nested text/file/record, project/stage/artifact and audit types live in pc98_toolkit.contracts. Manifest loading and explicit validate/verify/audit functions establish format and integrity; source projections, effective text and CSV export trust the caller's valid snapshot. Import parses and conflict-checks the incoming view without revalidating unchanged source bytes. Project state updates assess current filesystem evidence without repeating shape validation.

AdapterError describes a rejected stream or failed semantic check. KeyError/TypeError and other implementation faults propagate through core operations and become command/worker failures at the outer boundary. Cleanup and transactional rollback still re-raise failures. A current static OP report is required before a localization pack stage can be completed, in addition to parser verification and release completion.
