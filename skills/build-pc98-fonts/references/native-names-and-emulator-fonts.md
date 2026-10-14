# Native name canvases and emulator font adapters

## Preserve pixels and separate rendering roles

For a narrow name box, recover the whole canvas, glyph advance, bearing, renderer bolding, and caller origin. Unicode character count is insufficient. Prefer a suitable native bitmap strike over scaling an existing glyph when pixel fidelity is required. Compose the complete name on its target canvas, then slice into the engine's native cells; keep stroke pixels/bearings intact and reject overflow instead of silently cropping.

An atlas origin or centered name canvas is separate from the calling object's screen origin. Follow constructor -> vtable -> draw call -> image coordinates. Test every distinct caller, not only a shared wrapper. In CINEMA, catalog portraits require an 8px inset while filming-player and filming-actor paths require zero; an earlier test used a different object's constructor and reached the wrong conclusion.

Reserve display-only name blocks as a separate code domain. Allocate each complete name's cells contiguously if the renderer increments codes. Keep ordinary DAT/EXE/SIM text in the main semantic encoding; perform mapped-name substitution only at the validated portrait boundary. Audit all non-portrait streams for leaked special codes.

When a caller truncates a name before lookup, test the exact consumer limit. CINEMA has a ten-byte speaker-copy path and a full-name path; prefix matching must be unique across accepted aliases, while the full path keeps exact matching. Do not invent fallback IDs from an unverified object field. Unmapped custom names must use the original renderer with valid buffer, length, and centering behavior.

A map migration is not routine regeneration. Stable assignments remain the default; any deliberate renumbering needs an explicit migration of all affected resources, overrides, name tables, and fonts followed by compatibility checks.

## Source selection and licensing

Pin every source by hash, native size, license, and rendering options. WQY main glyphs and smaller OFL bitmap fonts can be separate build inputs; do not imply WQY alone produced a mixed atlas or put all sources under one license. The generic GPL packager remains WQY-only unless deliberately extended with correct provenance and packaging rules.

CINEMA examples used WQY 15px for main text, and native Cubic-11/BoutiqueBitmap9x9 strikes for long portrait names. Later revisions composed all catalog names into six 16x16 blocks on a 96x16 canvas. Counts and tier choices changed between revisions; derive them from the selected map/profile rather than copying a historical count. See `tools/cinema_build_portrait_multisize_font.py` and `work/font-cinema-release-20260909-centered-names-v3/` when this project is available.

## Emulator-specific formats

A general image library accepting a font file does not prove the emulator accepts it. Verify header fields, exact filename rules, dimensions, polarity, row order, reserved areas, and the emulator/version's actual loader.

The CINEMA NP2 adapter recovered these constraints from the tested NP2 C loader:

- BMP: 2048x2048, 1bpp, 40-byte information header, bottom-up, black at palette index 0, `biSizeImage=524288`; zero in that field was rejected even though the pixels were otherwise valid.
- Virtual98 ROM: exact filename `FONT.ROM`, 0x46800 bytes, preserved 8x8 ANK at 0, 8x16 ANK at 0x800, then 16x16 cells at 0x1800. Each double-byte cell stores sixteen left-half rows followed by sixteen right-half rows. This is one verified layout, not a universal `.ROM` format.
- Tested loaders preserve gaiji rows 0x76/0x77. BMP and ROM coverage differ at their edges. Check every mapped code/name block lies in the intended loader's supported range.

Use the converter's decode/encode checks, then an independent implementation of the actual upstream loader, and when practical CG-port readback from the running emulator. Keep original ANK/protected slots and compare exact source glyph pixels. Tests should include an old invalid header rejected and the corrected header accepted.

CINEMA's `tools/cinema_verify_np2_font.py` compiles the upstream C loader; `tools/cinema_verify_dosbox_font.py` checks CG data read through A3/A1/A5/A9. Those tests establish loaded glyphs for the pinned versions, not a full game playthrough or support in every NP2 variant/Anex86. Consult `tools/cinema_np2_font.md` for project-specific reproduction and evidence.
