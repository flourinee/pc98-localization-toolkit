# PC-98 engine reverse-engineering method

## Baseline inventory

Record:

- executable format (`COM`, DOS `MZ`, overlays, self-extracting wrapper);
- CPU assumptions and 16-bit memory model;
- disk image geometry and free bytes;
- resource directories, extensions, archive indexes, and compression;
- graphics and font containers (`CG`, `BMP`, `FONT`, `SEL`, ROM calls);
- DOS calls, interrupts, PIT/timer use, keyboard, mouse, FM/PCM audio;
- engine version differences between executables.

Check for multiple packing layers. A recognizable DOS header after the first unpack does not prove that the inner program or resources are uncompressed.

## Recover the resource loader

Trace from `open/read/seek` or archive lookup to the destination buffer. Determine:

- filename normalization and extension lookup;
- file table entry width and offset base;
- compressed and uncompressed length fields;
- decompressor state and overlapping-copy behavior;
- segment allocation and maximum buffer size;
- checksum, alignment, and padding rules.

Create small golden fixtures from real files and synthetic boundary cases before writing a packer.

## Recover the script interpreter

Represent the interpreter as an ordered decoder. Earlier rules have precedence over later rules.

| Token class | Questions |
| --- | --- |
| text unit | single-byte or lead/trail rules; fallback encoding; glyph lookup |
| control opcode | opcode width, arguments, state changes, visible output |
| expression token | operand widths, variables, signedness, nested terminator |
| literal region | terminator, escape rules, whether controls are disabled |
| macro | expansion, draw behavior, cursor/timer/branch side effects |
| unknown | byte length and evidence needed to classify it |

The parser must make forward progress and cover the complete stream. Save unknown tokens verbatim.

## Trace rendering and timing together

Text rendering commonly updates global state used by animation or waits:

- cursor X/Y and line count;
- glyph width or half/full-width mode;
- message speed and delay counter;
- page/line wait flags;
- animation frame/counter variables;
- input-skip state;
- speaker/name state.

Therefore a punctuation command may be both a visible mark and a timing primitive. Removing it can make a countdown disappear; duplicating it can replay a line or wait. Verify the complete side-effect set before substituting literal punctuation.

## Diagnose a localized regression

Use three inputs when possible:

1. original scene with correct behavior;
2. translated scene with analogous correct behavior;
3. translated scene with the regression.

Compare:

- ordered control records and parameters;
- decoded text records separately;
- branch targets and call/return balance;
- cursor, timer, animation, and input state before/after each record;
- rebuilt byte ranges around the first divergence.

When one resurrection countdown works and another does not, align the two event sequences by semantic phase rather than by raw offset. Then compare each phase with the original MES. A repeated instruction often indicates duplicated control records or a branch landing at the prior dialogue record.

## Packer contract

A safe packer must:

- verify every source span against exported `raw_hex` before replacement;
- preserve non-text semantics, copying bytes except explicitly verified structural fixups;
- update every length, offset, pointer, checksum, and compression field;
- reject overlapping records and unknown structural changes;
- make a no-translation rebuild byte-identical;
- reparse rebuilt files and compare token kind/order, unchanged controls, and the semantic targets of relocated pointers;
- reject encoded text that the engine parser would reinterpret as control;
- enforce file/archive/disk capacity before writing a release image.

## Emulator verification matrix

Test startup, save/load, branching, name boxes, punctuation, page breaks, timed sequences, animation, audio cues, battle/status UI, credits, and endings. For each critical scene keep the original save state or a deterministic route and record expected dialogue plus control behavior.

For a focused change, select the affected portions of this matrix and retain valid earlier evidence for unchanged inputs. A full-project request needs an explicit overall coverage plan. Record native-harness stubs, diagnostic state injection, and ordinary-route execution separately; see [consumers-and-native-evidence.md](consumers-and-native-evidence.md).
