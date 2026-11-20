# Font build and GPL release guide

## Bundled provenance

The skill carries:

- `WenQuanYi Bitmap Song 15px.ttf`;
- its corresponding `wenquanyi_11pt.pcf`;
- WenQuanYi authors and upstream conversion notes;
- GNU GPL version 2 text;
- `Font-exception-2.0.txt`;
- a generic source/modification NOTICE with no game-specific character set;
- reusable `common` Python source and the PC-98 layout profile.

Keep these files together. Do not replace the upstream copyright statement with a project-only notice.

Expected source hashes:

```text
F6CEE919184896FBCB2DD9CA3F9EC51E697665C56215D13941D5837C4C12C42D  WenQuanYi Bitmap Song 15px.ttf
B06542A4A5E75E64FF7D1E2A4335F47F75761BBA4D3EDFAA9369DFE2E4FDEF4B  wenquanyi_11pt.pcf
```

## Stable mapping

Create a required-character set from final encoded content. Extend an existing map rather than rebuilding it from sort order. Reserve:

- original Japanese codes still present in active scripts;
- engine opcode bytes and multi-byte prefixes;
- macro and expression bytes;
- terminators and escape prefixes;
- hard-coded glyph slots used by names, HUD, digits, or system UI.

Font-map encoding and decoding accept ASCII and Shift-JIS-compatible fallback codecs (including CP932). A native fallback character whose bytes belong to a reassigned slot needs its own mapping.

After allocation, audit both directions: Unicode uniqueness and byte-code uniqueness. Then run the actual script parser against all encoded translations. `--reserve` protects donor glyph slots; it does not replace the interpreter-level collision audit.

Do not carry a required-character list, code allocation, protected-slot set, or font geometry from one game into another. They are project artifacts, not properties of PC-98 or WenQuanYi.

## Rendering

The common renderer supports one class of uncompressed 1bpp PC-98 bitmap layouts. Use it only when the recovered target format matches. Otherwise reuse mapping and mask generation but implement a target adapter for the actual bpp, bit order, row/plane order, glyph order, headers, compression, and checksums.

`native-mask` copies a strict binary strike with its original bearing. Do not threshold, resize, or crop the source mask when pixel fidelity is required. Placement on a larger glyph/name canvas is a separate, explicit profile operation; do not confuse canvas centering with changing the source bearing or with the caller's screen origin. Verify each output glyph against the same source font, size, index, and offsets used to render it. See [native-names-and-emulator-fonts.md](native-names-and-emulator-fonts.md) for composed names and target-loader validation.

Do not use `--clear-unused` unless every cleared native Japanese slot is proven unreachable.


Distribution belongs to [source release](../../build-pc98-release/references/font-source-and-release.md).
