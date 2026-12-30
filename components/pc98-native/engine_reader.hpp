// SPDX-License-Identifier: GPL-2.0-only
#pragma once
#include "core.hpp"
#include <algorithm>
#include <stdexcept>
#include <string>
#include <string_view>

namespace pc98::engines {
using std::string_view;
using Number = std::optional<size_t>;

struct Boundary {
    size_t offset, length;
    string_view kind;
    Number opcode, target;
};
// All offsets are relative to the supplied input. No unaligned native struct loads.
struct Reader {
    View data;
    size_t pos;
    std::vector<Boundary> rows;
    void require(bool ok, string_view message) const {
        if (!ok) throw std::invalid_argument(std::string(message) + " at byte " + std::to_string(pos));
    }
    size_t take(size_t n) {
        require(n <= data.size()-pos, "truncated record");
        pos += n;
        return pos-n;
    }
    Byte byte() { return data[take(1)]; }
    size_t word(bool big = false) {
        const size_t p = take(2);
        return big ? data[p]*256u + data[p+1] : data[p] + data[p+1]*256u;
    }
    size_t dword() {
        const auto lo = word();
        return lo + (word() << 16);
    }
    void terminated(Byte mark = 0) {
        while (byte() != mark) {}
    }
    void emit(size_t start, string_view kind, Number op = {}, Number target = {}) {
        require(rows.size() < 262144, "record budget exceeded");
        rows.push_back({start, pos-start, kind, op, target});
    }
    bool more() const { return pos < data.size(); }
};

} // namespace pc98::engines
