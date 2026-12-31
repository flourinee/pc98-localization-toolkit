# Project manifest v2

init/add-artifact/set-stage/verify retain their flag meanings. init adds --workflow localization|music|images|font|disk and optional --stages-file (stage -> dependency-list JSON). Unconfigured localization retains the previous twelve-stage order; configured localization includes the review and translation-gap stages described below. Asset tasks can run independently.

Artifacts keep path,bytes,sha256,sources and snapshot source_hashes. Stages carry depends_on,status,evidence,input_hashes. Completion captures evidence, upstream evidence and transitive artifact sources. Cycles and unknown dependencies fail. Changed registered roles keep old entries in artifact_history.

Changed inputs invalidate affected completed downstream stages, retaining their evidence and a reason. Unrelated results remain complete. verify is read-only: ok means consistent, ready additionally requires all stages complete. Use --require-complete for delivery. Localization readiness additionally requires current OP evidence even for a custom graph. These flags do not prove native execution, bilingual review or rights.

Both add-artifact and set-stage check the original manifest revision when publishing. If another writer has updated it, the command leaves that revision intact. Review the latest state and reapply the intended change. When OP evidence expires, verification also marks dependent completed and in-progress stages stale, including custom stages.

```powershell
python scripts/project_manifest.py init --manifest work/project.json --name GAME --workflow localization
python scripts/project_manifest.py add-artifact --manifest work/project.json --role original_executable --path original/GAME.EXE
python scripts/project_manifest.py set-stage --manifest work/project.json --stage baseline --status complete --evidence original_executable
python scripts/project_manifest.py verify --manifest work/project.json
python scripts/project_manifest.py migrate --manifest old/project.json --out work/project.v2.json
```

v1 stays readable/verifiable. Modification requires explicit migration to a new file after legacy hashes and dependencies pass. Completed v1 stages lack historical input snapshots: migration preserves evidence and legacy_status, marks them stale and explains reconciliation. Reattach current, hash-bound reports in dependency order; do not invent old snapshots or rerun unaffected gameplay automatically.

Existing [handoff roles](handoff-contract.md) and [resume/release discipline](resume-and-release.md) still apply. Music/image roles are explicit project artifacts with sources and evidence. Storage claims require the actual deliverable.

## What counts as evidence

See [stage checks](stage-checks.md) for the required roles and examples. New and existing v2 projects default to strict checking. Select `--evidence-policy trust-ai` at initialization to retain the previous checks only. The choice is saved with the project. Reopening a project runs its saved policy. The legacy v1 reader retains its old behavior.

## Configured run selection

The skill workflow requires full original-text extraction before any translation activity. Initialize or reconcile terminology/translate/polish/review and related custom tasks as blocked until source_inventory, source_text_manifest and extraction_coverage establish complete, current coverage. Reblock on new or stale source evidence; do not invalidate extraction merely because a translation column changed. This is a fixed prerequisite even when review/runtime checks are omitted. See the [full-extraction gate](../../build-pc98-text-toolchain/references/full-extraction-gate.md). Strict verification checks inventory coverage and no-edit results. The operator must still identify sources missing from the inventory.

With --config, init records the selected run options in project.run_options. font_deployment defaults to emulator; build_both_emulator_fonts then adds font_np2 and font_dosbox_x between neutral font construction and downstream validation/packing. font_deployment=embedded instead adds font_embedded after font, and downstream font consumers depend on that stage. It requires build_both_emulator_fonts=false. Workflows without a font stage do not gain one just because a deployment mode is selected. build_music adds music_rebuild/audio_verify; extract_cg adds cg_extract/cg_verify. These are required evidence stages for project-provided adapters, not built-in game builders. A music workflow requires build_music=true.

font_embedded evidence includes the game resource/index, source and mapping metadata, the project adapter and static coverage/integrity reports; register a hash-bound loader/provider patch when one is needed. Existing software-font support may need only resource adaptation. Runtime checks remain controlled separately by allow_runtime_checks; completing the selected static stages is not proof of emulator independence or gameplay. Custom graphs using font_embedded must select embedded mode and make it depend on font; emulator font stages in that graph conflict with embedded mode. See the [embedded font workflow](../../build-pc98-fonts/references/embedded-fonts.md).

Preparation stages such as glyph coverage or index generation may also feed font_embedded. Their transitive dependencies on neutral font data remain intact; only subsequent consumers are redirected through deployment. Raw API calls declaring font_embedded must also explicitly select embedded mode. Register the actual deployment profile, resource, adapter/patch and reports as source-linked artifacts; the config's profile hash alone does not hash files referenced inside it. A changed resource/patch invalidates dependent packaging and font evidence while unrelated branches remain reusable. Switching an existing project's deployment requires explicit plan/evidence reconciliation, never a read-only verify rewrite.

The current configured workflow uses translate → review with require_two_pass=false: one translation meets all four requirements, then proofreading verifies them and necessary corrections. The legacy polish stage is included only when the user separately requests an extra translation through require_two_pass=true. Explicit skip_second_pass_and_review=true omits polish/review without waiving the translator's quality goals; translation_subagents selects actors without manufacturing review evidence. allow_runtime_checks=false omits playtest/native_verify while retaining parser, image, font and audio static checks. Omitted stages are recorded in project.omitted_checks and the read-only verify result. ready and --require-complete concern the selected stages only.

Configured built-in localization inserts translation_gaps between review and font, or between translate and font when review is skipped. Attach the current gap scan report with the text master and ordered overrides registered as its sources. Missing finals must be translated or excluded with an evidenced scope reason before completing the stage; same-as-source/kana suspects need contextual decisions, not automatic replacement. Strict verification reruns the gap scan and compares the results and suspect decisions.

init also records resolved backend/model/gap parameters in project.translation_options. The project options index's translation_options group overrides matching values in both build-pc98-release and translate-pc98-text; use that shared group to avoid diverging model settings. A build-only configuration must pass its resolved choices to the translation module. These are selected settings, not proof that a local model was called or review occurred. See [configuration and exchange usage](../../translate-pc98-text/references/gap-exchange-and-local-model.md).

After an accepted gap import, register the new text_manifest hash and refresh the dependent scan/review reports. Their changed inputs invalidate affected font, packing and release evidence; unrelated audio/image evidence remains reusable when its declared sources are unchanged. verify stays read-only. Existing manifests and custom graphs require explicit reconciliation when adding the gap stage.

Custom graphs preserve unknown stages and named dependency relationships; operators must classify unknown stages before executing them under a runtime restriction. Feature additions require the relevant baseline, font and release anchors. Existing manifests are not silently rewritten when a config changes. Direct CLI/API calls without config retain the earlier default graphs.

The disk workflow selects baseline → disk_extract → disk_pack → disk_verify → release. build_hdi_image adds hdi_template, hdi_build and hdi_verify to the selected workflow. hdi_build waits for available static resource checks; playtest, when enabled, waits for hdi_verify and must use the final image hash. The target HDI template and its selected volume are project inputs, not an embedded DOS distribution.

## Mandatory OP evidence and project history

For localization, register `text_manifest`, `op_static_report` and every covered rebuilt consumer stream. The project checks the [OP acceptance report](../../build-pc98-text-toolchain/references/op-static-audit.md) before marking `pack`, `parser_verify`, `op_verify` or `release` complete. Custom localization graphs also require current OP evidence for readiness. Link outer containers to their decoded streams through project-specific decoder and readback evidence.

v1 migration preserves historical stages as stale when new OP evidence is absent, while still rejecting old integrity errors. Reattach current evidence before completing stages; do not relabel historical tests.

With enable_project_vcs=true, init uses --project-root (default: the manifest directory) and project_vcs_backend=auto|git|svn to reuse or create project history. It records actual availability in project.version_control and .pc98-vcs.json; it does not commit all project files. Checkpoint explicit files before and after updates and make no old-file backups. Existing projects may use project_vcs.py init. verify remains read-only. See [Git/SVN usage](project-version-control.md).

translation_options.text_csv_layout selects full or minimal exchange for text and gap exports. The master retains submitted, legacy extra-translation and accepted-final fields. The current workflow does not populate the legacy field; preserve historical values. A populated column is not review evidence. See [five-column usage](../../build-pc98-text-toolchain/references/minimal-csv.md).
