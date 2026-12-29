// SPDX-License-Identifier: GPL-2.0-only
#pragma once
#include <array>
#include <meta>
#include <string_view>
#include <pybind11/pybind11.h>

// Compiler-only metadata: members remain in declaration order, no ABI offsets
// or raw struct representations cross the Python boundary.
namespace pc98 {
template<class T>
consteval auto members() {
    return std::define_static_array(std::meta::nonstatic_data_members_of(
        ^^T, std::meta::access_context::current()));
}

template<class T>
T from_tuple(const pybind11::tuple& row) {
    if (row.size() != members<T>().size()) throw pybind11::value_error("invalid parameter count");
    T result{};
    std::size_t index = 0;
    template for (constexpr auto m : members<T>()) {
        result.[:m:] = row[index++].cast<decltype(result.[:m:])>();
    }
    return result;
}

template<class T>
consteval auto field_names() {
    std::array<std::string_view, members<T>().size()> names{};
    std::size_t index = 0;
    template for (constexpr auto m : members<T>()) {
        names[index++] = std::meta::identifier_of(m);
    }
    return names;
}
} // namespace pc98
