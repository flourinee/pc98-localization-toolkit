// SPDX-License-Identifier: GPL-2.0-only
#pragma once
#include "engine_reader.hpp"

namespace pc98::engines {
inline void cinema_list(Reader& r) {
    for (;;) {
        auto p=r.pos;
        if (r.byte()==0x1a) { r.emit(p,"end"); return; }
        r.pos=p;
        r.terminated();
        r.emit(p,"text");
    }
}

inline void ascii_name(Reader& r, bool printable) {
    const auto start=r.pos;
    while (auto c=r.byte()) {
        r.require(printable ? c>=32 && c<=126 : c<128, "non-ASCII filename");
    }
    r.require(!printable || r.pos-start>1,"empty filename");
}

inline void mdr(Reader& r) {
    for (;;) {
        const auto p=r.pos, op=r.word();
        string_view kind="instruction";
        switch(op) {
            case 0: r.emit(p,"end",op); return;
            case 1: case 5: ascii_name(r,true); kind="resource"; break;
            case 2: case 7: r.take(2); break;
            case 3: case 8:
                // Words are aligned to the operand, not the start of the MDR file.
                r.require(r.word()!=0,"empty MDR text");
                while (r.word()) {}
                kind="text";
                break;
            case 4: case 6: break;
            default: r.require(false,"unknown MDR opcode");
        }
        r.emit(p,kind,op);
    }
}

inline void nsg_init(Reader& r) {
    // Negative values designate an ASCII name followed by -n-1 words.
    constexpr int words[] = {
        0,2,2,3,0,0,0,-2,1,5,1,1,3,-1,0,0,0,-1,-1,-1,-1,0,2,1,1,2,4,1,1,1,1,2,-1,1,0,1,1,1
    };
    const auto table=r.word();
    r.require(table>=4 && table<r.data.size(),"invalid CMF first table");
    r.emit(0,"header",{},table);
    for (;;) {
        const auto start=r.pos, op=r.word();
        r.require(op<std::size(words),"unknown CMF init opcode");
        const int n=words[op];
        Number target;
        if (op==0x1c) {
            target=r.word();
            r.require(*target>=table && *target<r.data.size(),"invalid CMF table target");
        } else if (n<0) {
            ascii_name(r,false);
            r.take(2*(-1-n));
        } else r.take(2*n);
        r.require(r.pos<=table,"init overlaps first table");
        r.emit(start, !op ? "end" : n<0 ? "resource" : "instruction",op,target);
        if (!op) break;
    }
    const auto remaining=r.take(r.data.size()-r.pos);
    r.emit(remaining,"non_init");
}

inline void nsg_roots(Reader& r) {
    const auto p=r.pos, count=r.word();
    r.require(count && count-1<=(r.data.size()-r.pos)/2,"invalid CMF root count");
    const auto end=p+count*2;
    r.emit(p,"root_count");
    for (size_t i=1;i<count;++i) {
        const auto field=r.pos, dest=r.word();
        r.require(dest>=end && dest<r.data.size(),"invalid CMF root");
        r.emit(field,"root",{ },dest);
    }
}

inline void nsg_event(Reader& r) {
    constexpr int words[] = {
        0,2,1,1,2,1,1,1,1,4,1,6,1,1,0,4,
        2,2,1,1,4,4,1,3,1,3,5,1,1,3,3,4,
        1,1,1,1,2,1,3,2,0,5,0,1,6,1,1,1,
        1,1,1,1,1,1,1,2,1,1,2,1,1,3,1,4,
        2,0,0,2,2,6,4,2,1,1,6,4,6,4,2,2,
        0,1,0,0,0,6,4,0,3,0,4,-1,0,2,3,0,
        0,1,1,1,1,1,1,1,0,-1,0,2,0,0,2,0,
        1,2,0,3,0,2,0,1,2,1,1,3,6,4,3
    };
    const auto p=r.pos, op=r.word();
    r.require(op<std::size(words),"unknown CMF event opcode");
    Number operand;
    switch(op) {
        case 0x03: case 0x0a: case 0x18: case 0x64: operand=0; break;
        case 0x04: case 0x27: case 0x43: case 0x4e: operand=1; break;
        case 0x17: case 0x1d: case 0x58: case 0x5e: case 0x7e: operand=2; break;
        case 0x29: operand=4; break;
    }
    Number target;
    if (op==0x5b) ascii_name(r,false);
    else if (op==0x69) { if (r.word()) r.take(4); }
    else {
        for (int i=0;i<words[op];++i) {
            const auto value=r.word();
            if (operand && *operand==size_t(i)) target=value;
        }
    }
    if (target) r.require(*target<r.data.size()-1,"event target outside CMF");
    r.emit(p,!op ? "end" : op==0x5b ? "resource" : "event",op,target);
}

inline void msd(Reader& r) {
    size_t run=0;
    while (r.more()) {
        const auto p=r.pos;
        auto c=r.byte();
        if (c==13 || (c>=0xf0 && c<=0xf5)) {
            r.pos=p;
            if (run!=p) r.emit(run,"text");
            r.take(c==13 || c==0xf3 ? 1 : 2);
            r.emit(p,c==13 ? "line" : "control",c);
            run=r.pos;
        } else if ((c>=0x81 && c<=0x9f) || (c>=0xe0 && c<=0xfc)) {
            const auto trail=r.byte();
            r.require(trail>=0x40 && trail<=0xfc && trail!=0x7f,"invalid MSD trail byte");
        } else {
            r.require((c>=32 && c<=126) || (c>=0xa1 && c<=0xdf),"invalid MSD character");
        }
    }
    if (r.pos!=run) r.emit(run,"text");
}

inline void staff(Reader& r) {
    size_t visible=0, lines=0;
    for (;;) {
        const auto start=r.pos;
        while (r.more() && r.data[r.pos]!=0x1a && r.data[r.pos]!=13 && r.data[r.pos]!=10) ++r.pos;
        if (r.pos!=start) { r.emit(start,"text"); ++visible; }
        const auto end=r.pos;
        const auto b=r.byte();
        if (b==0x1a) { r.emit(end,"end"); break; }
        r.require(b==13 && r.byte()==10,"expected STAFF CRLF");
        r.emit(end,"line");
        ++lines;
    }
    r.require(lines==143 && visible==53,"unexpected STAFF line timing");
}

inline void yj_scenario(Reader& r, bool sc) {
    const string_view tag=sc ? "AnmScenario V1.0" : "EasyInstall V1.0";
    r.take(64);
    r.require(std::equal(tag.begin(),tag.end(),r.data.begin()) && !r.data[tag.size()],"scenario signature");
    if (sc) r.require(r.data[48]+256u*r.data[49]==r.data.size()-64,"scenario size");
    r.emit(0,"header");
    while (r.more()) {
        const auto p=r.pos;
        r.require(r.byte()==0xaa,"record marker");
        const auto op=r.byte();
        const auto size=r.word();
        r.require(size>=4,"invalid scenario length");
        r.take(size-4);
        if (sc) {
            constexpr Byte known[] = {
                15,16,32,33,35,36,37,38,41,48,64,65,66,67,68,79,83,84,128,129,144,226,243,244,255
            };
            r.require(std::find(std::begin(known),std::end(known),op)!=std::end(known),"unknown SC opcode");
        }
        string_view kind="instruction";
        if (op==0x24 || op==0x29 || (!sc && op==0x2f)) {
            const size_t prefix=op==0x24 ? 6 : 8;
            r.require(size>prefix,"missing text field");
            auto end=r.data.begin()+r.pos;
            auto nul=std::find(r.data.begin()+p+prefix,end,0xff);
            r.require(nul!=end,"unterminated text field");
            if (sc) r.require(std::all_of(nul,end,[](Byte b){return b==255;}),"SC text padding");
            kind="text";
        } else if (sc && op==0x90) {
            for (size_t i=12;i<size && r.data[p+i]!=255;++i)
                r.require(r.data[p+i]>=128,"non-ASCII resource key");
            kind="resource";
        }
        r.emit(p,kind,op);
    }
}

inline void adl_text(Reader& r) {
    constexpr int params[] = {0,1,0,0,1,0,0,1,1,3,3,1,1};
    for (;;) {
        auto tag=r.byte();
        if (!tag) return;
        if (tag==0xff) r.terminated();
        else if (tag<std::size(params)) r.take(params[tag]);
        else { --r.pos; return; } // The next instruction implicitly ends this stream.
    }
}

inline void adl_script(Reader& r) {
    constexpr auto fixed=[] {
        std::array<int,256> n{};
        for (int i : {0x14,0x15,0x29,0x30,0x31,0x32,0x34,0x35,0x39,0x60,0x62,0x63,0x8a,0x91,0xc7,0xcb,0xd5,0xe3}) n[i]=1;
        for (int i : {0x13,0x17,0x20,0x21,0x72,0x73,0x74,0x80,0x81,0x88,0x92,0xa4,0xc8,0xdb}) n[i]=2;
        for (int i : {0x48,0x4b,0x4d,0x83,0x85,0x89,0xac,0xc2,0xca,0xd8}) n[i]=3;
        for (int i : {0x11,0x1a,0x1b,0x23,0x24,0x3b,0x42,0x49,0x4c,0x53,0x75,0x94,0xa0,0xa1,0xda}) n[i]=4;
        for (int i : {0x10,0x40,0x41,0x45,0x95,0x9a,0x9b,0xa6,0xab,0xc9,0xd3,0xd6}) n[i]=5;
        for (int i : {0x2a,0x3c,0x43,0x54}) n[i]=6;
        for (int i : {0x12,0x44,0x65,0x86,0xa9,0xd7,0xe1}) n[i]=7;
        n[0xad]=8;
        for (int i : {0xa2,0xaa,0xe2}) n[i]=9;
        for (int i : {0x82,0x90,0xd4}) n[i]=10;
        for (int i : {0x37,0x3a,0xa7,0xc5,0xd2}) n[i]=11;
        n[0xae]=n[0xc6]=13;
        n[0x36]=17;
        return n;
    }();
    const size_t base=r.word(true);
    r.require(base>=2 && !(base&1) && base<=r.data.size() && r.data.size()<=65536,"invalid EDT base");
    r.emit(0,"code_base",{},base);
    std::vector<size_t> entries;
    while (r.pos<base) {
        const auto p=r.pos;
        entries.push_back(base+r.word(true));
        r.require(entries.back()<r.data.size(),"EDT entry outside code");
        r.emit(p,"entry",{},entries.back());
    }
    while (r.more()) {
        auto p=r.pos;
        const auto op=r.byte();
        string_view kind="instruction";
        Number target;
        switch(op) {
        case 0xff:
            // A lone final FF has no following text. Keep the byte as an unresolved data range.
            if (!r.more()) { kind="unknown"; break; }
            r.terminated();
            kind="text";
            break;
        case 0x70: case 0x71:
            if (op==0x71) r.take(4);
            adl_text(r);
            kind="text_stream";
            break;
        case 0x28: case 0x2b: {
            const auto i=r.word(true);
            r.require(i<entries.size(),"invalid EDT entry index");
            target=entries[i];
            break;
        }
        case 0x16: case 0x18: case 0x19: case 0x38: case 0x50: case 0x51: case 0x52:
        case 0x84: case 0x87: case 0x96: case 0xa3: case 0xc0: case 0xc1: case 0xd0: case 0xd1:
            r.terminated(); r.take(1); break;
        case 0x22: r.take(1); r.terminated(); break;
        case 0x25: r.terminated(); break;
        case 0x33: r.terminated(); if (r.byte()>=2) r.take(4); break;
        case 0x4a:
            r.take(1);
            while (r.byte()!=255) r.take(r.byte());
            break;
        case 0x61: r.terminated(); r.take(2); break;
        case 0x64: case 0xe0: r.terminated(); r.take(7); break;
        case 0x76:
            r.take(4);
            while (auto tag=r.byte()) {
                if (tag==1) r.take(1);
                else { while (r.byte()>=10) {} --r.pos; }
            }
            break;
        case 0x93: r.terminated(); r.take(4); break;
        case 0x98: r.take(2); while (r.byte()!=4) r.take(2); break;
        case 0x99:
            r.take(5);
            for (;;) {
                auto tag=r.byte();
                if (tag==255) break;
                r.take(tag==0 ? 2 : tag==1 ? 3 : 5);
            }
            break;
        case 0xa5: r.take(12); r.terminated(); r.take(1); break;
        case 0xa8: r.take(2); r.terminated(); r.take(1); break;
        case 0xc3: {
            size_t count=r.byte();
            count*=r.byte();
            r.take(count*((r.byte()&2) ? 2 : 1));
            break;
        }
        case 0xc4: r.take(1); r.terminated(); r.take(1); break;
        case 0xd9: r.terminated(); r.take(6); break;
        default:
            if (fixed[op]) r.take(fixed[op]-1);
            else kind="unknown";
        }
        r.emit(p,kind,op,target);
    }
}
} // namespace pc98::engines
