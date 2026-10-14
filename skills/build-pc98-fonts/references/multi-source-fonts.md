# Effective text and multi-source fonts

Retain the [native font rules](font-build.md) and [name/emulator evidence](native-names-and-emulator-fonts.md). Common mapping primitives and stable map format are unchanged.

## Collect and build

```powershell
python scripts/collect_effective_chars.py --manifest work/text-manifest.json --overrides work/locked-overrides.json --extras work/ui-font-text.json --out work/required-chars.json
python scripts/build_font_interchange.py wqy-profile --out work/font-sources.json
python scripts/build_font_interchange.py build --profile work/font-sources.json --map work/font-map.json --out-dir work/glyphs
```

Overrides follow the text contract. Extras: pc98-font-extra-text-v1 with texts entries {id,kind,text,text_sha256}; kind is ui/name/credits/branch and the hash covers exact text UTF-8. Explicit inputs prevent collecting arbitrary internal project strings.

Collection remains pc98_required_chars_v1-compatible, with input hashes, effective IDs, extra IDs and active_originals. Untranslated original raw codes are listed for protected-slot auditing and are not silently reallocated. Coverage is limited to supplied sources. Build-map still extends the current map using the recovered layout and reserved codes; parser collisions remain a text-module check.

## Source profiles

pc98-font-sources-v1 contains sources, default_source and optional glyph_sources (Unicode scalar -> source ID). Sources require id,path,sha256,font_size,license; optional font_index,render_mode,threshold,x_offset,y_offset; license_files/source_files contain hash-bound path/sha256 items. Paths may be profile-relative or absolute. IDs use letters,digits,hyphen,underscore.

Selection is explicit; unknown overrides and missing cmap glyphs fail. Default native-mask preserves strict source pixels and bearing. Existing explicit native/fit modes remain recorded transformations and cannot claim strict native copying.

The WQY preset retains verified TTF/PCF and license hashes. Its font_size 18 is the existing FreeType setting for that converted strike, not a universal pixel size. Additional TTF/OTF/TTC sources need proven native sizes.

Output: glyphs.bin, glyphs.json, atlas.png. pc98-glyph-interchange-v2 records row-major/MSB-first/1=ink, row padding, per-glyph offset/hash/source/size/bearing/advance/license, rendering parameters and map/profile hashes. Convert through FontContainerAdapter for target planes, ordering, headers and protected cells. Existing build_wqy_interchange.py keeps its WQY v1 interface.

The shared canvas composes names/phrases; preserve caller geometry, contiguous display-only codes and custom-name rendering fallback. Additional input-picker development is retired.

New builder requirements: Pillow 12.2.0 and fonttools 4.67.0. Distribution additionally requires established license files and notices; use the release module.
