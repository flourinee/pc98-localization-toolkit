// SPDX-License-Identifier: GPL-2.0-only
#pragma once
#include "engine_reader.hpp"
#include <set>
#include <utility>

namespace pc98::engines {
inline void basic_lines(Reader& r) {
    size_t prev = 0;
    while (r.more()) {
        const auto p = r.pos;
        if (r.data[p] == 0x1a && std::all_of(r.data.begin()+p+1, r.data.end(), [](Byte b){ return !b; })) {
            r.take(r.data.size()-p);
            r.emit(p, "eof");
            return;
        }
        const auto size = r.word();
        const auto line = r.word();
        r.require(size >= 5 && line > prev, "invalid BASIC line");
        r.take(size-4);
        r.require(!r.data[r.pos-1], "unterminated BASIC line");
        r.emit(p, "line", line);
        prev = line;
    }
    r.require(false, "missing BASIC EOF");
}

inline void ayayo_mes(Reader& r, bool third) {
    const size_t end = r.data.size();
    r.require(end <= 65535, "MES exceeds 16-bit addresses");
    std::vector<bool> starts(end), animation(end);
    std::vector<size_t> jumps, frames;
    for (;;) {
        const auto p = r.pos;
        const auto op = r.byte();
        starts[p] = true;
        const auto next = r.word();
        r.require(r.pos <= next && next <= end, "invalid MES link");
        const size_t size = next-r.pos;
        string_view kind = "instruction";
        if (!op) {
            r.require(!size && next == end, "misplaced MES end");
            r.emit(p, "end", op, next);
            break;
        }
        if (third && op == 0x13) {
            const auto count = r.byte();
            for (size_t i=0; i<count; ++i) {
                frames.push_back(r.word());
                r.take(1);
            }
            r.require(r.pos<=next, "MES animation table exceeds record");
            std::fill(animation.begin()+r.pos, animation.begin()+next, true);
            kind = "animation";
        } else if (op == (third ? 0x1a : 0x26)) {
            const auto count = r.byte();
            r.require(1+count*2 == size, "invalid MES target count");
            for (size_t i=0; i<count; ++i) jumps.push_back(r.word());
            kind = "targets";
        } else if (op == (third ? 0x1c : 0x7c)) {
            r.require(size == 2, "invalid MES jump");
            jumps.push_back(r.word());
            kind = "jump";
        } else if (op == (third ? 0x1d : 0x7e) && size == 3 && r.data[r.pos] == (third ? 0 : 3)) {
            r.take(1);
            jumps.push_back(r.word());
            kind = "conditional";
        } else if (op == (third ? 0x19 : 0x3f)) {
            const auto n = r.byte();
            r.require(r.pos <= next && std::count(r.data.begin()+r.pos, r.data.begin()+next, 0) == n &&
                      (!n || !r.data[next-1]), "invalid MES menu");
            kind = "menu";
        } else if (op == (third ? 0x16 : 0x5f) ||
                   (third ? (op <= 9 || op == 0x2a) : (op >= 0x2f && op <= 0x33))) {
            const bool speaker = op == (third ? 0x16 : 0x5f);
            if (speaker) r.take(third ? 2 : 3);
            r.require(r.pos < next && r.data[next-1] == 0 &&
                      std::find(r.data.begin()+r.pos, r.data.begin()+next, 0)==r.data.begin()+next-1,
                      "invalid MES string");
            kind = speaker ? "speaker" : "text";
        }
        r.require(next < end, "missing MES end");
        r.take(next-r.pos);
        r.emit(p, kind, op, next);
    }
    for (auto a : jumps) r.require(a < end && starts[a], "MES jump outside instructions");
    for (auto a : frames) r.require(a < end && animation[a], "MES animation reference outside payload");
}

inline void ayayo_blocks(Reader& r) {
    // Operand lengths exclude the opcode and the final zero. Negative cells have separate parsers.
    constexpr int sizes[] = {
        0,-1,1,1,8,-1,-1,-1,1,1,1,8,-1,3,6,1,
        0,3,-1,0,0,2,4,48,1,-1,-1,-1,0,4,-1,-1,
        1,-1,0,1,0,0,1,2,1
    };
    std::set<size_t> starts;
    std::vector<size_t> jumps;
    size_t choices = 0;
    r.require(r.more(), "empty A4E");
    while (r.more()) {
        auto block = r.pos;
        starts.insert(block);
        r.require(r.byte() == 0x21, "missing A4E block");
        const auto size = r.word();
        r.require(!r.byte() && size <= r.data.size()-r.pos, "A4E block size");
        const auto end = r.pos+size;
        r.emit(block, "block", 0x21, end);
        auto str = [&](size_t limit) {
            auto a = r.pos;
            while (r.pos < end && r.data[r.pos]) ++r.pos;
            r.require(r.pos < end && r.pos-a <= limit, "invalid A4E string");
            r.take(1);
        };
        while (r.pos < end) {
            auto p = r.pos;
            starts.insert(p);
            const auto op = r.byte();
            string_view kind = "instruction";
            Number dest;
            if (op==5 || op==6 || op==7) {
                if (op!=5) r.take(1);
                str(op==6 ? 65535 : 1023);
                if (op==6) r.take(1);
                kind = op==6 ? "speaker" : "text";
            } else if (op==0x0c || op==0x19) {
                str(10);
                if (op==0x19) r.take(4);
                kind = "resource";
            } else if (op==0x12) {
                r.take(2);
                r.take(r.word());
                kind = "animation";
            } else if (op==0x1a) {
                r.require(!choices, "unpaired A4E menu");
                while (r.pos<end && r.data[r.pos]) {
                    r.require(++choices<=16, "too many choices");
                    str(32);
                }
                kind = "menu";
            } else if (op==0x1b) {
                r.require(choices>0, "missing A4E menu");
                for (size_t i=0;i<choices;++i) jumps.push_back(r.dword());
                choices = 0;
                kind = "targets";
            } else if (op==0x1d) {
                dest = r.dword();
                jumps.push_back(*dest);
                kind = "jump";
            } else {
                r.require(op<std::size(sizes) && sizes[op]>=0, "unknown A4E opcode");
                r.take(sizes[op]);
            }
            r.require(r.pos<end && r.byte()==0, "A4E instruction delimiter");
            r.emit(p,kind,op,dest);
        }
    }
    r.require(!choices, "unpaired A4E menu");
    for (auto a : jumps) r.require(starts.contains(a), "A4E jump outside instructions");
}

struct PrefixBits {
    Reader& r;
    size_t bit;
    size_t take(unsigned count) {
        size_t v = 0;
        while (count--) {
            r.require(bit/8 < r.data.size(), "truncated prefix stream");
            v = 2*v+((r.data[bit/8]>>(7-bit%8))&1);
            ++bit;
        }
        return v;
    }
};

// Both consumers use MSB-first preorder trees. Tree alignment differs at an exact byte boundary.
inline void prefix_messages(Reader& r, bool tdh) {
    const size_t header = tdh ? r.dword() : 0;
    if (tdh) r.emit(0, "header");
    const auto first = r.pos;
    const auto n = r.word();
    r.require(n>0 && n<=4096 && (!tdh || n>1), "invalid symbol count");
    std::vector<size_t> widths;
    for (size_t i=0;i<n;++i) widths.push_back(r.word()>255 ? 2 : 1);
    r.emit(first,"dictionary");
    PrefixBits bits{r, r.pos*8};
    std::vector<std::array<size_t,2>> nodes;
    std::vector<bool> seen(n);
    auto visit = [&](auto&& self, size_t depth) -> size_t {
        r.require(depth<64, "prefix tree too deep");
        if (!bits.take(1)) {
            const auto symbol = bits.take(16);
            r.require(symbol<n && !seen[symbol], "invalid or duplicate prefix leaf");
            seen[symbol]=true;
            return symbol;
        }
        const auto node=nodes.size();
        r.require(node<n-1, "too many prefix branches");
        nodes.push_back({});
        const auto left=self(self,depth+1);
        const auto right=self(self,depth+1);
        nodes[node]={left,right};
        return node+n;
    };
    const auto root=visit(visit,0);
    r.require(nodes.size()+1==n, "missing prefix leaf");
    const auto tree=r.pos;
    r.take((tdh ? bits.bit/8+1 : (bits.bit+7)/8)-tree);
    r.emit(tree,"tree");
    const auto pos=r.pos;
    const auto count=r.dword();
    r.require(count && count<=16384 && count<=(r.data.size()-r.pos)/4, "invalid message count");
    const auto body=r.pos+4*count;
    r.require(!tdh || body-4==header, "TDH header size");
    r.emit(pos,"count");
    bits.bit=body*8;
    for (size_t i=0;i<count;++i) {
        const auto field=r.pos;
        const auto relative=r.dword();
        r.require(bits.bit-body*8==relative, "noncontiguous message bits");
        r.emit(field,"message_index",{},relative);
        auto length=bits.take(11);
        r.require(!tdh || length, "empty TDH unit");
        while (length) {
            auto symbol=root;
            while (symbol>=n) symbol=nodes[symbol-n][bits.take(1)];
            r.require(widths[symbol]<=length, "symbol crosses message end");
            length-=widths[symbol];
        }
    }
    r.require((bits.bit+7)/8==r.data.size(), "trailing prefix data");
    if (bits.bit%8) r.require(!bits.take(8-bits.bit%8), "nonzero prefix padding");
    r.take(r.data.size()-body);
    r.emit(body,"bitstream");
}
} // namespace pc98::engines
