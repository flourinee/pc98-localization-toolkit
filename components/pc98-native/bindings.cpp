// SPDX-License-Identifier: GPL-2.0-only
#include "core.hpp"
#include <pybind11/pybind11.h>
#include <pybind11/stl.h>

namespace py = pybind11;
using namespace pc98;

PYBIND11_MODULE(_pc98_native, m) {
    m.attr("API_VERSION") = api_version();
}
