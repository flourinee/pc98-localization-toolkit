// SPDX-License-Identifier: GPL-2.0-only
#include "core.hpp"
#ifdef PC98_REFLECTION
#include "reflected.hpp"
#endif
#include <pybind11/pybind11.h>
#include <pybind11/stl.h>
#ifdef PC98_REFLECTION
#include "engine_records.hpp"
#endif

namespace py = pybind11;
using namespace pc98;

// The binding accepts immutable Python bytes only. The wrapper snapshots mutable inputs.
static View view(const py::bytes& input) {
    return {reinterpret_cast<const Byte*>(PyBytes_AS_STRING(input.ptr())),
            static_cast<size_t>(PyBytes_GET_SIZE(input.ptr()))};
}

template<class F> auto compute(F fn) {
    py::gil_scoped_release release;
    return fn();
}

static py::bytes as_bytes(const Bytes& b) {
    return py::bytes(reinterpret_cast<const char*>(b.data()), b.size());
}

static int64_t field_integer(py::handle value) {
    if (!PyLong_CheckExact(value.ptr())) throw py::value_error("invalid relocation field types");
    int overflow = 0;
    const auto n = PyLong_AsLongLongAndOverflow(value.ptr(), &overflow);
    if (overflow) throw py::value_error("relocation integer overflow");
    return n;
}

static bool field_flag(py::handle value) {
    if (!PyBool_Check(value.ptr())) throw py::value_error("invalid relocation field types");
    return value.ptr() == Py_True;
}

#ifdef PC98_REFLECTION
// Reflect only the common physical fields. Logical aliases come from the ALD reader,
// and the independently opened payload is still hashed by the Python caller.
struct GarbroEntry {
    std::string name;
    std::uint64_t offset, size;
};

template<class T>
static bool entry_value(py::handle value) {
    if constexpr (std::is_same_v<T, std::string>) return PyUnicode_CheckExact(value.ptr());
    else {
        static_assert(std::is_same_v<T, std::uint64_t>);
        return PyLong_CheckExact(value.ptr());
    }
}

static void compare_garbro(const py::tuple& expected, const py::list& catalog) {
    if (expected.size() != catalog.size()) throw py::value_error("ALD entry count mismatch");
    for (size_t i = 0; i < expected.size(); ++i) {
        auto reference = expected[i];
        if (!py::isinstance<py::dict>(catalog[i])) throw py::value_error("Expected a GARbro entry");
        auto actual = py::reinterpret_borrow<py::dict>(catalog[i]);
        template for (constexpr auto member : members<GarbroEntry>()) {
            using Value = [:std::meta::type_of(member):];
            const py::str key(std::meta::identifier_of(member));
            const py::object wanted = reference.attr(key);
            const py::object supplied = actual.contains(key) ? py::object(actual[key]) : py::none();
            if (!entry_value<Value>(supplied) || !wanted.equal(supplied))
                throw py::value_error("ALD entry " + std::to_string(i) + " differs in " + key.cast<std::string>());
        }
    }
}

static Lzss params(const py::tuple& p) { return from_tuple<Lzss>(p); }
static Field field(const py::tuple& row) {
    return from_tuple<Field>(row, []<class Member>(py::handle value) {
        if constexpr (std::is_same_v<Member, bool>) return field_flag(value);
        else {
            static_assert(std::is_same_v<Member, int64_t>);
            return field_integer(value);
        }
    });
}
#else
static Lzss params(const py::tuple& p) {
    if (p.size() != 9) throw py::value_error("invalid parameter count");
    return {p[0].cast<size_t>(), p[1].cast<size_t>(), p[2].cast<size_t>(),
            p[3].cast<size_t>(), p[4].cast<size_t>(), p[5].cast<unsigned>(),
            p[6].cast<Byte>(), p[7].cast<bool>(), p[8].cast<bool>()};
}

static Field field(const py::tuple& row) {
    if (row.size() != 5) throw py::value_error("invalid field count");
    return {field_integer(row[0]), field_integer(row[1]), field_integer(row[2]),
            field_flag(row[3]), field_flag(row[4])};
}

#endif

PYBIND11_MODULE(_pc98_native, m) {
#ifdef PC98_REFLECTION
    m.attr("GARBRO_FIELDS") = py::tuple(py::cast(field_names<GarbroEntry>()));
    m.def("compare_garbro", &compare_garbro, py::arg("expected").noconvert(), py::arg("catalog").noconvert());
    m.attr("ENGINE_FIELDS") = py::tuple(py::cast(field_names<engines::Boundary>()));
    m.def("engine_catalog", [] {
        py::list result;
        for (const auto& entry : engines::catalog) result.append(engines::record(entry));
        return result;
    });
    m.def("engine_boundaries", [](const std::string& id, py::bytes raw, size_t offset) {
        const auto data = view(raw);
        auto rows = compute([&] { return engines::parse(id, data, offset); });
        py::list result;
        for (const auto& row : rows) result.append(engines::record(row));
        return result;
    }, py::arg("engine"), py::arg("data"), py::arg("offset") = 0);
    m.attr("LZSS_FIELDS") = py::tuple(py::cast(field_names<Lzss>()));
    m.attr("RELOCATION_FIELDS") = py::tuple(py::cast(field_names<Field>()));
#endif
    m.attr("STRICT_FIELDS") = true;
    m.def("qnt_decode", [](py::bytes raw, size_t w, size_t h, size_t channels) {
        auto data = view(raw);
        return as_bytes(compute([&] { return qnt_transform(data, w, h, channels, false); }));
    });
    m.def("pms_decode", [](py::bytes raw, size_t w, size_t h, size_t stride) {
        auto data = view(raw);
        return as_bytes(compute([&] { return pms_decode(data, w, h, stride); }));
    });
    m.def("vsp_decode", [](py::bytes raw, size_t w, size_t h) {
        auto data = view(raw);
        return as_bytes(compute([&] { return vsp_decode(data, w, h); }));
    });
    m.def("qnt_encode", [](py::bytes raw, size_t w, size_t h, size_t channels) {
        auto data = view(raw);
        return as_bytes(compute([&] { return qnt_transform(data, w, h, channels, true); }));
    });
    m.def("pms_encode", [](py::bytes raw, size_t w, size_t h, size_t stride) {
        auto data = view(raw);
        return as_bytes(compute([&] { return pms_encode(data, w, h, stride); }));
    });
    m.def("vsp_encode", [](py::bytes raw, size_t w, size_t h) {
        auto data = view(raw);
        return as_bytes(compute([&] { return vsp_encode(data, w, h); }));
    });
    m.def("mode1_payloads", [](py::bytes data, size_t first) {
        auto input = view(data);
        return as_bytes(compute([&] { return mode1_payloads(input, first); }));
    });
    m.def("difference_runs", [](py::bytes left, py::bytes right) {
        auto a = view(left), b = view(right);
        return compute([&] { return difference_runs(a, b); });
    });
    m.def("relocate_fields", [](py::bytes data, const py::tuple& fields) {
        auto input = view(data);
        std::vector<Field> decoded;
        decoded.reserve(fields.size());
        for (const auto& row : fields) decoded.push_back(field(row.cast<py::tuple>()));
        return as_bytes(compute([&] { return relocate_fields(input, decoded); }));
    });
    m.def("lzss_decompress", [](py::bytes src, size_t size, py::tuple values) {
        auto input = view(src);
        auto p = params(values);
        return as_bytes(compute([&] { return decompress(input, size, p); }));
    });
    m.def("lzss_compress", [](py::bytes src, py::tuple values) {
        auto input = view(src);
        auto p = params(values);
        return as_bytes(compute([&] { return compress(input, p); }));
    });
    m.def("decode_planar", [](py::bytes src) {
        auto input = view(src);
        return as_bytes(compute([&] { return decode_planar(input); }));
    });
    m.def("compare_indexed", [](py::bytes a, py::bytes b, size_t width, size_t height,
                                std::vector<uint32_t> left, std::vector<uint32_t> right) {
        auto first = view(a), second = view(b);
        auto diffs = compute([&] { return compare(first, second, width, height, left, right); });
        py::list results;
        for (auto& diff : diffs)
            results.append(py::make_tuple(diff.count, diff.count ? py::cast(diff.bounds) : py::none()));
        return results;
    });
    m.def("pcm_stats", [](py::bytes raw, unsigned width) {
        auto input = view(raw);
        auto s = compute([&] { return pcm_stats(input, width); });
        return py::make_tuple(s.count, s.nonzero, s.full, s.peak, s.high, s.low);
    });
    using Image = std::tuple<py::bytes, size_t, bool, bool>;
    m.def("verify_bitmap", [](Image rendered, std::optional<Image> original,
                              size_t width, size_t height, size_t gw, size_t gh, std::vector<Point> slots) {
        auto bitmap = [](const Image& data) -> Bitmap {
            const auto& [bytes, stride, bottom, black] = data;
            return {view(bytes), stride, bottom, black};
        };
        auto image = bitmap(rendered);
        std::optional<Bitmap> before;
        if (original) before = bitmap(*original);
        auto diff = compute([&] { return verify_bitmap(image, before, width, height, gw, gh, slots); });
        return py::make_tuple(diff.empty, diff.changed, diff.outside);
    });
    m.attr("API_VERSION") = api_version();
}
