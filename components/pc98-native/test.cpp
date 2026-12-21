// SPDX-License-Identifier: GPL-2.0-only
#include "core.hpp"
#include <stdexcept>

using namespace pc98;

void check(bool ok) {
    if (!ok) throw std::runtime_error("core test failed");
}

int main() {
    check(api_version() == 1);
    Lzss p{4096, 18, 3, 4078, 1, 2, 0, false, false};
    check(compress(Bytes(19, 'A'), p) == Bytes({1, 'A', 0, 15}));
    check(decompress(Bytes{1, 'A', 0, 15}, 19, p) == Bytes(19, 'A'));
    try {
        decompress(Bytes{0, 1}, 5, p);
        check(false);
    } catch (const std::invalid_argument&) {}
}
