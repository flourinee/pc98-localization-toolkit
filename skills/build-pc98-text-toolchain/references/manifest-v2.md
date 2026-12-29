# Text manifest v2

pc98-text-manifest-v2 is the sole master, with adapter_id and a nonempty files array. Each file has safe relative file, original size/sha256 and ordered records. Each record retains a globally unique id, kind, original byte offset/length/raw_hex and adapter metadata. Raw records must reconstruct the source hash exactly. Bit-addressed consumers retain their bit units/bases in metadata; never relabel them as byte coverage.

The master, file and record objects reject unknown fields. The optional master string `adapter_version` and per-file object `consumer` participate in source identity. Keep project-specific details inside `context`, `consumer` or record `metadata`.

Master validity establishes the consistency of the supplied records, not complete discovery of game text. Before any translation, satisfy the [full-extraction gate](full-extraction-gate.md): reconcile every game source, native UI and image-text record, and close all potentially textual unknowns. Keep every translation activity blocked until this evidence is current. Bind extraction evidence to immutable source records, source hashes and adapter revision, excluding editable translation fields.

Text additionally contains original_text, translation_draft, translation_second, translation_final, notes and scope. translation_second is optional in old masters and remains empty until an actual second pass. Scopes: editable, structural, resource_key, empty, out_of_scope. Exclusions require scope_reason; empty cannot hide nonempty source. Retain codec, speaker, scene, byte_limit and consumer evidence. Locked records cannot be edited through a CSV view.

## Commands

```powershell
python scripts/text_manifest.py create --input parser-records.json --source-root original --out work/text-manifest.json
python scripts/text_manifest.py export --manifest work/text-manifest.json --csv work/text.csv --controls work/controls.json
python scripts/text_manifest.py import --manifest work/text-manifest.json --csv work/text.csv --out work/text-manifest.next.json
python scripts/text_manifest.py verify --manifest work/text-manifest.next.json --source-root original
python scripts/text_manifest.py migrate --manifest old/stream_manifest.json --csv old/text.csv --controls old/controls.json --source-root original --out work/text-manifest.json
```

Migration requires all three v1 inputs and original bytes. Explicit --first-field translation_first --final-field translation_polished maps those legacy columns only when appropriate. Missing/extra/duplicate identities, mismatched control records and source bytes stop migration. Original inputs remain unchanged.

CSV imports require the complete exported text ID set, frozen columns and source/translation fingerprints. Only draft, second, final and notes are editable in a full view. Import to the same master performs a last hash check and atomic replacement. When enable_project_vcs is selected or the nearest .pc98-vcs.json enables VCS, no .bak is created: checkpoint the explicit files before and after changes in Git/SVN. The legacy backup behavior remains only outside enabled projects; a separate output must be new. Blank translation retains original raw bytes in adapter rebuilding.

export_stream_records.py retains its flag names but creates the v2 master and derived views; supply --source-root. pc98_text_tool.py exposes validate/audit only; pack-spans is retired.

## Overrides and context

Override files are arrays or {"overrides":[...]}. Entries require id, translation_final, source_sha256 of exact original_text UTF-8, and expected_translation_sha256 of the current effective text UTF-8. Supply repeated --overrides in explicit precedence order. Duplicate/unknown IDs and stale hashes fail. Empty final means original. Sources are recorded, never chosen by folder date.

context.edges contains from_id, to_id, condition, confirmed. Only boolean confirmed:true supplies execution context; confirmed targets must exist. Preserve consumer/object/speaker evidence; adjacent IDs do not establish execution order.

## Structural fixups

Implement EngineAdapter.references(data) with Reference(record_id,field,target_id,target_part,unit,base). Resolve actual encoded addresses to stable semantic targets, including aliases and indexed consumers.

StructuralFixup(record_id,before,after,reason) must match changed non-text raw bytes and stable metadata.id. Override validate_fixup to prove exact address/length/checksum changes from the original and rebuilt inputs. The base validator rejects structural changes. Unused/duplicate declarations, changed kind/order, unknown-byte edits and changed reference targets fail. A declaration is not validation; no-edit identity remains mandatory.

The structural schema is [text-manifest.schema.json](../assets/text-manifest.schema.json); the Python validator additionally proves raw coverage, hashes and identity invariants.

Select --csv-layout minimal for exactly five fields with a mandatory identity sidecar; see [minimal-csv.md](minimal-csv.md). Full views retain explicit original text and metadata, and safe legacy full views remain importable without inventing a second pass. Final bytes still require [OP static acceptance](op-static-audit.md).
