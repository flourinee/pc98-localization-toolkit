// SPDX-License-Identifier: GPL-2.0-only
#pragma once
#include <cstdint>
#include <span>
#include <vector>

namespace pc98 {
using Byte = std::uint8_t;
using View = std::span<const Byte>;
using Bytes = std::vector<Byte>;

int api_version() noexcept;
} // namespace pc98
