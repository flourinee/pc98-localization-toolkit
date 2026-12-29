// SPDX-License-Identifier: GPL-2.0-only
#include "core.hpp"
#include <algorithm>
#include <cstring>
#include <stdexcept>

namespace pc98 {
Bytes relocate_fields(View data, std::span<const Field> fields) {
    Bytes out(data.begin(), data.end());
    size_t end = 0;
    for (const auto& f : fields) {
        if (f.width != 1 && f.width != 2 && f.width != 4)
            throw std::invalid_argument("invalid relocation width");
        if (f.offset < 0 || uint64_t(f.offset) < end || uint64_t(f.offset) > data.size() ||
            uint64_t(f.width) > data.size() - size_t(f.offset))
            throw std::invalid_argument("invalid or overlapping relocation field");
        const int64_t limit = int64_t{1} << (8 * f.width - f.is_signed);
        if (f.value < (f.is_signed ? -limit : 0) || f.value >= limit)
            throw std::invalid_argument("relocation value out of range");
        for (int64_t i = 0; i < f.width; ++i) {
            const auto shift = 8 * (f.big_endian ? f.width - 1 - i : i);
            out[size_t(f.offset + i)] = Byte(uint64_t(f.value) >> shift);
        }
        end = size_t(f.offset + f.width);
    }
    return out;
}

std::vector<Point> difference_runs(View left, View right) {
    const auto common = std::min(left.size(), right.size());
    std::vector<Point> result;
    size_t i = 0;
    constexpr size_t page = 4096;
    while (i < common) {
        if (i % page == 0 && common - i >= page && std::memcmp(left.data() + i, right.data() + i, page) == 0) {
            i += page;
            continue;
        }
        if (left[i] == right[i]) {
            ++i;
            continue;
        }
        const auto first = i++;
        while (i < common && left[i] != right[i]) ++i;
        result.push_back({first, i});
    }
    const auto end = std::max(left.size(), right.size());
    if (end > common) {
        if (!result.empty() && result.back()[1] == common) result.back()[1] = end;
        else result.push_back({common, end});
    }
    return result;
}
} // namespace pc98
