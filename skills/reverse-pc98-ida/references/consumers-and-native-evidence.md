# Consumers, native execution, and evidence strength

## Find consumers rather than infer meaning from storage

Maintain a resource-to-consumer map: resource ID/span, loader, index unit/base, decoder, caller, object/speaker selector, branch predicates, substitutions, and display routine. Decodable text can be a condition expression, internal lookup table, stale metadata, key, or unused prose.

Distinguish bytes present -> loader visits -> interpreter selects -> renderer emits -> reachable normal action sequence. A `strlen` scan that skips a field proves none of the later stages. If known original and translated paths both skip it, report the observed scope; do not invent a trigger or label it a localization regression. Enabling previously unused text is a separate behavioral change.

Direct xrefs and member-offset searches are useful indexes, not full alias/dynamic-call proofs. Prove the object through its constructor/vtable/lifetime. One object's `+0x12` may be a script handle and another's may be a pointer to unrelated state. Decode from confirmed instruction boundaries; do not trust a linear decode that begins in the middle of an instruction.

For duplicate archive text, traverse actual ADV/TIME or equivalent references and speaker opcodes. Neighboring resource IDs do not imply consecutive dialogue. Conditions require signedness, calendar convention, evaluation order, and flag side effects; a zero day counter is not automatically January 1.

## Native harness contract

Execute the original instructions when this adds evidence beyond a Python reimplementation. Record input hashes, address conversion, applied MZ relocations, segment registers, stack layout, near/far calling conventions, initial state, instruction budget, and intercepted services.

Keep stubs explicit and minimal. An allocator, file loader, expression evaluator, menu response, clock, or renderer stub may remove precisely the behavior under investigation. Use original paths for the target claim, and reject unknown calls/ports rather than returning success. Validate a harness against known startup and control cases before attributing a mismatch to the game.

Separate ABI failures in the harness from game bugs. CINEMA's later normal-action harness needed SS=DS for near-pointer conventions and correct real-mode heap call handling; a CPU test that succeeds with the wrong memory model can still misrepresent the runtime.

For added code, derive DOS `SETBLOCK` reservation, BSS boundaries, static end, stack and heap extent, not just MZ file length. Preserve registers/flags and return conventions at hooks. Original file offsets and appended payload addresses may follow different mappings.

## Numeric and state equivalence

When investigating whether localization changes gameplay, compare the same original/translated action sequence and initial seed/state. Capture branch choices, RNG, all relevant event variables, dates/times, cash/bank values, inventory, character stats, record tables, and resource call order. Similar screenshots or unchanged formulas do not establish state equivalence.

Exercise thresholds on both sides and at the exact boundary, signed/unsigned limits, resource selection, cancellation, repeated calls, and sequence-dependent state. Compare relocated pointers by semantic targets; normalize only proved representation differences such as resource addresses/lengths. Never omit game-state fields simply to obtain a match.

Keep mathematical upper bounds, a constructed component witness, a normal-action CPU route, a diagnostic emulator route, and a normal emulator route distinct. A threshold that is satisfiable in injected state may not be jointly reachable with money, scheduling, inventory, and preceding choices. Preserve checkpoints to test a coherent continuation rather than resetting convenient state for each step.

Equal original/translated behavior can reveal an original bug. Report it separately and only change it within the requested scope. Equal numeric outcomes do not prove prose preserves every semantic distinction.

## CINEMA evidence index

- `work/adaptation-trigger-20260919/NOTES.md`: both known ST consumers skip eight header strings; native checks do not prove all-program unreachability. Later experiments explicitly displaying those fields are new behavior.
- `work/player-name-sharing-20260912/README.md`: constructor/vtable tracing corrected a mistaken name-origin attribution.
- `work/translation-consumer-audit-20260908/README.md`: interpreter-bound text and menu consumers prevented deleting a seemingly repeated tail word.
- `work/full-guide-20260922/汉化判定核查报告.md`: original/mainline numeric, RNG, event-state, route and emulator comparisons, with separate coverage limits.

Project paths and reported counts are historical evidence, not required inputs for this general method.
