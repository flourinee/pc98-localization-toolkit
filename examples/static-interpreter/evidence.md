# Synthetic OP evidence

This is a deliberately invented bytecode fixture, not recovered game evidence.
All offsets are byte offsets into SCENE.BIN; instructions are matched in the
order listed by op-spec.json. No implicit text fallback exists.

| Hex | Operands | Semantics |
| --- | --- | --- |
| 00 | none | halt |
| 10 | unsigned byte value | counter = value, unsigned 8-bit |
| 11 | signed byte value | counter += value, wrapping to unsigned 8-bit |
| 20 | little-endian unsigned 16-bit address | branch to absolute address if choice is true |
| 21 | little-endian unsigned 16-bit address | push next instruction, call absolute address |
| 22 | none | pop return address; empty stack is an error |
| 30 | unsigned byte length, exactly length ASCII bytes | display text; length counts bytes |
| 40 | unsigned byte frames | add frames to unsigned 16-bit elapsed; emit wait_frames |

The initial choice is external and deliberately has no default. Counter and
elapsed start at zero. The fixture sets counter to 254, adds 3, then branches.
False displays NO and halts at byte 11 with counter 1 and elapsed 0.
True displays YES, calls byte 23 to add 5, returns to byte 20, waits 2 frames
and halts at byte 22 with counter 6 and elapsed 2. Omitting choice must stop
at the branch with needs_input; it must never silently choose false.

SCENE.BIN hex: 10fe1103200c0030024e4f003003594553211700400200110522
