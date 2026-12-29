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
    // A non-throwing operation must fail the negative-test helper itself.
    bool assertion_failed = false;
    try {
        rejects([] {});
    } catch (const std::runtime_error&) {
        assertion_failed = true;
    }
    check(assertion_failed);
    {
        rejects([] { check_raster(0, 1); });
        rejects([] { check_raster(1, 0); });
        rejects([] { check_raster(4097, 4096); });
        rejects([] { qnt_transform({}, 1, 1, 2, false); });
        rejects([] { qnt_transform({}, 1, 1, 3, false); });
        rejects([] { pms_encode({}, 1, 1, 3); });
        rejects([] { pms_encode({}, 1, 1, 1); });
        rejects([] { pms_decode(Bytes{249,1,0,0,1}, 1, 1, 2); });
        check(pms_decode(Bytes{249,1,0,0,1}, 2, 1, 2) == Bytes({0,0,1,0}));
        check(pms_decode(Bytes{0,0,1,0,250,251}, 2, 2, 2) == Bytes({0,0,1,0,1,0,0,0}));
        rejects([] { vsp_decode({}, 0, 1); });
        rejects([] { vsp_decode({}, 1, 1); });
        rejects([] { vsp_decode({}, 648, 1); });
        rejects([] { vsp_decode({}, 8, 0); });
        rejects([] { vsp_decode({}, 8, 481); });
        rejects([] { vsp_decode({}, 8, 1); });
        rejects([] { vsp_decode(Bytes{1,2}, 8, 1); });
        rejects([] { vsp_decode(Bytes{3,0}, 8, 1); });
        rejects([] { vsp_encode({}, 8, 1); });
        check(vsp_encode(Bytes(8), 8, 1) == Bytes({7,0,7,0,7,0,7,0}));
        check(vsp_decode(Bytes{7,0,6,3,0,0,0,0,0}, 8, 1) == Bytes(8, 2));
        Bytes stripe(48);
        for (size_t i = 0; i < stripe.size(); ++i) stripe[i] = (i/8)%2;
        auto encoded = vsp_encode(stripe, 8, 6);
        check(encoded[0] == 2);
        check(vsp_decode(encoded, 8, 6) == stripe);
    }
    {
        Bytes block(2352);
        for (size_t i = 1; i <= 10; ++i) block[i] = 255;
        block[13] = 2;
        block[15] = 1;
        block[2064] = 0xc5;
        block[2065] = 0x13;
        block[2066] = 0x68;
        block[2067] = 0x2b;
        check(mode1_payloads(block, 0) == Bytes(2048));
        rejects([&] { mode1_payloads(View(block).first(1), 0); });
        rejects([&] { mode1_payloads(block, 449850); });
        rejects([&] { mode1_payloads(block, 1); });
        ++block[2067];
        rejects([&] { mode1_payloads(block, 0); });
    }
    check(api_version() == 2);
    const std::array<Field, 3> fields{{{0, 1, -1, true, false}, {1, 2, 0x1234, false, true},
                                       {3, 4, 0x12345678, false, false}}};
    check(relocate_fields(Bytes(7), fields) == Bytes{255, 18, 52, 120, 86, 52, 18});
    rejects([] { relocate_fields(Bytes(2), std::array<Field, 1>{{{1, 2, 0, false, true}}}); });
    rejects([] { relocate_fields(Bytes(2), std::array<Field, 1>{{{0, 1, 128, true, false}}}); });
    const Bytes reference(3 * 4096 + 1);
    Bytes changed = reference;
    changed[8191] = changed[8192] = changed.back() = 1;
    changed.push_back(2);
    check(difference_runs(reference, changed) == std::vector<Point>{{8191, 8193}, {12288, 12290}});
    check(difference_runs(changed, reference) == difference_runs(reference, changed));
    check(difference_runs(reference, reference).empty());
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
    check(bmp.changed == 3);
    check(bmp.outside == 2);
    check(bmp.empty == std::vector<size_t>{1});
    Bytes inverse{0x7e, 0x00, 0x00, 0x00};
    bmp = verify_bitmap({pixels, 4, false, true}, Bitmap{inverse, 4, false, false},
                        9, 1, 1, 1, {});
    check(bmp.changed == 0);
    check(bmp.outside == 0);
    auto stats = pcm_stats(Bytes{0,0,0,128, 0,0,0,128, 0,0,0,128, 0,0,0,128}, 4);
    check(stats.high == 1);
    check(stats.low == 0);
    check(stats.peak == 2147483648);
    check(stats.full == 4);
    rejects([] { pcm_stats(Bytes{0}, 3); });
    rejects([] { pcm_stats({}, 0); });
    rejects([] { decode_planar(Bytes(12)); });
    rejects([] { compare({}, {}, SIZE_MAX, 2, {}, {}); });
    rejects([] { compare(Bytes{1}, Bytes{0}, 1, 1, {}, {}); });
    rejects([&] { verify_bitmap({pixels, 0, false, true}, {}, 9, 1, 1, 1, {}); });
    rejects([&] { verify_bitmap({pixels, 4, false, true}, {}, 9, 1, 1, 1,
                                 std::array<Point, 1>{{{SIZE_MAX, 0}}}); });
    for (auto width : {2u, 3u, 4u}) rejects([&] { pcm_stats(Bytes{1}, width); });
    const Bitmap image{pixels, 4, false, true};
    rejects([&] { verify_bitmap(image, {}, 0, 1, 1, 1, {}); });
    rejects([&] { verify_bitmap(image, {}, 9, 0, 1, 1, {}); });
    rejects([&] { verify_bitmap(image, {}, 9, 2, 1, 1, {}); });
    for (auto [gw, gh] : std::array<Point, 4>{{{0, 1}, {1, 0}, {10, 1}, {1, 2}}})
        rejects([&] { verify_bitmap(image, {}, 9, 1, gw, gh, std::array<Point, 1>{{{0, 0}}}); });
    rejects([&] { verify_bitmap(image, {}, 9, 1, 1, 1, std::array<Point, 1>{{{0, 1}}}); });
    rejects([] { compare({}, {}, 0, 1, {}, {}); });
    rejects([] { compare({}, {}, 1, 0, {}, {}); });
    rejects([] { compare({}, {}, 1, 1, {}, {}); });
    rejects([] { compare(Bytes{0}, {}, 1, 1, {}, {}); });
    const std::array<uint32_t, 257> large{};
    rejects([&] { compare(Bytes{0}, Bytes{0}, 1, 1, large, {}); });
    rejects([&] { compare(Bytes{0}, Bytes{0}, 1, 1, {}, large); });
    rejects([&] { compare(Bytes{0}, Bytes{0}, 1, 1, std::span(large).first(1), {}); });
    Bytes raw(4 * 0x8000);
    raw[0] = 0x80;
    raw[3 * 0x8000 + 31999] = 1;
    auto frame = decode_planar(raw);
    check(frame.front() == 1);
    check(frame.back() == 8);
    std::array<uint32_t, 2> same{5, 5};
    auto diff = compare(Bytes{0}, Bytes{1}, 1, 1, same, same);
    check(diff[0].count == 1);
    check(diff[1].count == 0);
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
    check(decompress(Bytes{1, 'A', 0xff}, 1, p) == Bytes{'A'});
    rejects([&] { decompress(Bytes{1}, 1, p); });
    for (const Lzss bad : {Lzss{8192, 18, 3}, Lzss{2, 18, 3, 2}, Lzss{2, 18, 3, 0, 0, 3},
                           Lzss{2, 1, 0}, Lzss{2, 2, 3}, Lzss{2, 19, 3}, Lzss{2, SIZE_MAX, SIZE_MAX}})
        rejects([&] { compress({}, bad); });
    p.n = 0;
    rejects([&] { compress(Bytes{1}, p); });
}
