// SPDX-License-Identifier: GPL-2.0-only
#pragma once
#include "reflected.hpp"
#include "engine_reader.hpp"
#include "ayayo.hpp"
#include "scenario.hpp"

namespace pc98::engines {
struct Profile {
    string_view id, input, evidence;
};
constexpr Profile catalog[] = {
    {"adviz3", "script", "CS:22B9/2415, table 2314"},
    {"adv98v", "MES", "adv98v-mes-text-v2"},
    {"cinema", "ST", "sub_11D51"},
    {"nsg", "CMF dialogue slot", "003A/004F + 0003"},
    {"adl98", "decoded EDT", "sub_15791/sub_14BDB"},
    {"yj", "TXB", "0x1D421"},
    {"pssr", "SEL", "POSINT.COM plane reader"},
    {"ayayo1", "BASIC program", "BLOAD script records, KAN OBJ+0307"},
    {"ayayo2", "MES", "AYA2 load module +0BE5"},
    {"ayayo3", "MES", "AYA3 load module +2304"},
    {"ayayo4", "A4E", "A4.EXE +09DF/1D60"},
    {"ayayo5", "TDH", "VSPK.EXE +3DCD/5790/57EE"},
    {"cinema-list", "STORY / SCENARIO DAT", "CP932 NUL list and DOS EOF"},
    {"cinema-htext", "HTEXT.TBL followed by HTEXT.DAT", "HTEXT bit offsets, 11-bit output lengths"},
    {"nsg-mdr", "MDR", "NSG sequential VM"},
    {"nsg-init", "CMF init", "NSG init table 00..25"},
    {"nsg-roots", "CMF root table", "NSG init 1C"},
    {"nsg-event", "CMF event instruction", "NSG event table 00..7E"},
    {"pssr-msd", "MSD", "POS.EXE message controls"},
    {"pssr-staff", "STAFF.TXT", "POS staff line timing"},
    {"yj-sc", "AnmScenario V1.0", "30AD5/30EAC"},
    {"yj-ins", "EasyInstall V1.0", "13547/1389D"},
    {"adl98-op", "decoded EDT script", "15891..159C4"},
};

inline void cinema(Reader& r) {
    r.take(16);
    r.emit(0, "header");
    for (size_t i = 0; i < 8; ++i) {
        auto p = r.pos;
        r.terminated();
        r.emit(p, "header_string");
    }
    if (auto n = r.data[11]) r.emit(r.take(n), "skip");
    for (size_t i = 0; i < r.data[12]; ++i) {
        auto p = r.take(1);
        r.terminated();
        r.terminated();
        r.emit(p, "character");
    }
    if (auto n = r.data[13]) r.emit(r.take(n*10), "table10");
    if (auto n = r.data[14]) r.emit(r.take(n*2), "table2");
    for (;;) {
        const auto p = r.pos;
        auto op = r.byte();
        switch (op) {
        case 0: r.emit(p, "end", op); return;
        case 1: r.take(2); r.terminated(); break;
        case 2:
            for (int n = r.byte(); n > 0; --n) { r.terminated(); r.take(2); }
            break;
        case 3: r.take(2); break;
        case 4: r.terminated(); break;
        default: r.require(false, "unknown ST opcode");
        }
        r.emit(p, "command", op);
    }
}

inline void adviz(Reader& r) {
    constexpr auto arity = [] {
        std::array<int, 128> args{};
        args.fill(-1);
        for (auto i : {0x1e,0x4c,0x4d,0x6f}) args[i] = 0;
        for (auto i : {0x12,0x1a,0x1c,0x3a,0x3c,0x46,0x48,0x4a,0x4b,0x4f,0x50,0x56,0x62,0x68}) args[i] = 1;
        for (auto i : {0x36,0x38,0x70,0x71,0x72,0x73}) args[i] = 2;
        for (auto i : {0x32,0x44,0x5c,0x6a}) args[i] = 3;
        for (auto i : {0x24,0x26,0x28,0x55}) args[i] = 4;
        for (auto i : {0x3e,0x4e,0x5a,0x5b,0x5e,0x5f}) args[i] = 6;
        for (auto i : {0x20,0x22,0x59,0x5d,0x6e}) args[i] = 7;
        args[0x54] = 8;
        return args;
    }();
    auto expression = [&]() -> std::optional<int> {
        for (int i = 0; ; ++i) {
            r.require(i <= 512, "ADVIZ expression too long");
            auto tag = r.byte();
            r.require(tag >= 0x80 && tag != 0xff, "invalid ADVIZ operand");
            auto kind = tag & 0xbf;
            bool small = kind == 0x84 || (tag & 2);
            int value = small ? r.byte() : r.word();
            if (!(tag & 0x40)) {
                if (i || (kind != 0x80 && kind != 0x82 && kind != 0x88)) return {};
                return small ? static_cast<int8_t>(value) : static_cast<int16_t>(value);
            }
        }
    };
    while (r.more()) {
        const auto p = r.pos;
        auto op = r.data[p];
        if (op >= 0x80 && op != 0xff) {
            expression();
            r.emit(p, "expression", op);
            continue;
        }
        r.take(1);
        Number dest;
        if (op == 0xff) { r.emit(p, "end", op); continue; }
        if (op == 0x58) { r.terminated(); r.emit(p, "text", op); continue; }
        if (arity[op] >= 0) {
            for (int i = 0; i < arity[op]; ++i) expression();
        } else if (op == 0x10 || op == 0x14 || op == 0x15) {
            expression();
            dest = r.word();
        } else if (op == 0x40 || op == 0x30 || op == 0x41) {
            if (op == 0x40) expression();
            r.take(3);
        } else if (op == 0x34) {
            while (r.more() && r.data[r.pos] != 0x35)
                for (int i = 0; i < 8; ++i) expression();
            r.take(1);
        } else if (op == 0x60 || op == 0x64 || op == 0x6c) {
            if (op != 0x6c) expression();
            for (;;) {
                auto value = expression();
                r.require(value.has_value(), "dynamic ADVIZ list");
                if (*value < 0) break;
                for (int i = 0; i < 4; ++i) expression();
            }
            expression();
        } else r.require(false, "unknown ADVIZ opcode");
        r.emit(p, "instruction", op, dest);
    }
}

inline void adv98(Reader& r) {
    auto expr = [&] {
        auto tag = r.byte();
        r.require(tag >= 0x23 && tag <= 0x2c, "expected MES expression");
        r.take(tag <= 0x27 ? 0 : tag == 0x28 ? 1 : 2);
    };
    while (r.more()) {
        auto p = r.pos;
        auto op = r.byte();
        string_view kind = "control";
        size_t code = op;
        if (op == 0x21) { r.terminated(); kind = "literal_block"; }
        else if (op == 0x22) { r.terminated(0x22); kind = "quoted"; }
        else if (op >= 0x2d && op <= 0x7f) kind = "kana";
        else if ((op >= 0x81 && op <= 0x9f) || (op >= 0xe0 && op <= 0xfc)) {
            const auto trail = r.byte();
            r.require(trail >= 0x40 && trail <= 0xfc && trail != 0x7f, "invalid MES trail");
            code = op*256u + trail;
            if (code != 0x816f && code != 0x8170 && code != 0x8190 && code != 0x8197) kind = "sjis_pair";
        } else if (op <= 0x1f || op == 0xb2 || op == 0xb3 || op == 0xbc || op == 0xbd) r.take(1);
        else if (op == 0xb4) r.take(2);
        else if (op == 0xb5 || op == 0xb9 || op == 0xbb) { expr(); r.take(1); }
        else if (op == 0xb6) {
            if (r.byte() == 0x22) r.terminated(0x22);
            else expr();
        } else if (op == 0xd0 && r.data.size()-r.pos >= 2 &&
                   (r.data[r.pos] | 32) == 's' && (r.data[r.pos+1] | 32) == 'e') r.take(2);
        else if (op >= 0x23 && op <= 0x2c) { r.pos = p; expr(); kind = "expression"; }
        else if (op == 0xff && r.more() && r.data[r.pos] >= 0xfe) code = 0xff00 + r.byte();
        else if (op < 0xa6 || op > 0xd8) kind = "unknown";
        r.emit(p, kind, code);
    }
}

inline void txb(Reader& r) {
    for (;;) {
        auto p = r.pos;
        auto actor = r.byte();
        if (actor == 255) { r.emit(p, "end", actor); return; }
        auto mode = r.byte();
        r.take(1);
        size_t size = r.word();
        r.require(size && size <= 512, "invalid TXB payload size");
        r.take(size);
        const auto end=r.data.begin()+r.pos;
        r.require(std::find(end-size,end,255)==end-1, "missing or early TXB terminator");
        r.emit(p, "actor_record", mode);
    }
}

inline void edt(Reader& r) {
    const auto base = r.word(true);
    r.require(base >= 2 && base%2 == 0 && base < r.data.size() && r.data.size() <= 65536, "invalid EDT code base");
    r.emit(0, "code_base", {}, base);
    while (r.pos < base) {
        auto p = r.pos;
        auto dest = base + r.word(true);
        r.require(dest < r.data.size(), "EDT target outside code");
        r.emit(p, "entry", {}, dest);
    }
    r.take(r.data.size()-base);
    r.emit(base, "code");
}

inline void cmf(Reader& r) {
    auto p = r.pos;
    auto op = r.word();
    r.require(op == 0x3a || op == 0x4f, "expected CMF dialogue slot");
    r.take(2);
    r.require(r.word() == p+10 && r.word() == 3, "invalid CMF dialogue link");
    auto end = r.word();
    r.require(end >= p+12 && end <= r.data.size(), "invalid CMF jump target");
    r.take(end-r.pos);
    r.require(!r.data[end-1] && !r.data[end-2], "missing CMF double terminator");
    r.emit(p, "dialogue_slot", op, end);
}

inline void sel(Reader& r) {
    const size_t width = r.byte();
    const size_t height = r.word();
    r.require(width && height, "invalid SEL dimensions");
    r.emit(0, "header");
    size_t planes = 0;
    while (r.more()) {
        r.require(planes < 4, "too many SEL planes");
        auto start = r.pos;
        size_t total = 0;
        while (const size_t op = r.byte()) {
            const auto left = height - total%height;
            size_t n;
            if (op <= 0xc8) {
                n = (op-1)%40 + 1;
                auto group = (op-1)/40;
                if (group == 2) r.take(1);
                if (group == 3) r.require(left != height, "SEL prior row missing");
                if (group == 4) r.take(2);
            } else if (op >= 0xf1 && op <= 0xf3) {
                r.require(op-0xf1 < planes, "SEL source plane missing");
                n = r.byte();
                if (!n) n = left;
            } else { n = op-0xc8; r.take(n); }
            r.require(total < width*height && n <= left, "SEL run crosses column");
            total += n;
        }
        r.require(total == width*height, "incomplete SEL plane");
        r.emit(start, "plane");
        ++planes;
    }
    r.require(planes == 1 || planes == 3 || planes == 4, "invalid SEL plane count");
}

inline std::vector<Boundary> parse(string_view id, View data, size_t offset) {
    Reader r{data, 0, {}};
    if (id == "nsg") { r.take(offset); cmf(r); return std::move(r.rows); }
    if (id == "nsg-event" || id == "nsg-roots") {
        r.take(offset);
        if (id == "nsg-event") nsg_event(r);
        else nsg_roots(r);
        return std::move(r.rows);
    }
    r.require(!offset, "offset applies only to CMF slots");
    if (id == "cinema") cinema(r);
    else if (id == "adviz3") adviz(r);
    else if (id == "adv98v") adv98(r);
    else if (id == "yj") txb(r);
    else if (id == "adl98") edt(r);
    else if (id == "pssr") sel(r);
    else if (id == "ayayo1") basic_lines(r);
    else if (id == "ayayo2" || id == "ayayo3") ayayo_mes(r, id == "ayayo3");
    else if (id == "ayayo4") ayayo_blocks(r);
    else if (id == "ayayo5" || id == "cinema-htext") prefix_messages(r, id == "ayayo5");
    else if (id == "cinema-list") cinema_list(r);
    else if (id == "nsg-mdr") mdr(r);
    else if (id == "nsg-init") nsg_init(r);
    else if (id == "pssr-msd") msd(r);
    else if (id == "pssr-staff") staff(r);
    else if (id == "yj-sc" || id == "yj-ins") yj_scenario(r, id == "yj-sc");
    else if (id == "adl98-op") adl_script(r);
    else r.require(false, "unknown engine");
    r.require(!r.more(), "trailing bytes");
    return std::move(r.rows);
}

// Derive the Python field names and values from the same compiler metadata.
template<class T>
pybind11::dict record(const T& value) {
    pybind11::dict result;
    template for (constexpr auto m : members<T>())
        result[pybind11::str(std::meta::identifier_of(m))] = pybind11::cast(value.[:m:]);
    return result;
}
} // namespace pc98::engines
