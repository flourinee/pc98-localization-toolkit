// SPDX-License-Identifier: GPL-2.0-only
#include "core.hpp"
#include <algorithm>
#include <bit>
#include <cstring>
#include <stdexcept>

namespace pc98 {
Bytes decode_planar(View raw) {
    constexpr size_t plane = 0x8000;
    if (raw.size() != 4 * plane)
        throw std::invalid_argument("expected four VRAM planes");
    // Native byte order for both packing and storing the eight independent indices.
    static constexpr auto lut = [] {
        std::array<uint64_t, 256> table{};
        for (unsigned b = 0; b < 256; ++b) {
            std::array<Byte, 8> bits{};
            for (unsigned j = 0; j < 8; ++j) bits[j] = (b >> (7 - j)) & 1;
            table[b] = std::bit_cast<uint64_t>(bits);
        }
        return table;
    }();
    Bytes out(640 * 400);
    for (size_t i = 0; i < out.size() / 8; ++i) {
        auto word = lut[raw[i]] | (lut[raw[plane + i]] << 1) |
                    (lut[raw[2 * plane + i]] << 2) | (lut[raw[3 * plane + i]] << 3);
        std::memcpy(out.data() + 8 * i, &word, sizeof(word));
    }
    return out;
}

std::array<Diff, 2> compare(View a, View b, size_t width, size_t height,
                            std::span<const uint32_t> left, std::span<const uint32_t> right) {
    if (!width || !height || width > SIZE_MAX / height || width * height != a.size() ||
        a.size() != b.size() || left.size() > 256 || right.size() > 256)
        throw std::invalid_argument("invalid frame geometry or palette");
    std::array<Diff, 2> out{};
    auto record = [](Diff& d, size_t x, size_t y) {
        if (!d.count++) d.bounds = {x, y, x, y};
        d.bounds[0] = std::min(d.bounds[0], x);
        d.bounds[2] = std::max(d.bounds[2], x);
        d.bounds[3] = y;
    };
    size_t i = 0;
    for (size_t y = 0; y < height; ++y) {
        for (size_t x = 0; x < width; ++x, ++i) {
            if (a[i] >= left.size() || b[i] >= right.size())
                throw std::invalid_argument("pixel index outside palette");
            if (a[i] != b[i]) record(out[0], x, y);
            if (left[a[i]] != right[b[i]]) record(out[1], x, y);
        }
    }
    return out;
}
} // namespace pc98
