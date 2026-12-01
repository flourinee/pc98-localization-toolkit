# Resume and release from current evidence

## Inventory before selecting a baseline

Map originals, unpacked EXEs, IDBs, parsers, text masters, locked overrides, font maps, native fonts, experiments, releases, and diagnostics. Inventory the whole project, but avoid treating vendored runtimes, model caches, or repeated extracted packages as new research. Follow current code and hash-bound regression evidence when an early specification was superseded; record the correction.

Keep two baselines where needed: the immutable original for correctness comparison and the user-selected current build for the intended modification. Rebuilding from originals must reproduce all accepted downstream fixes, not merely the latest text. Compare current effective master values with release bytes to identify unapplied edits.

The stage manifest is an index. Supplement it with row/action review status, a dependency list, and verification scope. Record skipped or incomplete checks explicitly rather than inventing evidence roles that imply completion.

## Dependency-aware validation

| Change | Evidence that normally needs updating |
|---|---|
| Text or accepted override | effective-value reconciliation, current proofreading of all four quality requirements for changed text, encoding, slot limits, pointers, rebuilt controls, affected display |
| Font map/glyph source | stable allocation, protected slots, coverage, source-pixel comparisons, every consumer using those codes |
| Renderer/EXE patch | input bytes, changed instruction windows, relocation/ABI, real call sites, impacted UI and runtime state |
| Compression/container | no-edit byte preservation, edited native decode, offsets/lengths, allocation capacity |
| Packaging only | contents, provenance, deterministic archive, extracted installer and resulting hashes |

Reuse unaffected valid evidence with its original scope and input hashes. Do not rerun a whole game merely to repackage identical inputs; do not reuse old runtime evidence for modified code without checking the dependency.

## Package the requested kind of output

- A full local directory may include user-owned game assets. An overlay may include complete replacement files or deltas; a delta is not automatically free of original copyrighted material. A minimal source-only installer can omit game/font assets entirely when it recreates the authorized change from verified local inputs.
- For a minimal patch, specify accepted input hashes and exact output hashes. Validate old instruction bytes, detect an already-patched input, and reject unknown versions. Prepare output before replacing files; use a same-directory atomic replacement where available, recheck the input immediately before replacement, and follow the selected recovery policy. With enable_project_vcs=true, checkpoint affected project files in Git/SVN and recover from recorded revisions instead of retaining old-file backups; other projects/installers retain their explicitly selected restore mechanism.
- Multi-file updates need an all-input preflight and recoverable application plan; one atomic EXE replacement is not a multi-file transaction. Specify rollback behavior and save/config exclusions.
- Test the installer extracted from the actual final archive, including a path containing spaces/non-ASCII characters, supported baselines, a second application, unknown input rejection, and backup/restore where offered. Do not rely only on its source-tree test.
- Inventory every packaged file and hash. Build deterministic archives twice when reproducibility is part of the release contract. Include corresponding tools, profiles, source fonts, and their separate licenses. Do not describe an OFL contribution as covered by the WQY GPL font exception.

No disk image available means no claim about free clusters, floppy allocation, or image bootability. A directory overlay still requires segment limits, container field widths, and available installation storage checks appropriate to that deliverable.

## CINEMA corrections that motivate these rules

- `work/engine_spec.md` originally described ST tables as opaque and suggested variable text replacement was sufficient. Later `tools/cinema_dat_tool.py` and `tools/README.md` establish 791 scene pointers that must move. SIM and EXE also gained separate text adapters after the initial DAT scope.
- `work/text-reflow-20260910/README.md` records tests that preceded two final EXE edits; later name-origin analysis corrected the catalog/player distinction. Intermediate success did not prove the final layout.
- `work/translation-import-20260908/README.md` distinguishes applying all existing decisions from rereviewing all text or resolving all pending questions.
- `work/mainline-release-20260921/` and `tools/cinema_apply_namefix.ps1` illustrate final-archive verification and narrowly scoped updates. September 19 experimental save/auto-save/rest features are not inherited into mainline solely because their build exists.
- `work/full-guide-20260922/汉化判定核查报告.md` adds later numeric/state and selected normal-route evidence. It also records a shared ending-text distinction still needing linguistic review; equal gameplay results do not certify all prose.

These are optional project paths and revision-specific observations, not dependencies or universal release counts.
