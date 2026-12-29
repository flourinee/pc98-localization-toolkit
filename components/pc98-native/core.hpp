// SPDX-License-Identifier: GPL-2.0-only
#pragma once
#include <array>
#include <cstdint>
#include <cstddef>
#include <span>
#include <optional>
#include <vector>

namespace pc98 {
using Byte = std::uint8_t;
using View = std::span<const Byte>;
using Bytes = std::vector<Byte>;

int api_version() noexcept;
struct Field {
    int64_t offset, width, value;
    bool is_signed, big_endian;
};
Bytes relocate_fields(View data, std::span<const Field> fields);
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
void check_raster(size_t w, size_t h);
Bytes qnt_transform(View, size_t w, size_t h, size_t channels, bool encode);
Bytes vsp_encode(View, size_t w, size_t h);
Bytes vsp_decode(View, size_t w, size_t h);
Bytes pms_encode(View, size_t w, size_t h, size_t stride);
Bytes pms_decode(View, size_t w, size_t h, size_t stride);
Bytes mode1_payloads(View, size_t first);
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
using Point = std::array<size_t, 2>;
std::vector<Point> difference_runs(View, View);
struct Bitmap {
    View data;
    size_t stride;
    bool bottom_up, black;
};
struct BitmapDiff {
    std::vector<size_t> empty;
    size_t changed, outside;
};
BitmapDiff verify_bitmap(Bitmap, const std::optional<Bitmap>&, size_t, size_t,
                         size_t, size_t, std::span<const Point>);
} // namespace pc98
