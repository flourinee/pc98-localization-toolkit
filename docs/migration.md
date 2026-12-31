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

## Updating to 0.5.3

On Windows, the installer now [builds GARbro](installation.md#garbro) whenever the image skill is selected, including a full installation. Existing project manifests need no changes. To use the managed DLLs, clear any obsolete `garbro_directory` setting and omit `--garbro-dir`. Both still override the installed libraries.

Use `--dry-run` for a preview without network access. A first build can fetch the pinned source from GitHub and packages from NuGet. A verified installation with the same build recipe can be reused offline. Use `--garbro required` when you need the reader to work before the installer replaces an older copy. Use `--garbro off` to omit managed libraries or remove them on update.

The Python branch installs the pinned pythonnet wheels into a private directory under the image skill. The Python interpreter used to run the installer needs pip for this step.

## Updating to 0.5.2

Keep existing project manifests and settings. The [GARbro reader](../skills/rebuild-pc98-images/references/garbro.md) is optional and runs on Windows. To use it, point `--garbro-dir` at the trusted folder containing `GameRes.dll` and its plugins, or set `garbro_directory` in the image skill options. The toolkit does not bundle or download the DLLs. Use a fresh output folder for every operation.

Only GARbro requires the optional pythonnet package. Install it in your virtual environment with `python -m pip install pythonnet==3.0.5`. The Python branch requires no compiler. The public release ZIP comes from `cpp20`.

## Updating to 0.5.1

Project manifests stay at v2. Start with `project_manifest.py verify --manifest work/build.json` to see which stages need evidence. Verification leaves your project files untouched.

- The default `strict` policy checks [stage evidence](../skills/build-pc98-release/references/stage-checks.md) on completion and when reopening a project. To retain the previous project checks, set `project.evidence_policy` to `trust-ai` in an existing build manifest. For a new configuration, use `pc98_options.py init --preset trust-ai --out-dir work/options`.
- Independent review is now the default. If your project permits self-review, set `translation_options.require_independent_review` to `false` or add `--review self` when creating options. This choice is separate from the project evidence policy. Confirm whether the author allows adaptation before generating translations.
- Existing single-batch exports still use `import`. For [parallel work](../skills/translate-pc98-text/references/parallel-translation.md), export to a fresh folder and run `merge --check` before writing to the master.
- This branch ships only Python code. When switching from an accelerated installation, check the [installer](installation.md) preview for `remove_native` before applying the update. The published v0.5.1 ZIP comes from `cpp20`.

## Updating to 0.5.0

Keep your existing files and manifest formats. Read CSV views with the exact manifest
they were exported from. For local generation, full context remains the default.
Select scene or window deliberately. New logs and budget preflight are opt-in for
CLI workflows. Old native deployments require a new build manifest for the updated
commit, even though native API 2 is unchanged. See [the 0.5.0 walkthrough](workflows-0.5.md).

## Updating to 0.4.0

Use the same text and project manifests. Keep earlier automatic placement by omitting
`--anchors`. Explicit relocation uses the verified direct-target subset of the existing
interpreter specification. Rebuild generated adapters and re-run OP audits against
final consumers before publishing. Install the NE skill alongside the debugger for
Win16 loading. Only driver tests need Unicorn, pinned in requirements-dev.lock.

The optional native extension now has API 2. Rebuild it against the chosen branch
and interpreter. New kernels support relocation fields and changed byte runs.
Forced native mode requires the requested kernel. The Python branch ships no C++
component. See [production](production.md) for the new plans.

## Updating to 0.3.0

Reinstall from Git to update the shared runtime and remove legacy test files from managed skills. Run tests from the repository. Regenerate OP adapters once to switch from runtime source hashes to the public specification version and project evidence. Older absolute report paths remain readable. Regenerate reports before moving a project.

Readers should consume measured status fields and fingerprints. Static and audio reports, NE candidates, model runs, imports and source packages omit constant scope and review disclaimers. Record-specific scope and proof of review still belong to the text master and ledger. Comparison scripts return 0 for equality, 1 for differences and 2 for invalid inputs.

Derived reports and batches can be regenerated at their original paths. Keep manual edits in a separate working copy or project history. Repeating a matching local-model run reuses completed requests whose response hashes still match. Explicit CLI lists replace configured lists. Boolean overrides use the positive and negative forms listed by each tool.

## 0.1.0 to 0.2.0 run options

The maintenance refactor keeps the existing script paths, command arguments, skill names and v1/v2 readers. Implementations now live in the installed `pc98-runtime/pc98_toolkit` namespace. Update a managed skill selection through the installer so its shared runtime moves with the entry points; copying one facade alone is insufficient. Font source release tools include their options-runtime dependency closure.

Project validation rejects empty stage graphs, unknown workflow names and incomplete records. Create project configs with `pc98_options.py init`. `--config` provides default options and `context` paths, while explicit CLI flags override configured values. Shared skills inherit caller settings via `pc98_options.py inherit`.

## Contract-based execution

Start each task by asking about its key contract items, reusing decisions already confirmed in the session. Whole-game extraction remains the input contract for translation; current accepted handoffs are reusable. Translation remains faithful and reliable, and packaging requires passing static validation of current candidate inputs.

Quality review completion follows current text fingerprints, delivery coverage, findings and pending work. `translation_subagents` permits delegation; optional `require_two_pass`, `require_independent_review` and `require_full_read` settings default to false. Python data operations consume structurally valid in-memory inputs established by loaders or explicit validators; domain errors surface cleanly at the CLI boundary while unexpected implementation bugs raise full Python tracebacks. Localization `pack` completion requires a current OP static report alongside parser verification.

## Separated translation and localized adaptation

Before new translation, the project adapter separates prose and controls, retaining structural bytes/anchors for merging at build time. A legacy inline-token CSV is not proof of separation. Ask the developer whether localized adaptation is allowed; allow_localized_adaptation defaults to null, distinct from false and true. The setting is shared by text, translation and release options and carried by shared/gap handoffs.

Configured draft/polish waits for that choice; preview, preparation, export and read-only audit remain available. Direct local-model generation inherits a declared batch choice or accepts --allow-localized-adaptation / --no-allow-localized-adaptation. Old batches remain readable and fixed-ID imports keep their earlier checks. A developer choice changing an already-declared batch policy requires a new batch.

This update defines the policy and handoff. Generic CSV/local-model and OP interfaces still use fixed correspondence and source-control semantics. Projects that actually reorder/split/merge records or change controls implement their own mapping, builder, static validator and release integration. They must not invent a passing strict-format report or treat the new option as a check bypass.
