# Indexed images and driver-interpreted music

## Lossless image localization

Export native dimensions, indexed pixels, palette, transparent index, x/y origin, archive index and flags. Distinguish an embedded palette from a shared runtime palette. Preserve layers separately; the game may recolor, mirror, composite, or fade after decoding. A PNG of one layer is not the whole rendered scene.

On import, reject unsupported geometry, color precision, palette size and alpha instead of silently quantizing. Repack into a new archive, recompute all sizes/offsets, preserve untouched compressed bytes, and report unmatched input images. Verify edited entries immediately through decoding, then use the original decoder/rendering code where practical. Compare pixels, plane layout, palette writes and transparency, not just whether an image opens.

CINEMA's GPH case (`tools/cinema_gph_format.md`) covers 14 archives / 1,134 images. Its directory packs 24-bit length and 8-bit flags; transparent index precedes an optional packed palette. Four-bit B/R/G palette channels and B/R/G/I planar output require separate conversion. Images without palettes inherit runtime state; preserved RGB output in a viewer does not prove a game's palette call will apply the same colors.

For image text, validate the changed region's legibility, spacing, palette indices and unchanged surroundings, then check the target consumer and scene. Do not turn a shared palette edit for one label into unreviewed recoloring of every layer. Record file growth and actual disk-image availability.

## Independent native validation

A Python encoder and Python decoder may share the same bug. Load the hash-verified original machine code with proper relocations, execute its actual decode and bitplane output paths, and compare all output pixels/metadata. State which services are emulated. Track reads beyond compressed input and writes beyond the declared output; do not hide them by allocating a huge zero buffer.

CINEMA contains two degenerate black placeholders whose original lookup-table decoder mishandles single-leaf trees. Their visible pixels still match, but source overreads and one known extra-output case are recorded separately. Exceptions belong to exact identified inputs and bounds, not a general tolerance. The new encoder avoids emitting these degenerate trees. See the codec skill's [prefix-tree reference](../../game-compression-codecs/references/prefix-tree-repacking.md).
