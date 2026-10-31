# End-to-end handoff contract

## Stages and minimum evidence

| Stage | Required evidence examples |
| --- | --- |
| `baseline` | original inventory, hashes, disk-capacity report |
| `unpack` | unpacked executable, layer log, OEP evidence |
| `engine_spec` | opcode/token specification, address evidence, event schema |
| `extract` | complete source inventory, frozen full original-text manifest/index, controls, stream manifest, current extraction coverage report with no unresolved text sources |
| `terminology` | reviewed terminology table and character bible |
| `translate` | completed first-pass CSV |
| `polish` | polished CSV and accuracy/punctuation report |
| `font` | recovered font specification, stable map, native adapter, coverage/collision report, local font hash |
| `font_embedded` | game-owned resource/index, source/map metadata, deployment profile with provider/buffer/memory contracts, project adapter, static coverage/integrity reports, and a hash-bound loader/provider patch if needed |
| `pack` | rebuilt resources/archive/disk image and size report |
| `parser_verify` | current op_static_report for every registered final consumer stream, no-edit identity, text/OP boundary and source-control comparison |
| `playtest` | scene regression matrix and observed results |
| `release` | final hashes, contents manifest, licenses, release notes |

Register artifacts by role, not only by filename. Recommended roles include `original_executable`, `original_disk`, `unpacked_executable`, `engine_spec`, `text_manifest`, `op_static_report`, `rebuilt_stream:<name>`, `text_csv`, `controls`, `stream_manifest`, `terminology`, `translation_first`, `translation_second`, `translation_final`, `font_format_spec`, `font_map`, `font_adapter`, `native_font_local`, `parser_report`, `event_trace_report`, `playtest_report`, `rebuilt_disk`, and `gpl_font_release`. Register a neutral WQY interchange only when that project deliberately builds one.

## Handoff rules

- Before full original-text extraction is verified, mark every translation activity blocked with reason full-source-extraction-incomplete, including terminology decisions, draft/polish/review, model/subagent work, gap handoff and translation writeback. Follow the [full-extraction gate](../../build-pc98-text-toolchain/references/full-extraction-gate.md); a partial CSV or no-edit roundtrip is insufficient.
- Register source_inventory, source_text_manifest and extraction_coverage separately from mutable translation artifacts. Extraction evidence follows original-source identity and adapter changes; ordinary translation edits alone do not reopen extraction. New or unresolved original text reblocks all translation activities.

- Treat each registered SHA-256 as immutable. Register a new role/revision after a material change.
- Record the source artifact roles used to generate every derived artifact in its metadata.
- Store paths relative to the project manifest when possible.
- Do not mark a stage complete without at least one registered evidence role. Localization additionally requires current OP evidence and all covered streams, regardless of runtime/review switches; see [OP acceptance](../../build-pc98-text-toolchain/references/op-static-audit.md).
- Reopen a completed downstream stage when an upstream parser, translation, map, or font changes.
- For embedded fonts, register actual resources, adapter/patch and reports with source dependencies. Packing evidence must show that the final archive/image contains what the loader opens. Keep static correctness, observed rendering and independence from customized emulator fonts separate; the latter requires an effective changed-font comparison within the declared coverage.
- Keep original files and locally mixed game assets outside public release directories.

## Commands

```powershell
python scripts/project_manifest.py init --manifest work/localization-project.json --name GAME
python scripts/project_manifest.py add-artifact --manifest work/localization-project.json `
  --role text_csv --path work/text.csv --source engine_spec
python scripts/project_manifest.py set-stage --manifest work/localization-project.json `
  --stage translate --status blocked
python scripts/project_manifest.py add-artifact --manifest work/localization-project.json `
  --role source_inventory --path work/source-inventory.json
python scripts/project_manifest.py add-artifact --manifest work/localization-project.json `
  --role source_text_manifest --path work/source-text-manifest.json --source source_inventory --source engine_spec
python scripts/project_manifest.py add-artifact --manifest work/localization-project.json `
  --role extraction_coverage --path work/extraction-coverage.json --source source_inventory --source source_text_manifest
python scripts/project_manifest.py set-stage --manifest work/localization-project.json `
  --stage extract --status complete --evidence source_inventory --evidence source_text_manifest --evidence extraction_coverage --evidence stream_manifest
python scripts/project_manifest.py verify --manifest work/localization-project.json
```

Run the extract completion command only after inspecting and satisfying the full-extraction evidence. Then release only the tasks blocked by this prerequisite, retaining other blockers. `verify` checks registered file hashes, dependency order, evidence roles, and schema version. It does not discover omitted game text or replace engine-specific parser, emulator, or licensing review.
