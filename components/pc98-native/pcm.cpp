// SPDX-License-Identifier: GPL-2.0-only
#include "core.hpp"
#include <algorithm>
#include <stdexcept>

namespace pc98 {
template<unsigned width>
static Stats scan(View data) {
    if constexpr (width > 1) {
        if (data.size() % width) throw std::invalid_argument("partial PCM sample");
    }
    constexpr int64_t sign = int64_t{1} << (width * 8 - 1);
    Stats stats{};
    stats.count = data.size() / width;
    for (size_t i = 0; i < data.size(); i += width) {
        int64_t value = 0;
        for (unsigned j = 0; j < width; ++j)
            value |= int64_t(data[i + j]) << (8 * j);
        if constexpr (width == 1) value -= sign;
        else if (value & sign) value -= sign * 2;
        stats.nonzero += value != 0;
        stats.full += value == -sign || value == sign - 1;
        stats.peak = std::max(stats.peak, value < 0 ? -value : value);
        // Even INT32_MIN squares exactly in int64_t. Carry on unsigned addition.
        const auto before = stats.low;
        stats.low += uint64_t(value * value);
        stats.high += stats.low < before;
    }
    return stats;
}

Stats pcm_stats(View data, unsigned width) {
    switch (width) {
    case 1: return scan<1>(data);
    case 2: return scan<2>(data);
    case 3: return scan<3>(data);
    case 4: return scan<4>(data);
    default: throw std::invalid_argument("unsupported PCM width");
    }
}
} // namespace pc98
