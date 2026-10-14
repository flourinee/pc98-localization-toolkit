# Prefix-tree text and image repacking

## Recover the bit contract

Record bit order, alignment points, internal/leaf tags, symbol widths, index units, decoded length units, window initialization, overlap semantics, and final padding. Parse to the declared decoded boundary and report the exact consumed input bits. Bound tree depth/nodes, references, lengths and output; reject malformed trees and truncated records explicitly.

For a text archive, a symbol can represent one or several output bytes. Decoded byte length, Unicode length, symbol count, compressed bit length and record offset are distinct. When new mapped glyphs introduce symbols, rebuild the symbol table/tree and every affected bit offset together.

Preserve original table ordering/tree and raw records for a no-edit round trip where possible. For edited or force-recompressed data, a deterministic valid stream is sufficient only if actual decoder limits and storage constraints hold. Verify decoded bytes/pixels exactly and retain growth accounting; weaker compression is not automatically acceptable.

## CINEMA HTEXT profile

The verified `HTEXT.TBL` contains a u16 symbol count, u16 symbols, an MSB-first recursive tree padded to a byte, u32 record count, and u32 bit offsets. Node tag 1 recurses left/right; tag 0 carries a 16-bit leaf index. A decoded record starts with an 11-bit byte length in `HTEXT.DAT`, then prefix-coded symbols without record byte alignment.

Observed engine bounds: at most 4096 symbols, 2047 decoded bytes per record, 16384 record offsets, and a table fitting 65535 bytes. These come from this decoder and are not Huffman defaults. Condition expressions share the archive with visible text and remain structural. Original symbols/tree allow byte-identical no-edit rebuilding; new Chinese codes can require a deterministic tree rebuild and complete decoder replay.

Evidence: `tools/cinema_dat_tool.py`, `tests/test_cinema_dat_tool.py`, and the HTEXT sections of `work/engine_spec.md`. The old ST pointer statement elsewhere in that specification was superseded; assess claims by consumer and revision.

## CINEMA GPH profile

Two pre-order trees share an MSB-first stream with no inter-tree/token alignment. Their leaf widths are 9 and 8 bits. First-tree symbols 0..15 emit a pixel; 16..511 represent lengths 3..498 (`symbol - 13`). Second-tree codes select a width-dependent distance, not a direct absolute window address:

```text
width <= 16: d = c + 1
width > 16 and (c & 8): d = (c // 16 + 1) * width + (c & 15) - 15
width > 16 otherwise: d = (c // 16) * width + (c & 15) + 1
```

The relevant branch uses bit 3, recovered from the carry after `shr ax,4`. The zero-initialized ring holds 0x2800 single-byte pixels. Backreferences copy incrementally and may overlap; consume until exactly width*height pixels, then permit at most seven zero fill bits.

The original optimized decoder mishandles two single-leaf distance trees. Mathematical format decoding yields black rectangles, while native execution overreads source and for one input emits 296 extra black pixels. Document exact input identities and overread/output bounds; do not generalize this to accepting all overflow. A new encoder can emit at least two leaves to avoid the native defect while preserving pixels.

Verification recorded in `outputs/cinema-images/validation-summary.json`: 1,134 original and 1,134 newly encoded images passed native visible-pixel checks; 14 no-edit archives stayed byte-identical. Force recompression grew total GPH size by about 5.87%, illustrating why capacity remains a separate check. This is historical project evidence, not a test rerun or disk-fit guarantee.

## Avoid paired-implementation false confidence

An encoder and decoder sharing one mistaken distance formula can round-trip perfectly. Compare against the original machine code, a separately derived decoder, or independently recorded native output. Include literal-only, repeated-pixel/self-overlap, narrow widths, distance extremes, ring wrap, single-symbol trees, malformed/truncated data and tail padding. Track both visible output and out-of-bounds access.

No-edit identity, decoded semantic equivalence, native compatibility, and storage fit are four separate outcomes; report each that was actually checked.
