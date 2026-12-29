// SPDX-License-Identifier: GPL-2.0-only
#include "core.hpp"
#include <stdexcept>

namespace pc98 {
Bytes qnt_transform(View data, size_t w, size_t h, size_t channels, bool encode) {
    check_raster(w, h);
    if (channels != 1 && channels != 3) throw std::invalid_argument("invalid QNT channels");
    const size_t size = w * h * channels;
    const size_t packed = channels == 1 ? size : ((w+1) & ~size_t{1}) * ((h+1) & ~size_t{1}) * 3;
    if (data.size() != (encode ? size : packed)) throw std::invalid_argument("invalid QNT plane length");
    Bytes pixels(size);
    // The padded cells in each BGR block are column-major. They have no predictor state.
    auto reorder = [&](View src, Bytes& dst) {
        size_t pos = 0;
        for (size_t c : {2, 1, 0})
            for (size_t y = 0; y < h; y += 2)
                for (size_t x = 0; x < w; x += 2)
                    for (size_t k = 0; k < 4; ++k, ++pos) {
                        const auto xx = x + k/2, yy = y + k%2;
                        if (xx >= w || yy >= h) continue;
                        const auto idx = (yy*w + xx)*3 + c;
                        if (encode) dst[pos] = src[idx];
                        else dst[idx] = src[pos];
                    }
    };
    if (!encode && channels == 3) reorder(data, pixels);
    const size_t pitch = w * channels;
    const View source = encode || channels == 1 ? data : View(pixels);
    const View base = encode ? data : View(pixels);
    for (size_t i = 0; i < size; ++i) {
        if (i < channels) pixels[i] = source[i];
        else {
            const auto pred = i < pitch ? base[i-channels] : i%pitch < channels ? base[i-pitch] :
                (base[i-channels] + base[i-pitch]) / 2;
            pixels[i] = static_cast<Byte>(pred - source[i]);
        }
    }
    if (!encode || channels == 1) return pixels;
    Bytes out(packed);
    reorder(pixels, out);
    return out;
}
} // namespace pc98
