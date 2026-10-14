# Project manifest v2

init/add-artifact/set-stage/verify retain their flag meanings. init adds --workflow localization|music|images|font and optional --stages-file (stage -> dependency-list JSON). Localization retains the previous twelve-stage order. Asset tasks can run independently.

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
