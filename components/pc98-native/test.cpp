// SPDX-License-Identifier: GPL-2.0-only
#include "core.hpp"
#include <stdexcept>

using namespace pc98;

void check(bool ok) {
    if (!ok) throw std::runtime_error("core test failed");
}

int main() {
    check(api_version() == 1);
    Bytes raw(4 * 0x8000);
    raw[0] = 0x80;
    raw[3 * 0x8000 + 31999] = 1;
    auto frame = decode_planar(raw);
    check(frame.front() == 1 && frame.back() == 8);
    std::array<uint32_t, 2> same{5, 5};
    auto diff = compare(Bytes{0}, Bytes{1}, 1, 1, same, same);
    check(diff[0].count == 1 && diff[1].count == 0);
    Lzss p{4096, 18, 3, 4078, 1, 2, 0, false, false};
    check(compress(Bytes(19, 'A'), p) == Bytes({1, 'A', 0, 15}));
    check(decompress(Bytes{1, 'A', 0, 15}, 19, p) == Bytes(19, 'A'));
    try {
        decompress(Bytes{0, 1}, 5, p);
        check(false);
    } catch (const std::invalid_argument&) {}
}
