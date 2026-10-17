# Project manifest v2

init/add-artifact/set-stage/verify retain their flag meanings. init adds --workflow localization|music|images|font|disk and optional --stages-file (stage -> dependency-list JSON). Localization retains the previous twelve-stage order. Asset tasks can run independently.

Artifacts keep path,bytes,sha256,sources and snapshot source_hashes. Stages carry depends_on,status,evidence,input_hashes. Completion captures evidence, upstream evidence and transitive artifact sources. Cycles and unknown dependencies fail. Changed registered roles keep old entries in artifact_history.

Changed inputs invalidate affected completed downstream stages, retaining their evidence and a reason. Unrelated results remain complete. verify is read-only: ok means consistent, ready additionally requires all stages complete. Use --require-complete for delivery. These flags do not prove native execution, bilingual review or rights.

```powershell
python scripts/project_manifest.py init --manifest work/project.json --name GAME --workflow localization
python scripts/project_manifest.py add-artifact --manifest work/project.json --role original_executable --path original/GAME.EXE
python scripts/project_manifest.py set-stage --manifest work/project.json --stage baseline --status complete --evidence original_executable
python scripts/project_manifest.py verify --manifest work/project.json
python scripts/project_manifest.py migrate --manifest old/project.json --out work/project.v2.json
```

v1 stays readable/verifiable. Modification requires explicit migration to a new file after legacy hashes and dependencies pass. Completed v1 stages lack historical input snapshots: migration preserves evidence and legacy_status, marks them stale and explains reconciliation. Reattach current, hash-bound reports in dependency order; do not invent old snapshots or rerun unaffected gameplay automatically.

Existing [handoff roles](handoff-contract.md) and [resume/release discipline](resume-and-release.md) still apply. Music/image roles are explicit project artifacts with sources and evidence. Storage claims require the actual deliverable.

## Configured run selection

With --config, init records the seven high-level run options in project.run_options. build_both_emulator_fonts adds font_np2 and font_dosbox_x between neutral font construction and downstream validation/packing. build_music adds music_rebuild/audio_verify; extract_cg adds cg_extract/cg_verify. These are required evidence stages for project-provided adapters, not built-in game builders. A music workflow requires build_music=true.

skip_second_pass_and_review omits polish/review. Otherwise configured localization includes both stages; translation_subagents selects actors without manufacturing review evidence. allow_runtime_checks=false omits playtest/native_verify while retaining parser, image, font and audio static checks. Omitted stages are recorded in project.omitted_checks and the read-only verify result. ready and --require-complete concern the selected stages only.

Custom graphs preserve unknown stages and named dependency relationships; operators must classify unknown stages before executing them under a runtime restriction. Feature additions require the relevant baseline, font and release anchors. Existing manifests are not silently rewritten when a config changes. Direct CLI/API calls without config retain the earlier default graphs.

The disk workflow selects baseline → disk_extract → disk_pack → disk_verify → release. build_hdi_image adds hdi_template, hdi_build and hdi_verify to the selected workflow. hdi_build waits for available static resource checks; playtest, when enabled, waits for hdi_verify and must use the final image hash. The target HDI template and its selected volume are project inputs, not an embedded DOS distribution.
