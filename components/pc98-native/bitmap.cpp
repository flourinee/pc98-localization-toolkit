// SPDX-License-Identifier: GPL-2.0-only
#include "core.hpp"
#include <bit>
#include <stdexcept>

namespace pc98 {
BitmapDiff verify_bitmap(Bitmap image, const std::optional<Bitmap>& original,
                         size_t width, size_t height, size_t gw, size_t gh,
                         std::span<const Point> slots) {
    const size_t used = width / 8 + (width % 8 != 0);
    auto validate = [&](const Bitmap& b) {
        if (!width || !height || b.stride < used || height > b.data.size() / b.stride)
            throw std::invalid_argument("invalid 1bpp buffer or stride");
    };
    validate(image);
    if (original) validate(*original);
    auto row = [&](const Bitmap& b, size_t y) {
        return b.data.subspan((b.bottom_up ? height - 1 - y : y) * b.stride, used);
    };
    BitmapDiff diff{};
    Bytes mask(original ? used * height : 0, 0);
    for (size_t i = 0; i < slots.size(); ++i) {
        auto [x, y] = slots[i];
        if (!gw || !gh || gw > width || gh > height || x > width - gw || y > height - gh)
            throw std::invalid_argument("glyph outside bitmap");
        bool found = false;
        for (size_t yy = y; yy < y + gh; ++yy) {
            auto bits = row(image, yy);
            for (size_t xx = x; xx < x + gw; ++xx) {
                Byte bit = 128u >> (xx % 8);
                found |= bool(bits[xx / 8] & bit) == image.black;
                if (original) mask[yy * used + xx / 8] |= bit;
            }
        }
        if (!found) diff.empty.push_back(i);
    }
    if (!original) return diff;
    const Byte invert = image.black == original->black ? Byte{0} : Byte{0xff};
    for (size_t y = 0; y < height; ++y) {
        auto a = row(image, y), b = row(*original, y);
        for (size_t j = 0; j < used; ++j) {
            Byte change = Byte(a[j] ^ b[j] ^ invert);
            if (j + 1 == used && width % 8) change &= 0xffu << (8 - width % 8);
            diff.changed += std::popcount(change);
            diff.outside += std::popcount(Byte(change & ~mask[y * used + j]));
        }
    }
    return diff;
}
} // namespace pc98
