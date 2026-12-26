# SPDX-License-Identifier: GPL-2.0-only
from __future__ import annotations

from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from PIL.ImageFont import FreeTypeFont

from common.pc98_font import (  # noqa: E402
    FontToolError,
)


def render_glyph_mask(
    ch: str,
    font: FreeTypeFont,
    width: int,
    height: int,
    *,
    font_size: int,
    scale: int,
    threshold: int,
    mode: str,
    x_offset: int,
    y_offset: int,
) -> list[list[bool]]:
    try:
        from PIL import Image, ImageChops, ImageDraw
    except ImportError as exc:
        raise FontToolError("render requires Pillow (python -m pip install Pillow)") from exc
    if mode == "native-mask":
        if scale != 1:
            raise FontToolError("native-mask render mode requires --scale 1")
        # The caller supplies the FreeType font loaded by the source adapter.
        mask, offset = font.getmask2(ch, mode="L", anchor="la")
        mask_bytes = bytes(mask)
        values = set(mask_bytes)
        if not values or not values.issubset({0, 255}) or 255 not in values:
            raise FontToolError(
                f"source is not a non-empty strict binary strike for {ch} U+{ord(ch):04X}: "
                f"values={sorted(values)[:12]}"
            )
        advance = float(font.getlength(ch))
        advance_pixels = round(advance)
        if abs(advance - advance_pixels) > 1e-6 or not 1 <= advance_pixels <= width:
            raise FontToolError(
                f"native advance does not fit the {width}-pixel cell for "
                f"{ch} U+{ord(ch):04X}: {advance}"
            )
        # Preserve the source bearing. Only a genuinely narrow source strike
        # is positioned in the middle of the destination cell, exactly as in
        # the supplied WQY15 component builder.
        cell_x = (width - advance_pixels) // 2
        left = int(offset[0]) + cell_x + x_offset
        top = int(offset[1]) + y_offset
        if left < 0 or top < 0 or left + mask.size[0] > width or top + mask.size[1] > height:
            raise FontToolError(
                f"native mask does not fit {width}x{height} for {ch} U+{ord(ch):04X}: "
                f"size={mask.size}, offset={offset}, cell_x={cell_x}, "
                f"user_offset=({x_offset},{y_offset})"
            )
        rows = [[False for _x in range(width)] for _y in range(height)]
        for yy in range(mask.size[1]):
            for xx in range(mask.size[0]):
                if mask_bytes[yy * mask.size[0] + xx] == 255:
                    rows[top + yy][left + xx] = True
        return rows

    canvas_size = max(64, font_size * scale * 4, width * scale * 3, height * scale * 3)
    image = Image.new("L", (canvas_size, canvas_size), 255)
    draw = ImageDraw.Draw(image)
    bounds = draw.textbbox((0, 0), ch, font=font)
    if bounds is None:
        raise FontToolError(f"font returned no glyph for {ch} U+{ord(ch):04X}")
    padding = max(4, scale * 2)
    draw.text((padding - bounds[0], padding - bounds[1]), ch, font=font, fill=0)
    ink_bounds = ImageChops.invert(image).getbbox()
    if ink_bounds is None:
        raise FontToolError(f"rendered glyph is empty: {ch} U+{ord(ch):04X}")
    ink = image.crop(ink_bounds)
    if mode == "fit":
        ratio = min(width / ink.width, height / ink.height)
        target_width = max(1, min(width, round(ink.width * ratio)))
        target_height = max(1, min(height, round(ink.height * ratio)))
        ink = ink.resize((target_width, target_height), Image.Resampling.LANCZOS)
    elif mode == "native":
        if scale != 1:
            raise FontToolError("native render mode requires --scale 1")
        if ink.width > width or ink.height > height:
            raise FontToolError(
                f"native glyph {ch!r} is {ink.width}x{ink.height}, larger than {width}x{height}"
            )
    else:
        raise FontToolError(f"unknown render mode: {mode}")
    left = (width - ink.width) // 2 + x_offset
    top = (height - ink.height) // 2 + y_offset
    if left < 0 or top < 0 or left + ink.width > width or top + ink.height > height:
        raise FontToolError(f"render offsets clip glyph {ch!r}")
    target = Image.new("L", (width, height), 255)
    target.paste(ink, (left, top))
    rows = [
        [cast(int, target.getpixel((x, y))) < threshold for x in range(width)]
        for y in range(height)
    ]
    if not any(any(row) for row in rows):
        raise FontToolError(f"threshold produced an empty glyph: {ch!r}")
    return rows
