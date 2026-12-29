# Indexed comparison

CLI: python scripts/indexed_compare.py BEFORE AFTER --out-dir OUTPUT_DIRECTORY

Inputs are P-mode images preserving their palette. A single transparent index is supported; partial/multiple alpha requires a project adapter. Equal geometry is mandatory. Outputs: before.png, after.png, comparison.json.

Shared API: Frame(width,height,indices,palette,transparent_index=None), compare_frames(before,after), pixel_difference(left,right,width,height). Indices contain exactly width*height bytes; palettes contain 1..256 RGB8 triples. Used indices and transparency must be in range.

Compare index bytes, all palette entries, transparency identity and visible RGBA separately. Hidden RGB under transparent pixels is not a visible change. Unused palette changes remain metadata differences. Exit codes are 0 for equality, 1 for valid differences and 2 for invalid arguments or input.

DOSBox-X retains its verified 640x400 four-plane decoder and explicit palette conversion before calling the shared core. Raw VRAM comparison still includes offscreen bytes. Display page, text layer, scrolling, runtime composition/palette provenance and natural reachability require separate native evidence.
