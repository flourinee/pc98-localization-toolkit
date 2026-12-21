// SPDX-License-Identifier: GPL-2.0-only
#pragma once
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
} // namespace pc98
