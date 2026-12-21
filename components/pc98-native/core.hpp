// SPDX-License-Identifier: GPL-2.0-only
#pragma once
#include <array>
#include <cstdint>
#include <cstddef>
#include <span>
#include <vector>

namespace pc98 {
using Byte = std::uint8_t;
using View = std::span<const Byte>;
using Bytes = std::vector<Byte>;

int api_version() noexcept;
using std::size_t;
struct Lzss {
    size_t n, max, min, r0, bias;
    unsigned mode; // 0 absolute, 1 relative add, 2 relative subtract
    Byte fill;
    bool msb, high;
    void validate() const;
};
Bytes decompress(View src, size_t size, const Lzss& p);
Bytes compress(View data, const Lzss& p);
Bytes decode_planar(View raw);
struct Diff {
    size_t count;
    std::array<size_t, 4> bounds;
};
std::array<Diff, 2> compare(View, View, size_t, size_t,
                            std::span<const uint32_t>, std::span<const uint32_t>);
struct Stats {
    uint64_t count, nonzero, full;
    int64_t peak;
    uint64_t high, low;
};
Stats pcm_stats(View data, unsigned width);
} // namespace pc98
