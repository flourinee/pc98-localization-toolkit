# Changelog

## 0.5.3 — 2026-12-31

- Build the pinned GARbro libraries automatically on Windows when the selected skills include image support. Use the local submodule or fetch and verify the same revision and its dependencies.
- Check a sample ALD before installing the libraries, track their hashes in the receipt and reuse matching files offline. Existing external directory settings still take priority.
- Keep the base skills usable if the optional build fails. Use `--garbro required` to stop before replacing an installation or `--garbro off` for an offline base install.

## 0.5.2 — 2026-12-31

- Pin GARbro as an optional Git submodule. Source ZIPs list external revisions in `SOURCE_MANIFEST.json` and exclude upstream checkouts.

- On main, opt into C++26 reflection to compare GARbro directory fields against the toolkit ALD reader with `PC98_BACKEND=native`.

- Add optional read-only GARbro support for archive listings, numbered exports, PNG previews and independent checks of physical ALD entries.

## 0.5.1 — 2026-12-31

- Check stage-specific evidence when completing or reopening projects. Use the trust-ai preset to retain the previous mandatory checks. Review independence remains a separate setting.
- Add poc, standard, release and trust-ai presets. Shorten the 14 skill entry points and link to task-specific instructions.
- Group first decode failures across script directories. Export whole scenes to assigned translators and check terminology, ownership and review records before merging.

- Enable `require_independent_review` by default across project, translation and release option catalogs and `audit_translation.py`. Projects that intentionally use single-actor self-review should set `require_independent_review: false` (or pass `--no-require-independent-review`); setting `skip_second_pass_and_review: true` automatically disables the default review requirement unless a review method is also explicitly requested.

- Check cached script records against the exact input and rebuilt bytes. Reject edits outside text records. Compare packed script readback with expected consumer units and an optional independent engine reader, preserving message boundaries.

- Enable Mode 1 extraction, QNT, VSP4 and PMS16 on compatible API 2 extensions. Keep PMS8 explicit.
- Export 23 [read-only engine profiles](docs/reflected-engines.md) on strict C++26 reflection builds. Check Ayayo scripts, CMF init, root and event records, MDR, MSD, staff timing, SC, INS, EDT instructions and CINEMA text tables.

- Reuse audited page layouts, bound NE change details and verify merged physical archive edits. Preserve the optional addressee in strictly validated text manifests.
- Index literal terminology and first route visits. Reduce FAT scans, duplicate template decoding, per-glyph comparisons and repeated opcode or encoding checks.
- Add deterministic public API and whole-command benchmarks with synthetic inputs. See [performance and backend decisions](docs/performance-b8-b15.md).

## 0.5.0 — 2026-12-29

- Build linked script trees from TextManifest, preserve declared text-run entries and verify each target through the project OP gate. Read mapped translations independently from original CP932 bytes.
- Migrate checked multi-page save references and support explicit ISO block origins. Validate AliceSoft container lengths, image boundaries and individual resource exports.
- Improve hard breaks, anchor review, Win16 font and relocation handling, probe addresses, text VRAM comparison and voice re-entry. Detect optional Tk and Unicorn capabilities.
- Separate issue, event, change, evidence and review logs. Add compact summaries, stable pagination, per-record filters and comparisons while preserving existing output defaults.
- Read existing CSV views by window or scene. Preflight local requests before contacting a service, reuse verified responses by content and keep full-context generation as the default.
- Keep listening decisions with a human reviewer. Resume local work orders, track media budgets and verify ordered PCM and scene identity separately.
- Register artifact batches in one transaction, reuse a decoded program across independent VM executions and project text as original, placeholder or address after execution.
- Preview target impact, recheck prior bytes before reuse and keep full rebuilds available. Expose lightweight plans through the runtime.
- Isolate shared IO, validation, NE, font packaging and address helpers. Check shared settings for drift. Explain installation dependencies and sizes before deployment.
- Keep native API 2 and add strict field validation and a fast path for equal blocks. Rebuild optional extensions from the release revision before upgrading installed skills.

## 0.4.0 — 2026-12-29

- Compile direct references with explicit fixups and independently reparse each target. Export address maps for external tables, playback windows and validated save migrations.
- Add reviewed phrase anchors, dynamic window simulation, a local layout editor, bounded branch witnesses, cross-stream calls, table lookup and state analysis.
- Add constrained NE extensions, offline x86 execution, timed port observations, and paired emulator comparisons.
- Read and rebuild DRI, ALD, VSP, PMS, QNT and indexed ZL variants. Construct a Win16 dual-cmap font directly from verified glyph interchange masks.
- Support mixed-mode CD inspection, ISO creation, HDI/FDI save transfer, atomic file publication, block patches, scene and speaker review, and local route guides.
- Synchronize the Python tools across three branches. Add native API 2 field relocation and binary difference kernels on cpp20 and main. Keep C++26 reflection on main.
- Expand testing to first-party Python scripts, subprocesses and tests, with native differential and source coverage checks.

## 0.3.0 — 2026-12-28

- Split the optional native extension baseline across branches: make `cpp20` the default branch with a C++20 compiler baseline, keep `main` as the experimental C++26 and `<meta>` reflection branch, and leave `python` as the Python-only maintenance branch.
- Add opt-in IDA-MCP discovery to `doctor.py`. Check the upstream worker interpreter, pin database calls by instance ID and optionally verify the original input path and SHA-256.
- Replace the bundled IDA-MCP variant with an optional upstream Git submodule pinned to v5.2.0. Retain the reverse-engineering skill, switch its guidance to stdio and explicit instance IDs, and exclude the plugin from toolkit builds, CI and releases.
- Generate a static OP interpreter, control-flow graph, bounded event traces and an audit adapter from a versioned specification and its evidence. Audit reports resolve portable input paths relative to the report.
- Add an optional native compute core and pybind11 extension with locked build dependencies, staged installation, rollback, forced differential tests and workload benchmarks. Automatic selection covers LZSS compression, planar decoding, indexed comparison and PCM statistics. LZSS decoding and bitmap checks remain available in native mode.
- Align font encoding and audit rules, check donor collisions and glyph masks, compare logical ink across opposite palettes and publish reproducible source packages with one runtime.
- Bound FAT allocation below reserved values, release zero-length chains, batch directory updates, tighten NE identification and separate RT_STRING handling.
- Support safe replacement of derived outputs, resumable local translation, loopback-only plaintext credentials, protected text layers and validated five-column imports.
- Unify comparison exit codes (0 equal, 1 different, 2 invalid input). Remove constant report disclaimers while preserving measured results, identities and stage decisions.
- Move tests and fixtures out of deployed skills. Check the full runtime under strict mypy and expand Ruff, schema, deployment and CLI regression coverage.

- Require prose/control separation before translation and structural merging at build time. Add a nullable developer choice for faithful localized adaptation, inherited by configurations and handoffs; structural remapping remains a project-adapter capability.

- Adopt task contracts across all skills: ask about key contract items before work, preserve faithful translation, and require static validation before packaging. Reuse current whole-game extraction handoffs.
- Trust typed in-memory manifests, font maps and parsed CSV records; retain external parsing and explicit integrity checks. Propagate implementation failures to command boundaries and require current static evidence before pack completion.
- Expand static diagnostics and grouped type checking to all owned production Python tools.
- Make configuration receipts optional for execution and inheritance. Separate quality coverage from optional two-pass, independent-review and full-reading requirements; retain explicit user restrictions.

- Reject empty/malformed project completion manifests through both CLI and Python APIs, while retaining pending projects and legacy readers.
- Isolate each OP adapter audit in a fresh interpreter, support dataclass annotations, and compute reference identities once per stream.
- Require nonempty structured unittest results; bind custom source releases to committed Git inputs or an explicit hashed inventory.
- Move shared text/project/adapter/configuration logic into `pc98_toolkit`, preserving script entry points and flat skill deployment; unify transactional JSON and hashing.
- Add public interface types, schema contract tests, scoped static/type checks, optional branch coverage, and universal hash-checked dependency locks for toolkit environments.

- Integrate emulator/embedded font deployment selection, keeping the emulator default and rejecting incompatible dual external-font outputs.
- Document provider ABI/layout, mutable glyph buffers, complete code coverage, segmented memory, effective diagnostic-font comparisons and final-package acceptance for embedded fonts; preserve the installed WQY source-consistency guidance.
- Preserve embedded deployment preparation dependencies in custom graphs and require an explicit deployment mode for new embedded stages; test downstream invalidation without disturbing unrelated evidence.
- Synchronize existing Win16 native-string/relocation/patch-audit tools and version-scoped runtime guidance, and include their offline suite in the repository checks.

- Require hash-bound final-byte OP acceptance: actual text consumption, source controls and semantic targets, with mandatory gates in translation and localization release verification.
- Add opt-in project Git/local SVN initialization and explicit checkpoints; enabled project updates do not make old-file backups.
- Add a legacy-compatible second translation phase and exact five-column CSV views/gap exchange with identity sidecars and separate accept/pending/skip decisions.

- Generate a project-specific HANDOFF.md for every gap export, with optional hash-bound notes, actual scope/settings and writeback instructions; retain legacy batch reading.
- Merge current branch-level content-scope review guidance while keeping source classification separate from blocked translation and bilingual review.

- Require complete, current extraction of all original game text before any translation activity; record blocked tasks until source coverage is verified, including native UI, branches and image text.
- Preserve and integrate the local NE guidance for dual DOS/Win16 consumers, native UI resources, display-specific encodings and combined patch evidence.

- Integrate the PC-98 Win16 NE toolchain with ten module configs and the existing faithful-translation follow-up guidance.
- Add opt-in HDI growth with whole-plan allocation, FAT/root-directory resizing, preserved cluster identities and bounded container/IPL1 updates.
- Verify grown FAT12/16 volumes with an independent reader, including directory growth, sector-size differences and 16/32-bit volume totals.
- Skip unchanged components during installation updates so an open, unmodified skill directory does not block synchronization; retain full receipts and rollback for changed components.

- Add missing-translation scans, fingerprinted gap CSV exports and conflict-checked atomic writeback to the selected text master.
- Add optional loopback OpenAI-compatible drafting with shared translation/release configuration, bounded requests and pending-only candidates.
- Require full text and complete glossary reading for translation/review, prioritize faithful and accurate meaning, and validate matching reading evidence in configured review audits.
- Insert a static translation-gap stage before configured font/release builds; keep skipped review explicit and historical evidence scoped.

- Add build-pc98-disk-toolchain for linear HDI/FDI containers, bounded IPL1 volumes and FAT12/16 extraction/repacking, including explicit allocation and directory changes.
- Add the optional build_hdi_image release branch and disk workflow; support additive skill installation without persistent backups.

- Add six coordinated run switches for dual emulator fonts, translation subagents, skipped second-pass/review, runtime checks, music construction and CG extraction.
- Propagate project choices to skill execution gates and dependency plans; keep static validation and report omitted review/runtime coverage explicitly.
- Use Git for source history and recovery; routine deployment no longer creates persistent backup directories.
- Record the source commit and dirty state in installation receipt v2, retain conflict checks and temporary transaction rollback, and read legacy v1 receipts without depending on archived copies.

## 0.2.0 — 2026-10-15

- Added independent run configs, typed option catalogs and usage references for all eight PC-98 skills.
- Made option confirmation the first workflow step, with session-choice reuse and four shared-skill handoffs.
- Connected configured execution to CLI defaults, action gates and hash-bound plan/profile context while preserving legacy CLI/API behavior.
- Exposed audio read/decode settings, media previews, font defaults and probe runtime settings without weakening correctness checks.
- Included the common runtime in installation, upgrades and deterministic source packages.

## 0.1.0 — 2026-10-15

- First standalone repository containing eight PC-98 skills and four shared dependencies.
- Canonical text manifest v2, explicit v1 migration, fingerprinted CSV import and semantic structural-fixup checks.
- Scoped terminology, complete scene context, independent review workflow and source-bound audit reports.
- Complete audio readback, indexed-image comparison and a shared VRAM comparison core.
- Stable font maps, explicit multi-font provenance and portable deterministic font source packages.
- Dependency-driven project manifest v2 with downstream invalidation and read-only verification.
- Self-contained font fixtures, offline synthetic example, installer/uninstaller, release builder and CI.
- Retired standalone pack-spans and the optional new name-input-picker workflow.
- Preserved the historical scope of native game evidence; synthetic tests do not establish a full game playthrough.
