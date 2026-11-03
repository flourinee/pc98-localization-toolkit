# Two-pass game localization rubric

## Context contract

Select enough source, branch and terminology context to deliver faithful, reliable and consistent translations. Reuse established project knowledge. The full-reading method is required only when explicitly selected; a whole-game task still covers the whole corpus. Useful context includes:

- a scene/order index including branches;
- a character sheet with relationships, knowledge state, preferred register, and emotional range;
- an approved terminology map from the reviewed recommendation column;
- a punctuation/control note for marks emitted by macros;
- technical limits for record, file, archive, and disk size.

Repeated source strings may need different Chinese translations in different contexts. Reuse only when speaker, addressee, intent, and surrounding action agree.

Keep terminology and the character bible in separate versioned files. The terminology table should retain source term, approved translation, scope, exceptions, and reviewer status. The character bible should retain voice evidence rather than stereotypes.

## First-pass accuracy checklist

Apply these accuracy criteria across the delivery scope:

1. identify speaker, addressee, action, and what each person currently knows;
2. resolve omitted subjects only when context supports the choice;
3. preserve negation, modality, uncertainty, conditionals, and causal links;
4. preserve names, numbers, medical/technical clues, directions, and item references;
5. retain interruptions, trailing thoughts, cries, and deliberate repetition;
6. produce complete Chinese punctuation while annotating any adjacent control-rendered mark;
7. keep the line concise enough for the engine, without premature meaning loss.

Do not polish away evidence needed later in the story.

## Second-pass character and atmosphere checklist

When polishing is selected, scene-sized sequences and reading them aloud can help assess continuity and rhythm.

### Character voice

Derive voice from the script rather than stereotypes. Track formality, sentence length, preferred pronouns, professional vocabulary, sarcasm, emotional restraint, and how voice changes under stress. A doctor may become clipped and procedural during an operation; a frightened character may fragment sentences; a cynical lead may use dry understatement. Keep those patterns consistent.

### Source tone

- Preserve the source's emotional intensity, pauses, uncertainty and level of detail.
- Use genre phrasing only where the original supports it; do not impose horror, comedy or melodrama on another register.
- Do not add sensory detail, gore, jokes, threats, motives or explanatory padding absent from the source.
- Follow the scene's actual progression and pacing; do not invent an escalation pattern.

### Continuity

Check how each line answers or causes the next. Restore subjects or connectives only where Chinese requires them. Ensure pronouns and demonstratives have clear antecedents. Compare parallel scenes—such as two revival procedures—for deliberate similarities and meaningful differences.

Use decoded branch edges and call targets to add nonlocal context. Offset neighbors are insufficient when a choice, conditional jump, or shared subroutine changes the next spoken line.

## Punctuation review

Treat punctuation as semantic and technical data.

- Normalize Chinese full-width punctuation where supported by the font map.
- Use `……` for an ellipsis unless the engine/font specification requires another representation.
- Do not automatically append `。` after `？`, `！`, or an ellipsis.
- Flag `。。`, `？？`, `！！`, `……。`, doubled closing punctuation, and literal marks adjacent to a punctuation macro.
- Preserve a control punctuation instruction if it also affects cursor position, wait timing, animation, branching, or input.
- Test the rendered result, because CSV text alone cannot reveal macro duplication.

## Accuracy review

Review the polished text against the original, not only against the draft. Mark each change as one of:

- grammar/word order;
- character voice;
- continuity;
- punctuation;
- terminology;
- technical shortening.

Any content addition, deletion, stronger certainty, changed relationship, or altered clue must be reverted unless the source supports it.

## Byte-budget review

Calculate lengths after final encoding. Track both row growth and total file/archive/disk growth. Prefer compact synonyms, remove redundant Chinese subjects, and tighten word order. Do not remove essential facts or control instructions. A shorter Unicode string is not necessarily fewer encoded bytes.

## Completion gates

- every editable nonempty source row has an actually reviewed first pass and polished pass; structural/resource-key exclusions are counted separately;
- approved terminology is consistent or exceptions are documented;
- characters maintain recognizable voices across scenes;
- source meaning survives the polish pass;
- punctuation is correct in rendered output, including macro effects;
- encoded text has no reserved-code or parser-boundary collisions;
- critical timed scenes and branches pass play testing;
- final output fits all storage limits.

## Technical audit inputs

`audit_localization.py` accepts the editable text CSV plus optional terminology CSV, controls JSON, and final font map. It treats placeholders as immutable multisets, detects literal/control punctuation duplication at adjacent offsets, and reports encoded totals. Configure its placeholder regex for the engine. Terminology substring and repeated-punctuation findings require contextual review; intentional emphatic marks are not automatically errors. It does not apply terminology scopes/exceptions or prove semantic review. Engine parser replay remains the authoritative collision test; [review-and-handoff.md](review-and-handoff.md) covers current review evidence.
