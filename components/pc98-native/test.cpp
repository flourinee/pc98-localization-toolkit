// SPDX-License-Identifier: GPL-2.0-only
#include "core.hpp"
#include <stdexcept>

using namespace pc98;

void check(bool ok) {
    if (!ok) throw std::runtime_error("core test failed");
}

int main() {
    check(api_version() == 1);
}
