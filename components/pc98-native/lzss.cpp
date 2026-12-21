// SPDX-License-Identifier: GPL-2.0-only
#include "core.hpp"
#include <algorithm>
#include <bit>
#include <limits>
#include <stdexcept>
#include <string>

namespace pc98 {
void Lzss::validate() const {
    if (!std::has_single_bit(n) || n > 4096 || r0 >= n || mode > 2 ||
        !min || max < min || max - min > 15 || min > SIZE_MAX - 15)
        throw std::invalid_argument("invalid LZSS parameters");
}

Bytes decompress(View src, size_t size, const Lzss& p) {
    p.validate();
    Bytes out, ring(p.n, p.fill);
    const auto mask = p.n - 1;
    size_t r = p.r0, i = 0;
    auto emit = [&](Byte value) {
        out.push_back(value);
        ring[r] = value;
        r = (r + 1) & mask;
    };
    while (i < src.size() && out.size() < size) {
        const auto flags = src[i++];
        for (unsigned bit = 0; bit < 8 && out.size() < size; ++bit) {
            if (flags & (p.msb ? 128u >> bit : 1u << bit)) {
                if (i == src.size()) break;
                emit(src[i++]);
            } else {
                if (src.size() - i < 2) {
                    i = src.size();
                    break;
                }
                const Byte lo = src[i++], hi = src[i++];
                const size_t enc = lo | ((p.high ? hi & 15 : hi >> 4) << 8);
                size_t s = p.mode == 0 ? enc : p.mode == 1 ? r + enc : r - enc - p.bias;
                const size_t length = p.min + (p.high ? hi >> 4 : hi & 15);
                // Later bytes can depend on earlier writes in this same token.
                for (size_t left = std::min(length, size - out.size()); left; --left)
                    emit(ring[s++ & mask]);
            }
        }
    }
    if (out.size() != size)
        throw std::invalid_argument("expected " + std::to_string(size) +
                                    " output bytes, decoded " + std::to_string(out.size()));
    return out;
}

Bytes compress(View data, const Lzss& p) {
    p.validate();
    constexpr size_t empty = SIZE_MAX;
    const size_t mask = p.n - 1, prefix = std::clamp<size_t>(p.min, 3, 4);
    std::vector<size_t> head(65536, empty), previous(p.n, empty);
    auto bucket = [&](size_t pos) {
        uint32_t value = 0;
        for (size_t k = 0; k < prefix; ++k) value = (value << 8) | data[pos + k];
        return (value * 2654435761u) >> 16;
    };
    Bytes out;
    size_t flags = 0;
    unsigned bit = 0;
    for (size_t pos = 0; pos < data.size();) {
        if (!bit) {
            flags = out.size();
            out.push_back(0);
        }
        const auto remaining = data.size() - pos;
        size_t best = 0, distance = 0;
        if (remaining >= std::max(prefix, p.min)) {
            unsigned seen = 0;
            for (size_t src = head[bucket(pos)]; src != empty && pos - src <= p.n && seen < 64;
                 src = previous[src & mask]) {
                // Count only exact prefix matches. Hash collisions are not candidates.
                if (!std::equal(data.begin() + src, data.begin() + src + prefix, data.begin() + pos))
                    continue;
                ++seen;
                size_t length = 0;
                // Already decoded input and the match's own output are both available here.
                while (length < std::min(p.max, remaining) && data[src + length] == data[pos + length])
                    ++length;
                if (length > best) {
                    best = length;
                    distance = pos - src;
                }
                if (best == p.max) break;
            }
        }
        size_t first = pos;
        if (best >= p.min) {
            const auto enc = (p.mode == 0 ? p.r0 + pos - distance :
                              p.mode == 1 ? size_t{0} - distance : distance - p.bias) & mask;
            const auto field = best - p.min;
            out.push_back(static_cast<Byte>(enc));
            out.push_back(static_cast<Byte>(p.high ? field << 4 | enc >> 8 : (enc >> 8) << 4 | field));
            ++first; // The reference inserts only interior positions of a match.
            pos += best;
        } else {
            out[flags] |= p.msb ? 128u >> bit : 1u << bit;
            out.push_back(data[pos++]);
        }
        for (size_t i = first; i < pos && data.size() - i >= prefix; ++i) {
            auto& last = head[bucket(i)];
            previous[i & mask] = last;
            last = i;
        }
        bit = (bit + 1) % 8;
    }
    return out;
}
} // namespace pc98
