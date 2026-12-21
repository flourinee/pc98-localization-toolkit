// SPDX-License-Identifier: GPL-2.0-only
#include "core.hpp"
#include <stdexcept>

using namespace pc98;

void check(bool ok) {
    if (!ok) throw std::runtime_error("core test failed");
}

int main() {
    check(api_version() == 1);
    Bytes pixels{0x81, 0xff, 0xff, 0xff}, clear(4);
    auto bmp = verify_bitmap({pixels, 4, false, true}, Bitmap{clear, 4, false, true},
                             9, 1, 1, 1, std::array<Point, 2>{{{0, 0}, {1, 0}}});
    check(bmp.changed == 3 && bmp.outside == 2 && bmp.empty == std::vector<size_t>{1});
    auto stats = pcm_stats(Bytes{0,0,0,128, 0,0,0,128, 0,0,0,128, 0,0,0,128}, 4);
    check(stats.high == 1 && stats.low == 0 && stats.peak == 2147483648 && stats.full == 4);
    try {
        pcm_stats(Bytes{0}, 3);
        check(false);
    } catch (const std::invalid_argument&) {}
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
