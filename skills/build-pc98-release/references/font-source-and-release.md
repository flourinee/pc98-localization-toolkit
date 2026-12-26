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

After allocation, audit both directions: Unicode uniqueness and byte-code uniqueness. Then run the actual script parser against all encoded translations. `--reserve` protects donor glyph slots; it does not replace the interpreter-level collision audit.

Do not carry a required-character list, code allocation, protected-slot set, or font geometry from one game into another. They are project artifacts, not properties of PC-98 or WenQuanYi.

## Rendering

The common renderer supports one class of uncompressed 1bpp PC-98 bitmap layouts. Use it only when the recovered target format matches. Otherwise reuse mapping and mask generation but implement a target adapter for the actual bpp, bit order, row/plane order, glyph order, headers, compression, and checksums.

`native-mask` copies a strict binary strike with its original bearing. Do not threshold, resize, or crop the source mask when pixel fidelity is required. Placement on a larger glyph/name canvas is a separate, explicit profile operation; do not confuse canvas centering with changing the source bearing or with the caller's screen origin. Verify each output glyph against the same source font, size, index, and offsets used to render it. See [native-names-and-emulator-fonts.md](../../build-pc98-fonts/references/native-names-and-emulator-fonts.md) for composed names and target-loader validation.

Do not use `--clear-unused` unless every cleared native Japanese slot is proven unreachable.

## Separate local and distributable outputs

### Local mixed font

A font image made by injecting Chinese glyphs into a user-owned original game bitmap retains original game pixels. Keep it local unless the rights for the entire mixed file are established. The same caution applies to `FONT.SEL`, executable patches, disk images, scripts, and archives.

### GPL source/font release

The bundled packager creates a minimal release containing only:

- GPL and font-exception texts;
- NOTICE, authors, and upstream conversion documentation;
- TTF and corresponding PCF source font artifacts;
- reusable common source, layout profile, and packager source;
- reproducible hashes and build instructions.

It deliberately excludes `.BMP`, `.SEL`, `.EXE`, `.COM`, `.MES`, disk images, and translated game data. If a future release adds a pure WenQuanYi-derived glyph component, include its exact format, build source, input map/character list, hashes, and modification notice; keep any original game pixels out of that component.

`build_wqy_interchange.py` emits an optional neutral WQY-derived 1bpp interchange for the supplied map. A project adapter converts it into the target container. Its manifest records explicit dimensions, stride, ordering, Unicode/code assignments, per-glyph hashes, map/font hashes, renderer parameters, and license expression. Convert it through a game-specific `FontContainerAdapter` and prove native encode/decode and container round trips.

## Release checklist

- license texts and font exception are present verbatim;
- authors, provenance, upstream notes, and modification notice are present;
- corresponding build source and configuration are included;
- source font hashes match the audited inputs;
- no original game file or pixel template is included;
- no additional restriction such as “noncommercial only” is imposed on GPL material;
- `SHA256SUMS` covers every release file except itself;
- two clean builds create byte-identical ZIP archives;
- local mixed outputs are stored outside the public release directory.

When a project chooses to distribute a neutral interchange, build it twice and compare the `.bin`, manifest, and atlas hashes. Do not include a project-specific character set in the generic skill release. Pin the tested Pillow version while retaining the source font and PCF provenance.

Run:

```powershell
python scripts/package_gpl_release.py verify
python scripts/package_gpl_release.py package --out pc98-wqy-common-gpl.zip
```
