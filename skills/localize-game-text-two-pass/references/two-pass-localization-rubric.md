# Single-translation and proofreading rubric

Complete all four [translation requirements](../SKILL.md#翻译质量与取舍优先级) in one translation: faithfulness and close lexical meaning, character identity and individual speech, natural Chinese, and source style grounded in the full text. Proofreading verifies all four and makes necessary corrections. Style is required; creative rewriting is only a means and is unnecessary when the translation already conveys the style.

A tradeoff is allowed only after thorough analysis and reasonable attempts provide clear evidence that, however the expression is adjusted, meeting all requirements is overwhelmingly unlikely. Difficulty, effort, an unsatisfactory draft, temporarily missing context, or a translator's inability to find a solution yet do not meet that threshold. Relax only the unavoidable part, in order 4→3→2→1, and record source evidence, attempted alternatives, the reason for the high-confidence inability judgment, impact, and current revision. Proofreading must verify this claim; a justified compromise is not full compliance. Unreliable meaning remains unresolved rather than being guessed or certified complete.

## Context contract

Select enough source, branch and terminology context to deliver faithful, reliable and consistent translations. Reuse established project knowledge. Understanding the complete task text is part of the style requirement; obtain available missing context before accepting a tradeoff. The formal full-reading method and its extra evidence are required only when explicitly selected. A whole-game task covers the whole corpus. Useful context includes:

- a scene/order index including branches;
- a character sheet with relationships, knowledge state, preferred register, and emotional range;
- an approved terminology map from the reviewed recommendation column;
- a punctuation/control note for marks emitted by macros;
- technical limits for record, file, archive, and disk size.

Repeated source strings may need different Chinese translations in different contexts. Reuse only when speaker, addressee, intent, and surrounding action agree.

Keep terminology and the character bible in separate versioned files. The terminology table should retain source term, approved translation, scope, exceptions, and reviewer status. The character bible should retain voice evidence rather than stereotypes.

新术语先记作待确认，附首次出现的文本 ID、义项及候选译法的取舍。新一批命中相同词形时，先核对义项和适用范围。批量汇入候选词要保护已审定的译名。角色矩阵中分开记「通常怎么说」与「在哪段原文里发生了什么变化」。一次性的语气留在场景记录，跨章再次出现时再补进人物条目。

## Translation accuracy checklist

Apply these accuracy criteria across the delivery scope:

1. identify speaker, addressee, action, and what each person currently knows;
2. resolve omitted subjects only when context supports the choice;
3. preserve negation, modality, uncertainty, conditionals, and causal links;
4. preserve names, numbers, medical/technical clues, directions, and item references;
5. keep vocabulary close to the source's literal sense, register, and intensity; reject gratuitous embellishment and excessive synonym changes, while interpreting idioms in context;
6. preserve source-supported character identity, forms of address, habitual phrasing, and individual speech; retain interruptions, trailing thoughts, cries, and deliberate repetition;
7. produce complete Chinese punctuation while annotating any adjacent control-rendered mark;
8. keep the line concise enough for the engine, without premature meaning loss.

Do not polish away evidence needed later in the story.

## Character, naturalness, and style checks

Apply these criteria while translating, then check the delivered translation against them during proofreading. Scene-sized sequences and reading them aloud can help assess continuity and rhythm. Do not schedule another full translation to achieve these requirements.

Adjust word order, diction, connectives, rhythm, and punctuation for natural Chinese only after meaning and character voice are secure. Naturalness does not justify adding explanations, flattening distinctive speech, or changing information or emotional intensity.

### Requirement 3: language differences, syntax, and coherence

Follow the [Japanese/Chinese localization guidance](../SKILL.md#日译中的语言差异与润色): account for differences between Chinese and Japanese and use the target language's strengths to improve localization and polish. Consider word order, sentence patterns, omission, modifier attachment, information organization, tone, and rhythm in context. Choose natural target-language constructions, collocations, and transitions rather than copying source structures or applying one conversion template.

Within requirement 3, avoid mechanically carrying Japanese predicate-final ordering (SOV) into Chinese, mechanical passive constructions, and disconnected fragments that break semantic coherence. Identify semantic roles, focus, and clause relationships before choosing natural Chinese syntax. Retain meaningful passive voice and source-supported pauses or short sentences; do not join text across structural or branch boundaries merely to make it longer.

Supply an omitted element only when context establishes it and the target language needs it. After restructuring, verify semantic relationships, chronology, information focus, ambiguity, tone, and character voice. Natural target-language expression and source style are both required; neither requires invented content or conspicuous rewriting.

For Japanese-to-Chinese decisions and contextual examples, read [language differences and localization](japanese-chinese-localization.md). It covers information focus, omission, modality, honorifics, lexical meaning, cultural context, and the limits of naturalization.

### Character voice

Derive voice from the script rather than stereotypes. Track formality, preferred pronouns, professional vocabulary, sarcasm, emotional restraint, and how voice changes under stress. A doctor may use procedural language during an operation; a cynical lead may use dry understatement. Keep those patterns consistent. Apply the syntax/coherence treatment above under requirement 3.

### Source tone

- Preserve the source's emotional intensity, pauses, uncertainty and level of detail.
- Use genre phrasing only where the original supports it; do not impose horror, comedy or melodrama on another register.
- Do not add sensory detail, gore, jokes, threats, motives or explanatory padding absent from the source.
- Follow the scene's actual progression and pacing; do not invent an escalation pattern.
- Convey the style established by the complete text. Modest freedom in phrasing and rhythm can help, but an already appropriate rendering meets the requirement without further rewriting. Keep vocabulary close to the source and preserve meaning and character voices.

恐怖场景可通过原有的停顿、具体意象和人物反应维持紧张感。原作若有 B 级片式的俏皮话或惊慌语气，可保留其节奏，情节事实与因果关系仍须准确。

### Continuity

Check how each line answers or causes the next. Restore subjects or connectives only where Chinese requires them. Ensure pronouns and demonstratives have clear antecedents. Compare parallel scenes—such as two revival procedures—for deliberate similarities and meaningful differences.

Use decoded branch edges and call targets to add nonlocal context. Offset neighbors are insufficient when a choice, conditional jump, or shared subroutine changes the next spoken line.

若引擎会把所选选项接成下一句的开头，按已验证的跳转目标，将各选项与其后实际显示的正文连读。检查重复、漏接、标点和人称。仅按导出行序生成的预览可以校读文字，但分支衔接仍应标为待核。互斥分支始终分别审读。

## Structure preparation, restoration, and punctuation review

Before translation and linguistic review, follow [text structure roundtrip](text-structure-roundtrip.md): separate confirmed special symbols, controls, inline commands and placeholders; preserve ordinary punctuation as prose. Review the plain translation first, then restore exact items at saved plain-source code-point offsets, using the reviewed sentence length as the upper bound. Maintain original order at equal/clamped offsets. Check structure and native parser behavior on the restored final text, not on intentionally stripped candidates.

Treat punctuation as semantic and technical data.

- Normalize Chinese full-width punctuation where supported by the font map.
- Use `……` for an ellipsis unless the engine/font specification requires another representation.
- Do not automatically append `。` after `？`, `！`, or an ellipsis.
- Flag `。。`, `？？`, `！！`, `……。`, doubled closing punctuation, and literal marks adjacent to a punctuation macro.
- Preserve a control punctuation instruction if it also affects cursor position, wait timing, animation, branching, or input.
- Test the rendered result, because CSV text alone cannot reveal macro duplication.

## Proofreading and acceptance

Review the submitted translation against the original and context. Check accuracy and lexical closeness, character identity and individual speech, Chinese naturalness and language differences, and source style with its full-text basis. Record each requirement as met, a justified limited tradeoff, or unresolved; do not infer compliance from populated fields. Check the strict inability threshold and relaxation order for each claimed tradeoff.

按实际执行的审读范围记录覆盖。全量校对需沿可达场景逐语义块对照原文，核对施受关系、条件、否定、线索和有据的称呼变化。可另按分支、说话人、界面类型和技术风险分层抽样评分。先看准确完整，再看术语与人设，最后看可读性。抽样评分只代表抽到的条目。

需要找出译文中读不顺、又容易被原文或译者解释掩盖的问题时，可采用以下两步审读。沿用项目已有审校安排，使用相同版本的文本。

1. 先按玩家阅读顺序看去掉原文、译者备注和定调说明的中文稿。保留文本 ID、说话人和分支分隔，记下卡顿、指代不清或声线突变的位置。此时记录的是疑点。
2. 再打开原文、相应分支和审定术语表，逐项核真。语义问题指向具体词句，声线问题给出与该场景关系或语气相冲突的依据。原作刻意的重复、短句和称呼变化照留。没有硬伤时可直接通过。

分别判断「问题是否成立」和「建议改句是否修对」。例如原文是“如果他回来”，改句即使更顺，只要写成“等他回来”，便把假设改成了预期。可以采纳问题、自拟最小修订，也可以采纳整句或保留原译。在校对记录中按 ID 并列问题类型（语义、语序、声线、衔接、标点、术语、原作文风或长度）、改前／改后、决定和一句理由。避免凭同义词偏好重写整段或统一删除所有“被”字。

复盘时对比初译与已接受的人工定稿。一次性的语境选择留在该条。反复出现、跨场景仍成立的问题可提为项目用词或文风规则，附一例原译、改后及适用范围。经项目审定后更新相应术语表或风格说明。

Any unsupported content addition, deletion, stronger certainty, changed relationship, altered clue, exaggerated voice, or excessive lexical departure must be corrected. Recheck affected lines and context after corrections; unchanged acceptable lines need no rewrite. Corrections are part of proofreading, not a second translation. Bind the review to the final text and retain unresolved findings.

## Byte-budget review

Calculate lengths after final encoding. Track both row growth and total file/archive/disk growth. Prefer compact synonyms, remove redundant Chinese subjects, and tighten word order. Do not remove essential facts or control instructions. A shorter Unicode string is not necessarily fewer encoded bytes.

## 定稿的静态门禁

- 用项目检查脚本覆盖全部待交付条目。逐 ID 核对格式、动态姓名／数值占位符、外字标记及等待／清屏等控制的数量、顺序和附着位置，并按引擎计数方式检查 `max_chars`、显示字格及最终编码字节预算。结构调整按项目已批准的映射和控制方案另行验收。
- 全量扫描术语和源语残留，套用已审定的义项、范围和保留名单。多义词、同形字及疑似残留要回到源文判读。命中项须有裁决，确认的漏译、异译与未豁免的残留须修复后放行。
- 每批定稿与上一版的用字集合取差集，用最终码表编码并核对实际字模。处理不可编码、缺字、错字形和保留码冲突，再读回重建后的文本、控制指令位置与分支目标。边框、居中、说话人前缀和跨屏引号按引擎字格与清屏时机核对。项目关闭动态验证时，单列未实测的显示效果。
- 用项目已有的检查器和构建回归补足通用脚本的覆盖。记录实际执行的项目、失败项和未覆盖项。技术错误修复后重验，文风评分不能抵消失败。

## Completion gates

- for full proofreading, check every editable nonempty source row against the submitted translation and its accepted final version. Report draft-only rows and structural/resource-key exclusions separately. When an additional translation pass is explicitly requested, review both translations;
- approved terminology is consistent or exceptions are documented;
- characters maintain recognizable voices across scenes;
- all four quality requirements are checked, including Chinese naturalness and source style; justified tradeoffs are reported separately from full compliance, and unresolved meaning is not accepted as complete;
- punctuation is correct in rendered output, including macro effects;
- encoded text has no reserved-code or parser-boundary collisions;
- when runtime checks are selected, verify critical timed scenes and branches in play;
- final output fits all storage limits.

## Technical audit inputs

`audit_localization.py` accepts the editable text CSV plus optional terminology CSV, controls JSON, and final font map. It treats placeholders as immutable multisets, detects literal/control punctuation duplication at adjacent offsets, and reports encoded totals. Configure its placeholder regex for the engine. Terminology substring and repeated-punctuation findings require contextual review; intentional emphatic marks are not automatically errors. It does not apply terminology scopes/exceptions or prove semantic review. Engine parser replay remains the authoritative collision test; [review-and-handoff.md](review-and-handoff.md) covers current review evidence.
