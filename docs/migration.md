# Migration from the earlier installed skill set

The ten primary names are listed in [README](../README.md). Historical names map as follows:

| Earlier entrypoint | Current location |
|---|---|
| reverse-pc98-engine | reverse-pc98-ida; comparison tools in debug-pc98-dosbox-x |
| build-pc98-wqy-font-release | build-pc98-fonts; source packaging in build-pc98-release |
| localize-pc98-game-end-to-end | build-pc98-release |
| build-pc98-text-toolchain | Same name, canonical text manifest v2 |
| debug-pc98-dosbox-x | Same name, shared indexed-image comparison core |

Two functions were intentionally retired: standalone pack-spans and the optional workflow for adding a new name-input picker. Existing custom-name rendering/fallback remains supported.

Text v1 migration requires the old CSV, controls, stream manifest and original bytes. Use [the text migration commands](../skills/build-pc98-text-toolchain/references/manifest-v2.md) and write a new output. Explicitly map old translation column names; do not infer missing identities or overwrite accepted revisions.

Project v1 manifests remain readable/verifiable. [Project migration](../skills/build-pc98-release/references/project-v2.md) preserves evidence but marks historical completions without input snapshots for reconciliation. Reattach valid existing reports rather than fabricating fingerprints or rerunning unaffected gameplay.

The public repository normalizes shared dependencies into one skills directory. The existing installed copies on a development machine are deployment artifacts, not additional source repositories. Review and archive duplicate names in other discovery roots when switching installations.

Machine-specific IDA settings and absolute personal paths have been replaced by local configuration. Historical CINEMA references remain optional project evidence with their original version and coverage limits.

## 0.1.0 to 0.2.0 run options

The maintenance refactor keeps the existing script paths, command arguments, skill names and v1/v2 readers. Implementations now live in the installed `pc98-runtime/pc98_toolkit` namespace. Update a managed skill selection through the installer so its shared runtime moves with the entry points; copying one facade alone is insufficient. Font source release tools include their options-runtime dependency closure.

Project validation now rejects empty stage graphs, unknown workflow names and incomplete records. Pending projects remain valid without claiming readiness. Existing OP reports are bound to validator source hashes and become stale after relevant tool updates; rerun the static audit against the current final consumer streams. This does not automatically change project data or require replaying unrelated native evidence.

Existing direct CLI/API calls retain their defaults. Skill workflows now begin by selecting actions and confirming unresolved run settings. Create project configs with pc98_options.py init; do not silently reinterpret the machine config checked by doctor.py. Existing game plan/profile files remain usable and are explicitly referenced from context. The installer adds the tracked runtime resource when updating the same managed skill selection.

## Contract-based execution

Start each task by asking about its key contract items, reusing decisions already confirmed in the session. The executor chooses routine implementation details. Whole-game extraction remains the input contract for translation; current accepted handoffs are reusable. Translation remains faithful and reliable, and packaging requires passing static validation of current candidate inputs.

Configured execution, inherit and check-action accept --config without --confirmation. Explicit receipts still bind settings and context; confirm/verify keep their existing format and responsibilities. Receipt absence is not a claim of user confirmation. Existing receipts may become stale when their option catalogs change.

Quality review completion follows current text fingerprints, delivery coverage, findings and pending work. translation_subagents permits delegation; it does not require an independent reviewer. Optional require_two_pass, require_independent_review and require_full_read settings default to false. They also have corresponding audit CLI switches. Two-pass booleans in old ledgers remain factual method records and are optional unless two passes are required. No historical reading or method records are fabricated. Configured new workflows only require polish when require_two_pass is selected; existing project graphs retain their recorded scope.

Python data operations now require callers to supply structurally valid in-memory inputs. Use existing loaders or explicit validators for external data; no special runtime wrapper or proof token is required. Valid input formats and fingerprints are unchanged. A programming error is no longer a recoverable per-file audit finding; CLI/worker boundaries retain a failure response. Adapter implementations should raise AdapterError for expected stream rejection. Localization pack completion also requires a current OP static report; build candidate streams and validate them before packaging.

## Separated translation and localized adaptation

Before new translation, the project adapter separates prose and controls, retaining structural bytes/anchors for merging at build time. A legacy inline-token CSV is not proof of separation. Ask the developer whether localized adaptation is allowed; allow_localized_adaptation defaults to null, distinct from false and true. The setting is shared by text, translation and release options and carried by shared/gap handoffs.

Configured draft/polish waits for that choice; preview, preparation, export and read-only audit remain available. Direct local-model generation inherits a declared batch choice or accepts --allow-localized-adaptation / --no-allow-localized-adaptation. Old batches remain readable and fixed-ID imports keep their earlier checks. A developer choice changing an already-declared batch policy requires a new batch.

This update defines the policy and handoff. Generic CSV/local-model and OP interfaces still use fixed correspondence and source-control semantics. Projects that actually reorder/split/merge records or change controls implement their own mapping, builder, static validator and release integration. They must not invent a passing strict-format report or treat the new option as a check bypass.
