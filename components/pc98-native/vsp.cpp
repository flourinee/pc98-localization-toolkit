// SPDX-License-Identifier: GPL-2.0-only
#include "core.hpp"
#include <algorithm>
#include <stdexcept>

namespace pc98 {
namespace {
void geometry(size_t w, size_t h) {
    if (!w || w%8 || w > 640 || !h || h > 480) throw std::invalid_argument("unsupported VSP geometry");
}
}

Bytes vsp_decode(View raw, size_t w, size_t h) {
    geometry(w, h);
    Bytes pixels(w*h);
    std::array<Bytes, 4> columns;
    for (auto& plane : columns) plane.resize(h);
    size_t pos = 0;
    auto read = [&]() {
        if (pos == raw.size()) throw std::invalid_argument("truncated image data");
        return raw[pos++];
    };
    for (size_t x = 0; x < w; x += 8) {
        for (size_t p = 0; p < 4; ++p) {
            auto& column = columns[p]; // Op 0 keeps the prior column in place.
            size_t y = 0;
            while (y < h) {
                auto op = read();
                bool invert = false;
                while (op == 6) { invert = true; op = read(); }
                if (op >= 7) {
                    column[y++] = op == 7 ? read() : op;
                    continue;
                }
                const size_t count = (read()+1) * (op == 2 ? 2 : 1);
                if (count > h-y) throw std::invalid_argument("VSP run crosses column");
                if (op == 1 || op == 2) {
                    Byte a = read(), b = op == 2 ? read() : a;
                    for (size_t i = 0; i < count; ++i) column[y+i] = i%2 ? b : a;
                } else if (op) {
                    const size_t other = op-3;
                    if (other >= p) throw std::invalid_argument("VSP copy requires external decoder state");
                    for (size_t i = y; i < y+count; ++i) column[i] = columns[other][i] ^ (invert ? 255 : 0);
                }
                y += count;
            }
            for (size_t row = 0; row < h; ++row)
                for (unsigned i = 0; i < 8; ++i)
                    pixels[row*w+x+i] |= ((column[row] >> (7-i)) & 1) << p;
        }
    }
    return pixels;
}

Bytes vsp_encode(View pixels, size_t w, size_t h) {
    geometry(w, h);
    if (pixels.size() != w*h) throw std::invalid_argument("invalid VSP pixels");
    Bytes out;
    std::array<Bytes, 4> columns;
    for (auto& plane : columns) plane.resize(h);
    Bytes next(h);
    for (size_t x = 0; x < w; x += 8)
        for (size_t p = 0; p < 4; ++p) {
            for (size_t y = 0; y < h; ++y) {
                Byte value = 0;
                for (size_t i = 0; i < 8; ++i)
                    value |= ((pixels[y*w+x+i] >> p) & 1) << (7-i);
                next[y] = value;
            }
            auto& col = columns[p];
            Byte op = 255;
            if (col == next) op = 0;
            else for (size_t k = 0; k < p; ++k)
                if (columns[k] == next) { op = static_cast<Byte>(3+k); break; }
            col.swap(next);
            if (h >= 2 && op != 255) {
                for (size_t y = 0; y < h; y += 256) {
                    out.push_back(op);
                    out.push_back(static_cast<Byte>(std::min<size_t>(256, h-y)-1));
                }
            } else if (h >= 6 && h%2 == 0 && col[0] != col[1] &&
                       std::equal(col.begin()+2, col.end(), col.begin())) {
                out.insert(out.end(), {2, static_cast<Byte>(h/2-1), col[0], col[1]});
            } else {
                for (size_t y = 0; y < h;) {
                    const Byte v = col[y];
                    size_t n = 1;
                    while (n < 256 && y+n < h && col[y+n] == v) ++n;
                    if (n >= 3) out.insert(out.end(), {1, static_cast<Byte>(n-1), v});
                    else for (size_t i = 0; i < n; ++i) {
                        if (v < 8) out.push_back(7);
                        out.push_back(v);
                    }
                    y += n;
                }
            }
        }
    return out;
}
} // namespace pc98
