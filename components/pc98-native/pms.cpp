// SPDX-License-Identifier: GPL-2.0-only
#include "core.hpp"
#include <algorithm>
#include <stdexcept>

namespace pc98 {
void check_raster(size_t w, size_t h) {
    if (!w || !h || w > 16777216 / h) throw std::invalid_argument("invalid or oversized raster");
}

namespace {
size_t pitch(size_t w, size_t h, size_t stride) {
    check_raster(w, h);
    if (stride != 1 && stride != 2) throw std::invalid_argument("invalid PMS stride");
    return w*stride;
}
}

Bytes pms_decode(View data, size_t w, size_t h, size_t stride) {
    const auto line = pitch(w, h, stride);
    Bytes out(line*h);
    size_t cursor = 0;
    auto take = [&](size_t n) {
        if (n > data.size()-cursor) throw std::invalid_argument("truncated image data");
        auto run = data.subspan(cursor, n);
        cursor += n;
        return run;
    };
    auto read = [&]() { return take(1)[0]; };
    for (size_t pos = 0; pos < out.size();) {
        const auto remaining = line - pos%line;
        auto emit = [&](View run, size_t count) {
            if (count*run.size() > remaining) throw std::invalid_argument("PMS run crosses a row");
            for (size_t i = 0; i < count; ++i) {
                std::copy(run.begin(), run.end(), out.begin()+pos);
                pos += run.size();
            }
        };
        const Byte op = read();
        if (op < 248) {
            out[pos++] = op;
            if (stride == 2) out[pos++] = read();
        } else if (op >= 254) {
            const size_t length = (read()+4-stride)*stride;
            const size_t back = (256-op)*line;
            if (pos < back) throw std::invalid_argument("PMS row copy underflow");
            if (length > remaining) throw std::invalid_argument("PMS row copy overflow");
            emit(View(out).subspan(pos-back, length), 1);
        } else if (op >= 252) {
            const size_t units = 254-op;
            const auto n = read()+6-units-stride;
            emit(take(units*stride), n);
        } else if (stride == 2 && op >= 250) {
            if (pos < line || (op == 250 ? remaining == 2 : pos%line == 0))
                throw std::invalid_argument("PMS diagonal copy outside previous row");
            const size_t start = op == 250 ? pos-line+2 : pos-line-2;
            emit(View(out).subspan(start, 2), 1);
        } else if (stride == 2 && op == 249) {
            const size_t n = read()+1;
            const unsigned base = read();
            const unsigned shared = ((base & 7) << 2) | ((base & 224) << 8) | ((base & 24) << 6);
            const auto run = take(n);
            if (n*2 > remaining) throw std::invalid_argument("PMS run crosses a row");
            for (const auto v : run) {
                const auto word = shared | (v & 3) | ((v & 192) << 5) | ((v & 60) << 3);
                out[pos++] = static_cast<Byte>(word);
                out[pos++] = static_cast<Byte>(word >> 8);
            }
        } else emit(take(stride), 1);
    }
    return out;
}

Bytes pms_encode(View data, size_t w, size_t h, size_t stride) {
    const auto line = pitch(w, h, stride);
    if (data.size() != line*h) throw std::invalid_argument("invalid PMS plane length");
    Bytes out;
    auto equal = [&](size_t i, size_t j, size_t n) {
        return std::equal(data.begin()+i, data.begin()+i+n, data.begin()+j);
    };
    auto append = [&](size_t i, size_t n) { out.insert(out.end(), data.begin()+i, data.begin()+i+n); };
    for (size_t pos = 0; pos < data.size();) {
        const size_t left = line - pos%line;
        const size_t start = pos;
        // The first acceptable match wins. Trying a longer match first changes encoded bytes.
        for (size_t prior = 1; prior <= 2 && prior*line <= pos; ++prior) {
            const auto bias = 4-stride;
            const auto limit = std::min(left/stride, bias+255);
            size_t n = 0;
            while (n < limit && equal(pos+n*stride, pos+n*stride-prior*line, stride)) ++n;
            if (n >= bias) {
                out.push_back(static_cast<Byte>(256-prior));
                out.push_back(static_cast<Byte>(n-bias));
                pos += n*stride;
                break;
            }
        }
        if (pos != start) continue;
        for (size_t words = 1; words <= 2; ++words) {
            const auto size = words*stride;
            const auto bias = 6-words-stride;
            const auto limit = std::min(left/size, bias+255);
            size_t n = 1;
            while (n < limit && equal(pos, pos+n*size, size)) ++n;
            if (n >= bias) {
                out.push_back(static_cast<Byte>(254-words));
                out.push_back(static_cast<Byte>(n-bias));
                append(pos, size);
                pos += n*size;
                break;
            }
        }
        if (pos == start) {
            if (data[pos] >= 248) out.push_back(248);
            append(pos, stride);
            pos += stride;
        }
    }
    return out;
}
} // namespace pc98
