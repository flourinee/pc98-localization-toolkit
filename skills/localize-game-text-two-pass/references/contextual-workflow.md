# One translation followed by quality review

When restricted content is encountered, bulk exclusions are proposed, or old exclusions are disputed, first read [branch-level scope review](restricted-content-scope-review.md). Follow actual branches and complete semantic spans; do not inherit an exclusion from a whole page, nearby scene, or unrelated character. Keep source-scope review separate from translation review, preserve the user's selected review/runtime settings, and retain per-ID decisions and unresolved evidence.

Complete one contextual translation, then review that translation against the source and all four quality requirements. The translator owns accuracy, voice, naturalness, and style together; review is verification and necessary correction, not a scheduled second translation.

1. **Context and structure preparation:** read scene order, speakers, branches, terminology and structural semantics. Separate confirmed inline structure into a fingerprinted sidecar; preserve ordinary punctuation in the plain prose. Keep raw source and native offsets independently, and prove no-edit restoration.
2. Translate the plain prose in complete scenes. Use the [quality contract](translation-quality.md) and apply approved terms within their scope. Leave structural items in the sidecar for restoration.
3. Proofread each translated line against its plain source and context. Record findings against the [quality contract](translation-quality.md) and leave unresolved findings open.
4. **Corrections and acceptance:** correct identified problems, reread affected context, and bind findings to the actual final text. A correct line can remain unchanged. Corrections do not constitute a second translation pass and must not be recorded as one. Resolve pronouns, omitted subjects, tense/aspect, negation, quantities, clues, and branch conditions without inventing information.
5. After proofreading, use the [structure restoration contract](text-structure-roundtrip.md). Record the insertions and the fingerprints of the reviewed prose and restored text.
6. **Technical review:** check restored structure, control-rendered punctuation and any accidental literal duplicates, encode through the final font map, audit parser collisions, and enforce the total byte budget. Structural validity is checked after reinsertion; plain candidates are not importable final text.
7. **Branch review:** follow branch targets and restored variable substitutions, not only neighboring file offsets. Verify every reachable variant without dropping or relocating structural items outside the restoration contract.

For shared archives, bind text IDs to consumers, conditions, speaker selection, and substitution sites. An adjacent ID, suffix, pronoun, or actor name alone does not prove who speaks. Separate the player, performer, fictional role, narrator, and quoted speaker. Keep unresolved identities explicit.

## Translation Rules

When faithful translation and later content editing are separate assignments, read [faithfulness and content notes](faithfulness-and-content-notes.md). Preserve source facts in permitted translations and record follow-up concerns separately. Treat adult-status or prior-review statements as attributed project context, not as a blanket override of explicit contradictory source facts or applicable content limits.

- 动笔前通读本次范围的文本及相关分支，共用一份有版本的权威术语表，以已审定的推荐译名为准。事先记明项目对可处理的敏感／露骨内容采用的翻译尺度，以及允许保留原文的词项和场合（如职员表中的笔名、惯用缩写）。
- 初译先核对谁对谁做了什么、动作已发生还是仍在进行、成立的条件及否定范围。保留原作的含混处。原文没有的形容词、内心活动或环境描写一律不添。定稿可调整语序、节奏和口语表达，情绪强度与题材风格以原文为据。
- 主要人物共用一份角色矩阵，按说话人、受话人和剧情阶段记录自称、称呼、敬语层级及口癖。称呼变化若体现关系拉近、回忆或伪装揭露，按原文保留，并记下对应场景或文本 ID，供其他支线复核。
- 行宽拆开的同一句话，先在同一控制段内连读，理清整句语义，再按中文自然停顿分配到允许的行位。等待、清屏、分支、选项、赋值等控制边界两侧可以互作上下文，译文始终归回各自的段和行位。
- Translate ordinary punctuation as part of the plain sentence. Use separate semantic notes for punctuation produced by controls, then check the restored result for duplicates; never delete a control to hide a punctuation problem.
- Prefer natural concise Chinese when storage is tight. Never solve capacity by deleting essential meaning.
- 分开保留初译和定稿。进入校对后冻结原文与初译，修订只写入定稿层。旧的复译栏保留历史值，只有实际另做复译时才填入新值。能指出错漏、指代、声线、术语或标点等具体问题时，作足以修复问题的最小改动，保留符合原作的原有说法。
- 用脚本扫描全量专名、技能名和菜单项。结合术语表的适用义项、场景、角色及全称／简称逐项判定命中，记录有原文依据的例外，禁止按字面全局替换。术语表与角色矩阵分别管理版本。
- Preserve the difference between a character's claim and an established fact, current advantage and completed victory, conditional outcome and certainty. Do not add identity, age, gender, motives, or diagnoses to resolve uncertainty.
- For repeated sentences across adaptations, use source-span positions and actual bilingual alignment. Equal line counts, punctuation splitting, frequency, or identical Japanese alone cannot establish interchangeable Chinese. Reread affected scenes after applying choices.
- Keep control instructions outside translated prose; preserve native wrapping unless the selected adaptation contract calls for layout changes. Measure expanded names/macros, font advances, and punctuation rules; distinguish ordinary line breaks from engine paragraph/page controls.

仅在项目明确选用这套段内排版规则时，才查阅[分句、续行缩进与超宽折半](project-paragraph-reflow.md)。
