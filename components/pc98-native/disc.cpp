// SPDX-License-Identifier: GPL-2.0-only
#include "core.hpp"
#include <algorithm>
#include <stdexcept>

namespace pc98 {
namespace {
constexpr auto edc_table = [] {
    std::array<uint32_t, 256> table{};
    for (uint32_t i = 0; i < table.size(); ++i) {
        auto value = i;
        for (int bit = 0; bit < 8; ++bit)
            value = (value >> 1) ^ ((value & 1u) * 0xd8018001u);
        table[i] = value;
    }
    return table;
}();

Byte bcd(size_t n) { return static_cast<Byte>((n / 10) * 16 + n % 10); }
}

Bytes mode1_payloads(View raw, size_t first) {
    if (raw.size() % 2352) throw std::invalid_argument("bad Mode 1 sector");
    Bytes result(raw.size() / 2352 * 2048);
    for (size_t i = 0; i < raw.size() / 2352; ++i) {
        if (first >= 450000 - 150) throw std::invalid_argument("bytes must be in range(0, 256)");
        const auto frame = first++ + 150;
        const std::array<Byte, 16> header{0,255,255,255,255,255,255,255,255,255,255,0,
                                          bcd(frame / 4500), bcd(frame / 75 % 60), bcd(frame % 75),1};
        const View sector = raw.subspan(i * 2352, 2352);
        if (!std::equal(header.begin(), header.end(), sector.begin()))
            throw std::invalid_argument("bad Mode 1 sector");
        uint32_t check = 0;
        for (Byte byte : sector.first(2064))
            check = (check >> 8) ^ edc_table[(check ^ byte) & 255];
        for (unsigned j = 0; j < 4; ++j)
            if (static_cast<Byte>(check >> (8 * j)) != sector[2064 + j])
                throw std::invalid_argument("bad EDC");
        std::copy_n(sector.begin() + 16, 2048, result.begin() + i * 2048);
    }
    return result;
}
} // namespace pc98
