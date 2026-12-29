# Extractor and packer contract

## Text and control separation

The extractor supplies a prose-only translation view and a lossless structural view before translation starts. Identify controls using the recovered engine grammar, including inline opcodes, escapes, line/page/timing operations and variable bindings. Preserve control IDs, bytes, operands, source positions, ordering and attachment points. Rendered effects may accompany prose as read-only context. Literal printable punctuation remains prose; punctuation emitted by a control remains structural.

Translate only the separated prose. A legacy row containing protected inline tokens is source/interchange data, not an already-separated translation unit. The project adapter first derives pure text spans and their anchors; ordinary CSV export does not prove this separation. Do not globally strip punctuation, braces or control-like byte values.

At build time, the adapter encodes the translated prose and merges controls using the original anchors or the explicitly selected adaptation mapping. It repairs pointers, lengths and containers, then statically checks the final consumer stream. No-edit reconstruction remains byte-identical when no adaptation plan is applied.

The developer decides [whether localized adaptation is allowed](../../translate-pc98-text/references/translation-contract.md#localized-adaptation) before translation. The generic interfaces below retain fixed source IDs and control structure. A project that actually changes correspondence or controls supplies its own mapping, rebuilder and matching acceptance integration; this option does not weaken the generic checks.

## CSV schema

Use UTF-8 with a header. The default full view retains the following fields; the optional [five-column view](minimal-csv.md) moves immutable identity into its sidecar and master:

| Column | Meaning |
| --- | --- |
| `id` | stable identifier such as `FILE.MES:0x0123` |
| `file` | safe relative source path |
| `offset` | original byte offset, decimal or `0x...` |
| `length` | original byte length |
| `raw_hex` | original bytes as contiguous hexadecimal pairs, two digits per byte |
| `codec` | original decoder or literal-region kind |
| `original_text` | decoded source including visible punctuation |
| `translation_draft` | first-pass translation |
| `translation_second` | actual second-pass translation; empty if not performed |
| `translation_final` | selected build text; review approval requires separate current evidence |
| `speaker` / `scene` | contextual metadata when recoverable |
| `notes` | ambiguity, macro adjacency, size, or QA notes |

Keep control instructions structurally separate from prose. If a legacy CSV retains protected inline tokens, preserve that archival representation but derive a separated translation view before producing new translations. If a control emits punctuation, record its visible effect in contextual metadata and keep its bytes in the control manifest. Intentional additions require an explicit per-row plan and replay, not an unrestricted escape hatch.

## Control schema

Each control record should include `file`, `offset`, `length`, `raw_hex`, `name`, parameter values, category, visible output, and side effects. Keep unknown records verbatim.

The stream manifest preserves record order:

```json
{
  "file": "SCENE.MES",
  "sha256": "...",
  "records": [
    {"kind": "text", "id": "SCENE.MES:0x10"},
    {"kind": "control", "offset": 24, "raw_hex": "21"}
  ]
}
```

## Extractor skeleton

```python
cursor = 0
while cursor < len(data):
    token = decode_next_token(data, cursor, state)  # engine precedence
    assert token.length > 0
    records.append(token.with_raw(data[cursor:cursor + token.length]))
    cursor += token.length
assert cursor == len(data)
```

Use a canonical parser revision for extraction and routine rebuilt-file validation to avoid rule drift. Also validate important semantics against the original consumer or an independently derived implementation: an extractor and packer sharing the same mistaken rule can still round-trip perfectly.

For the unchanged-control path, implement engine-specific logic by subclassing `scripts/engine_adapter.py`. Keep tokenization, text encoding, structural fixups, and rebuilt validation behind one adapter revision. Store that revision in the stream manifest and end-to-end project manifest.

## Packer skeleton

```python
verify_source_hash_and_every_csv_span()
for record in manifest.records:
    if record.kind == "text" and translation_is_nonempty(record.id):
        encoded = encode_with_stable_map(translation)
        assert intended_text_tokenization(encoded)
        output.extend(encoded)
    else:
        output.extend(record.raw)
fix_lengths_offsets_pointers_checksums(output)
compress_and_rebuild_container(output)
reparse_and_compare_control_sequence(output)
enforce_capacity(output)
```

Blank translation cells mean "preserve original raw bytes", not "encode `original_text` again". This property enables a truly byte-identical no-edit round trip.

## Code-value collision model

Audit at four levels:

1. **Map uniqueness:** no two Unicode characters map to the same engine bytes.
2. **Reserved-code exclusion:** mapped bytes must not equal or begin with an opcode, macro, expression, terminator, or escape recognized at a text boundary.
3. **Encoded-stream parsing:** pass each encoded translation through the real interpreter tokenizer. Confirm every intended glyph is consumed as one text unit and no control record appears.
4. **Whole-file parsing:** rebuild and compare the complete ordered control sequence. This catches boundary changes between text and neighboring control bytes.

Use [audit_ops.py](op-static-audit.md) on actual final consumer streams. Reserved-byte scanning alone is only candidate screening; an empty reserved set cannot establish safety. Controls must match source identities, OP variants, operands, order and semantic targets; unknown records stay byte-identical. Declared structural relocations require their own exact validator. Runtime/review switches never disable these checks.

A byte pair that is a legal Shift-JIS/JIS slot can still be unsafe if the game interpreter tests its first byte as a command before testing the text lead-byte range.

## Punctuation and macros

Extract visible punctuation from literal text. For control-emitted punctuation, preserve the control record and expose its rendered mark in context. Never delete all punctuation controls globally: some also move the cursor, wait, branch, or advance animation. Replace one only after reproducing every side effect and testing the affected scene.

## Verification gates

- source hashes and CSV `raw_hex` agree;
- parser covers every input byte;
- no unknown token changed;
- no-edit output is byte-identical;
- map is stable and collision-free;
- encoded translations reparse as intended text;
- ordered control semantics are unchanged; only declared and validated structural relocations are allowed, with the same semantic targets and all other parameters preserved;
- critical timed/animated scenes pass emulator tests;
- final files and archives fit established engine/storage limits; a disk-image capacity claim requires the actual image and filesystem checks;
- release report records hashes, sizes, tool revision, map revision, and test results.

For disk images, check both summed file growth and the actual rebuilt filesystem allocation/geometry. Per-file `not-larger` checks do not prove that an archive index, compression block, or floppy image still fits.

Run `../build-pc98-release/scripts/audit_capacity.py` before image construction, then verify free clusters and geometry in the actual rebuilt/mounted disk image. Supply fixed overhead for filesystem/archive headers when known.

## `pc98_text_tool.py` examples

```powershell
python scripts/pc98_text_tool.py validate --csv work/text.csv --source-root original

python scripts/pc98_text_tool.py audit --csv work/text.csv `
  --field translation_final --map work/font_map.json `
  --reserved-hex 21 --reserved-hex 00

# Rebuild through the project EngineAdapter after the audits above.
```

Standalone span packing has been retired. Reuse validation and encoding inside a verified project adapter; declare and independently validate structural fixups.

## Adapter/export example

```powershell
python scripts/engine_adapter.py self-test
python scripts/export_stream_records.py --input work/parser-records.json `
  --text-csv work/text.csv --controls work/controls.json `
  --manifest work/stream_manifest.json --source-root original
```

The v2 master and CSV migration/import rules are in [manifest-v2.md](manifest-v2.md). The older CSV/control examples above are derived views, not independent master data.
