# Rebuild according to every text consumer

## Pointers outside the command stream

A linear dialogue stream may still be indexed by a header table, another resource, object cache, or executable reference. Inventory all loaders and consumers before declaring variable-length replacement safe.

For each reference record its storage location, width, unit (byte/bit/paragraph), base (file/segment/block), and target meaning. A target may be an opcode parameter, interior suffix, terminator, or end sentinel. Rebuild an old-to-new target map from semantic record identities. Validate the original table, relocate after text movement, and replay both the linear stream and indexed selection. Reject stale tables, segment overflow, missing targets, and unexplained aliases.

CINEMA's ST table2 stores little-endian 16-bit absolute file offsets to `opcode 1 + 1`, the first parameter byte. The verified corpus has 791 references across 138 scripts. Header-string growth moves both table position and later targets. Original-hash-bound evidence is in `tools/cinema_dat_tool.py::_relocate_st_scene_pointers`, its tests, and `work/movie-ui-fix-20260914/NOTES.md`. The old statement that the command stream has no pointers did not prove the file had none.

Compare relocated targets by record identity and parameter semantics. Expected address differences are not permission to ignore arbitrary numeric/control fields.

## Fixed slots, interior aliases, and dynamic prefixes

Determine how the caller consumes a slot: NUL scan, fixed copy, length prefix, format expansion, or interior entry. Padding is a consumer decision:

- NUL-filled slack can be invisible for an ordinary terminated string.
- A fixed-copy prefix that appends a dynamic value may require space padding up to the exact append point. An early NUL can hide the appended name or amount.
- A shared suffix reference cannot be preserved by visually padding the middle of the full translation. Keep it locked until all aliases are declared, anchored to verified instructions/data pointers, and relocated to actual encoded suffix boundaries. Test full-string and suffix callers independently.

CINEMA's actress/box-office labels have nine payload bytes plus NUL; native code copies ten bytes before appending. Three shared dialogue slots instead needed explicit suffix relocation. These are different contracts; neither global trimming nor global padding is safe. See `tools/cinema_exe_text_tool.py`, `tools/cinema_verify_movie_details.py`, and `work/dialogue-alignment-20260921/RELEASE.md`.

Keep code, MZ layout, and unrelated data fixed unless a reviewed patch changes them. For appended code/data, separately verify DOS memory reservation, near-heap/BSS limits, relocation capacity, stack and far-call ABI; file-size acceptance alone proves none of these.

## Controls and layout

Separate semantic controls in the manifest even if the editable representation retains protected control tokens. Distinguish a literal escape sequence, visible exchange marker, and actual control character. CINEMA uses ordinary CRLF in story text and byte `1F` for certain popup paragraph breaks; neither is a universal PC-98 convention.

Intentional added paragraph controls need a per-row change plan, engine-specific eligibility, nonempty paragraphs, capacity checks, and replay showing preserved original controls plus exactly the declared additions. For fixed-slot aliases, coordinate the paragraph plan with suffix relocation. Do not relax all control checks because one row needs a break.

Measure width after macro/name expansion using native advances and kinsoku behavior. Preserve independent speeches, blank lines, lists, lyrics, and meaningful hesitation. Scan all structural variants of a requested change (such as both price and script-fee labels), and report the actual set covered.

## Compressed text and effective values

Preserve original compressed bytes when no edit requires a change; encode edited data deterministically and compare decoded meaning plus native compatibility. Bit-offset archives need bit-level coverage and padding checks. A newly allocated glyph can force rebuilding a symbol tree and its offset table; validate leaf/index limits, decoded byte lengths, tree depth/decoder limits, and total table size.

Use the same project map for packing and replay; CP932 decoding alone will mislabel custom donor codes. Resource/key/expression rows stay raw unless an explicitly verified structural change is intended. Fixed-slot overrides, EXE text, SIM/runtime names, UI, and credits all contribute to the required glyph set.

Never let a portrait-only name encoding leak into normal dialogue. Keep semantic main-font bytes in resources and perform display-specific conversion at the proven renderer boundary when that is the chosen design.

## Useful regression cases

No-edit whole-corpus identity; text growth before an indexed scene; stale pointer input; maximum segment size; a new compressed symbol; shared full/suffix entry; fixed-prefix values at zero and several digits; permitted and forbidden control insertion; custom-map replay; and unchanged non-text state. Native consumer execution provides evidence beyond an extractor and packer agreeing with each other.
