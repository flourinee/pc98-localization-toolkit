# SPDX-License-Identifier: GPL-2.0-only
"""Public entry points with synthetic inputs prepared before timing."""
from __future__ import annotations

import random
import struct
from dataclasses import replace

from migration_fixtures import SEED, raster, track


def workload(case: str):
    parts = case.split("-")
    kind, n = parts[0], int(parts[1])
    rng = random.Random(SEED)
    if kind == "disc":
        from pc98_toolkit import disc
        raw, _, _ = track(n, 10, "disc")
        data = raw[10*2352:]
        size = int(parts[2])
        def payloads():
            if hasattr(disc, "mode1_payloads"):
                return b"".join(disc.mode1_payloads(data[i:i+size*2352], 10+i//2352)
                                for i in range(0, len(data), size*2352))
            return b"".join(disc.raw_payload(data[i:i+2352], 10+i//2352) for i in range(0, len(data), 2352))
        return raw, payloads
    if kind in ("qnt", "vsp", "pms8", "pms16"):
        from pc98_toolkit.formats import qnt, vsp, pms
        decode, encode = {"qnt": (qnt.decode_qnt, qnt.encode_qnt), "vsp": (vsp.decode_vsp, vsp.encode_vsp),
                          "pms": (pms.decode_pms, pms.encode_pms)}[kind[:3]]
        image = raster(kind, n, parts[2])
        raw = encode(image)
        edited = replace(image, pixels=bytes([image.pixels[0] ^ 1]) + image.pixels[1:])
        if parts[3] == "decode":
            return raw, lambda: decode(raw)
        return (raw, edited), lambda: encode(edited)
    if kind == "fields":
        from pc98_toolkit.native import relocate_fields
        records = [(i*4, 2 if n == 32768 else (1, 2, 4)[i % 3], i % 128, i % 2 == 1, i % 4 == 0) for i in range(n)]
        data = bytes(4*n)
        return (data, records), lambda: relocate_fields(data, records)
    if kind == "terms":
        from terminology import audit_terms
        terms = [dict(id=str(i), source=f"名前{i:04}", aliases=[f"別名{i:04}"], status="approved",
                      approved_translation=f"名字{i}", scope={"scenes": ["room"]} if i % 7 == 0 else {},
                      exceptions=[dict(id=str(i), reason="synthetic")]) for i in range(n)]
        rows = [dict(id=str(i), original_text=("", "名前", "名前0000 名前", "別名")[i % 4] + f"{i%n:04}",
                     scene="room", effective_text="") for i in range(int(parts[2]))]
        ledger = dict(format="pc98-terminology-v1", version="1", terms=terms)
        return (ledger, rows), lambda: audit_terms(ledger, rows)
    if kind == "guide":
        from pc98_toolkit.guides import guide
        steps, total = map(int, parts[2:])
        events = [dict(record_id=str(i), state_before={}, step=i) for i in range(steps)]
        events[0]["taken"] = True
        routes = dict(format="pc98-routes-v1", routes=[dict(initial={"i": i}, status="halt", events=events)
                                                       for i in range(n)])
        goals = [dict(id=str(steps - 1 - i), title=str(i)) for i in range(total)]
        return (routes, goals), lambda: guide(routes, goals)
    if kind == "fat":
        from disk_fixtures import fat_image
        from disk_formats import parse_image
        from pc98_disk import open_volume
        raw, facts = fat_image(kind="fdi" if n == 12 else "hdi", bits=n)
        image = parse_image(raw, facts["kind"])
        return raw, lambda: open_volume(image).info()
    if kind == "lzss":
        import lzss_toolkit as codec
        p = codec.Params()
        size = (4 << 20) // n
        samples = [rng.randbytes(size), bytes(size), b"abcd" * (size//4), rng.randbytes(size//2) + bytes(size//2)]
        packed = [codec.compress(x, p) for x in samples] * (n//4)
        return packed, lambda: [codec.decompress(data, size, p) for data in packed]
    if kind == "archive":
        from pc98_toolkit.formats.archives import read_dri
        raw = struct.pack("<33H", *range(2, 35)).ljust(256, b"\0") + rng.randbytes(32*256)
        edits = {i: rng.randbytes(257) for i in range(n)}
        def rebuild():
            data = raw
            if parts[2] == "batch":
                data = read_dri(data).rebuild(edits)
                rebuilt = read_dri(data)
                assert all(rebuilt.payload(i) == b.ljust(512, b"\0") for i, b in edits.items())
            else:
                for i, b in edits.items():
                    data = read_dri(data).rebuild({i: b})
                    assert read_dri(data).payload(i) == b.ljust(512, b"\0")
            return data
        return (raw, edits), rebuild
    if kind == "glyph":
        from common.bmp1 import Bmp1Image
        raw = rng.randbytes(128 * 1024)
        bitmap = Bmp1Image(bytearray(raw), 0, 1024, -1024, 128, 1)
        masks = [[[bool(rng.getrandbits(1)) for _ in range(16)] for _ in range(16)] for _ in range(n)]

        def compare():
            return [bitmap.mask_difference(i % 64 * 16, i // 64 * 16, 16, mask) for i, mask in enumerate(masks)]
        return (raw, masks), compare
    if kind == "encoding":
        from pc98_toolkit.font_codec import LoadedFontMap, encode_mapped_text
        mapping = LoadedFontMap.from_mapping({"汉": b"\xf0\x40"})
        lines = ["Aア1汉" * 16] * n
        return lines, lambda: [encode_mapped_text(x, mapping, fallback_encoding="cp932", mapping_policy="unencodable")
                               for x in lines]
    if kind == "vm":
        from pc98_toolkit.static_vm import execute
        from pc98_toolkit.static_adapter import SpecAdapter
        from test_spec_text import make_spec
        from test_static_interpreter import rule
        adapter = SpecAdapter(make_spec(*(rule(f"op{i}", f"{i:02x}") for i in range(64)),
                                        rule("halt", "ff", flow={"type": "halt"})))
        scene = bytes([63]) * (n-1) + b"\xff"
        return scene, lambda: execute(adapter, scene)
    raise ValueError(case)
