# End-to-end handoff contract

## Stages and minimum evidence

| Stage | Required evidence examples |
| --- | --- |
| `baseline` | original inventory, hashes, disk-capacity report |
| `unpack` | unpacked executable, layer log, OEP evidence |
| `engine_spec` | opcode/token specification, address evidence, event schema |
| `extract` | text CSV, controls, stream manifest, coverage report |
| `terminology` | reviewed terminology table and character bible |
| `translate` | completed first-pass CSV |
| `polish` | polished CSV and accuracy/punctuation report |
| `font` | recovered font specification, stable map, native adapter, coverage/collision report, local font hash |
| `pack` | rebuilt resources/archive/disk image and size report |
| `parser_verify` | no-edit identity and rebuilt parser/event comparison |
| `playtest` | scene regression matrix and observed results |
| `release` | final hashes, contents manifest, licenses, release notes |

Register artifacts by role, not only by filename. Recommended roles include `original_executable`, `original_disk`, `unpacked_executable`, `engine_spec`, `text_csv`, `controls`, `stream_manifest`, `terminology`, `translation_first`, `translation_final`, `font_format_spec`, `font_map`, `font_adapter`, `native_font_local`, `parser_report`, `event_trace_report`, `playtest_report`, `rebuilt_disk`, and `gpl_font_release`. Register a neutral WQY interchange only when that project deliberately builds one.

## Handoff rules

- Treat each registered SHA-256 as immutable. Register a new role/revision after a material change.
- Record the source artifact roles used to generate every derived artifact in its metadata.
- Store paths relative to the project manifest when possible.
- Do not mark a stage complete without at least one registered evidence role.
- Reopen a completed downstream stage when an upstream parser, translation, map, or font changes.
- Keep original files and locally mixed game assets outside public release directories.

## Commands

```powershell
python scripts/project_manifest.py init --manifest work/localization-project.json --name GAME
python scripts/project_manifest.py add-artifact --manifest work/localization-project.json `
  --role text_csv --path work/text.csv --source engine_spec
python scripts/project_manifest.py set-stage --manifest work/localization-project.json `
  --stage extract --status complete --evidence text_csv --evidence stream_manifest
python scripts/project_manifest.py verify --manifest work/localization-project.json
```

`verify` checks registered file hashes, dependency order, evidence roles, and schema version. It does not replace engine-specific parser, emulator, or licensing review.
