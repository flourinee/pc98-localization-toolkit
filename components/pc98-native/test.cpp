// SPDX-License-Identifier: GPL-2.0-only
#include "core.hpp"
#include <stdexcept>

using namespace pc98;

void check(bool ok) {
    if (!ok) throw std::runtime_error("core test failed");
}

template<class F>
void rejects(F fn) {
    try {
        fn();
        check(false);
    } catch (const std::invalid_argument&) {}
}

int main() {
    check(api_version() == 1);
    const std::array<Field, 3> patches{{{0, 1, -128, true, false}, {1, 2, -2, true, true},
                                       {4, 4, 0xfefdfcfb, false, false}}};
    check(relocate_fields(Bytes(8, 1), patches) == Bytes({128, 255, 254, 1, 251, 252, 253, 254}));
    for (const Field f : std::array<Field, 7>{{{0, 3, 0}, {-1, 1, 0}, {9, 1, 0}, {7, 2, 0},
                                              {0, 4, -1}, {0, 4, -2147483649LL, true}, {0, 4, 4294967296LL}}})
        rejects([&] { relocate_fields(Bytes(8), std::array{f}); });
    rejects([&] { relocate_fields(Bytes(8), std::array{patches[1], patches[1]}); });
    Bytes pixels{0x81, 0xff, 0xff, 0xff}, clear(4);
    auto bmp = verify_bitmap({pixels, 4, false, true}, Bitmap{clear, 4, false, true},
                             9, 1, 1, 1, std::array<Point, 2>{{{0, 0}, {1, 0}}});
    check(bmp.changed == 3 && bmp.outside == 2 && bmp.empty == std::vector<size_t>{1});
    Bytes inverse{0x7e, 0x00, 0x00, 0x00};
    bmp = verify_bitmap({pixels, 4, false, true}, Bitmap{inverse, 4, false, false},
                        9, 1, 1, 1, {});
    check(bmp.changed == 0 && bmp.outside == 0);
    auto stats = pcm_stats(Bytes{0,0,0,128, 0,0,0,128, 0,0,0,128, 0,0,0,128}, 4);
    check(stats.high == 1 && stats.low == 0 && stats.peak == 2147483648 && stats.full == 4);
    rejects([] { pcm_stats(Bytes{0}, 3); });
    rejects([] { pcm_stats({}, 0); });
    rejects([] { decode_planar(Bytes(12)); });
    rejects([] { compare({}, {}, SIZE_MAX, 2, {}, {}); });
    rejects([] { compare(Bytes{1}, Bytes{0}, 1, 1, {}, {}); });
    rejects([&] { verify_bitmap({pixels, 0, false, true}, {}, 9, 1, 1, 1, {}); });
    rejects([&] { verify_bitmap({pixels, 4, false, true}, {}, 9, 1, 1, 1,
                                 std::array<Point, 1>{{{SIZE_MAX, 0}}}); });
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
    rejects([&] { decompress(Bytes{0, 1}, 5, p); });
    rejects([&] { decompress(Bytes{1, 'A'}, SIZE_MAX, p); });
    for (unsigned mode = 0; mode < 3; ++mode) {
        p.mode = mode;
        for (auto n : {1, 2, 16, 4096}) {
            p.n = n;
            p.r0 = n - 1;
            Bytes source(17000);
            for (size_t i = 0; i < source.size(); ++i) source[i] = Byte((i / 37) % 5);
            check(decompress(compress(source, p), source.size(), p) == source);
        }
    }
    for (size_t length : {1, 2}) {
        Lzss small{16, length, length, 0, 1, 2, 0, false, false};
        Bytes source(17, 'x');
        check(decompress(compress(source, small), source.size(), small) == source);
    }
    p.n = 0;
    rejects([&] { compress(Bytes{1}, p); });
}
