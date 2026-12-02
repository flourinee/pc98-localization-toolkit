---
name: localize-game-text-two-pass
description: Translate game scripts once in contextual batches, then proofread against the source for faithful wording, character voice, natural Chinese, and source style. Use for terminology, branch-aware consistency, justified quality tradeoffs, review provenance, handoff, punctuation, and encoded text budgets.
---

# Game Translation and Quality Review

现行流程为“结构分离 → 一遍纯文本翻译 → 纯文本校对 → 按偏移回插 → 技术验收”。一遍翻译同时完成下列四项质量要求及中日语言差异的本地化处理；校对负责逐项检查、定位问题并作必要修正，不另行从头翻译或例行全篇润色。技能标识和文件路径保留旧名以兼容现有调用。

## 翻译质量与取舍优先级

翻译和校对共用[四项质量要求、退让条件与记录方式](references/translation-quality.md)。校对时把每项结论绑定到实际审读的文本版本。

### 日译中的语言差异与润色

翻译时需要注意中文和日文之间的差别，充分发挥目标语种优势，以进行更好的本地化润色。

在准确忠实、角色身份与个性化用语得到保留的基础上，结合语境处理语序、句式、省略、修饰关系、信息组织、语气和节奏等差异，运用目标语言自然的句式、词语搭配和衔接方式。避免机械照搬原文结构或套用单一转换模板；省略成分仅在上下文有明确依据且表达确有需要时补出。此项属于第 3 级本地化润色，须保持原有语义关系、时间顺序、信息焦点、歧义和人物口吻，不以目标语言优势为由增写内容或大幅偏离原文用词。

进行日译中、润色或相关语义复核时，阅读[中日语言差异与本地化讨论](references/japanese-chinese-localization.md)，结合其中的语境例句判断语序、信息焦点、省略、敬语、词义和文化表达，不将示例当作固定替换规则。

### 翻译前分离与校对后回插

译者和校对者读取纯正文及独立的语义上下文。按[结构分离与回插契约](references/text-structure-roundtrip.md)保存结构映射，在校对后恢复结构并交付最终文本。

## 调用契约

PC-98 调用复用上游任务范围、配置和有效交接，开工询问主要关键契约项并复用本会话已有确认，常规实现由执行者自主完成；翻译忠实可靠，打包前通过静态校验。公共约定见[执行契约](../pc98-runtime/USAGE.md)。独立使用时采用当前任务约定；用户明确的范围与关闭选项优先。

PC-98 翻译接收上游已完成的[全游戏提取交接](../build-pc98-text-toolchain/references/full-extraction-gate.md)。有效结论直接复用，缺失、变更或矛盾时由提取责任方补齐。

PC-98 的 `translation_subagents` 允许按需要使用子代理；关闭后由主执行者工作。默认一次翻译后执行校对。仅当用户另行选择 `skip_second_pass_and_review=true` 时，交付一次翻译与静态技术检查，语义校对保持未执行；译者仍需完成四项要求，不把自然表达和风格留给不存在的后续轮次。关闭动态检查只禁止游戏／原驱动／模拟器验证，保留静态检查及可逆交接。已确认的上游选择直接继承。

PC-98 交付以四项质量要求、上下文一致与完整覆盖为契约。现行流程保持 `require_two_pass=false`，校对不等于第二遍翻译；该旧选项仅为用户另行明确要求两遍的任务保留。`require_independent_review`、`require_full_read` 记录显式选用的方法，全文风格理解的实质要求仍适用。仅对实际完成的方法记录身份和证据。

Translate and review the requested scope yourself unless the user has chosen another translation workflow. Read the complete relevant scenes, branches, and approved terminology; for a whole-game task, inventory the full corpus. Do not treat isolated rows as independent sentences or impose a genre voice that the source does not have.

## Text, controls and developer choice

保留原始字节与定位信息。文本单元内的标记按上述固定偏移规则在校对后回插一次。独立的指令、操作数和跳转目标由项目适配器在构建时复原。译者可以读取其语义说明。

Ask the developer before translation whether faithful localization may reorder presentation or wording, split/merge text, add contextual slang or short translator notes, and adjust controls even when source and target units no longer correspond one-to-one. Reuse an explicit answer for the current scope. For PC-98, `allow_localized_adaptation=null|false|true` carries this choice; other platforms use their project contract. Without an answer, continue preparation but do not start translation.

If an approved adaptation changes the correspondence of units or controls, retain the source-to-target mapping, target order, additions and control-change plan. Use the project adapter for those units. The generic offset restorer handles fixed units with unchanged inline items. Record the developer's choice in the handoff when the calling skill lacks the configuration field. See the [PC-98 translation contract](../translate-pc98-text/references/translation-contract.md).

## Establish the Current Text

- Identify the actual master files and effective translation fields, including locked-slot overrides and later approved revisions. A release folder, old review export, or populated `polished` column does not establish the current approved text.
- Separate prose from condition expressions, binary headers, internal lookup tables, resource keys, empty rows, and intentionally retained names. Give each exclusion a reason; do not count it as translated dialogue.
- Preserve stable IDs and source bytes. Record source and effective-translation fingerprints for review and import. Keep user edits and accepted later revisions when resuming.
- 确认为重译时，从原文和本轮批准的术语表重新建批。历史废稿可按版本追溯，但要从翻译上下文、翻译记忆的自动匹配和回写来源中隔离。续做时仍保留已获认可的修改。

## One translation followed by quality review

When restricted content is encountered, bulk exclusions are proposed, or old exclusions are disputed, first read [branch-level scope review](references/restricted-content-scope-review.md). Follow actual branches and complete semantic spans; do not inherit an exclusion from a whole page, nearby scene, or unrelated character. Keep source-scope review separate from translation review, preserve the user's selected review/runtime settings, and retain per-ID decisions and unresolved evidence.

Complete one contextual translation, then review that translation against the source and all four quality requirements. The translator owns accuracy, voice, naturalness, and style together; review is verification and necessary correction, not a scheduled second translation.

1. **Context and structure preparation:** read scene order, speakers, branches, terminology and structural semantics. Separate confirmed inline structure into a fingerprinted sidecar; preserve ordinary punctuation in the plain prose. Keep raw source and native offsets independently, and prove no-edit restoration.
2. Translate the plain prose in complete scenes. Use the [quality contract](references/translation-quality.md) and apply approved terms within their scope. Leave structural items in the sidecar for restoration.
3. Proofread each translated line against its plain source and context. Record findings against the [quality contract](references/translation-quality.md) and leave unresolved findings open.
4. **Corrections and acceptance:** correct identified problems, reread affected context, and bind findings to the actual final text. A correct line can remain unchanged. Corrections do not constitute a second translation pass and must not be recorded as one. Resolve pronouns, omitted subjects, tense/aspect, negation, quantities, clues, and branch conditions without inventing information.
5. After proofreading, use the [structure restoration contract](references/text-structure-roundtrip.md). Record the insertions and the fingerprints of the reviewed prose and restored text.
6. **Technical review:** check restored structure, control-rendered punctuation and any accidental literal duplicates, encode through the final font map, audit parser collisions, and enforce the total byte budget. Structural validity is checked after reinsertion; plain candidates are not importable final text.
7. **Branch review:** follow branch targets and restored variable substitutions, not only neighboring file offsets. Verify every reachable variant without dropping or relocating structural items outside the restoration contract.

For shared archives, bind text IDs to consumers, conditions, speaker selection, and substitution sites. An adjacent ID, suffix, pronoun, or actor name alone does not prove who speaks. Separate the player, performer, fictional role, narrator, and quoted speaker. Keep unresolved identities explicit.

## Translation Rules

When faithful translation and later content editing are separate assignments, read [faithfulness and content notes](references/faithfulness-and-content-notes.md). Preserve source facts in permitted translations and record follow-up concerns separately. Treat adult-status or prior-review statements as attributed project context, not as a blanket override of explicit contradictory source facts or applicable content limits.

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

仅在项目明确选用这套段内排版规则时，才查阅[分句、续行缩进与超宽折半](references/project-paragraph-reflow.md)。选择 PC-98 平台或允许本地化调整，都不代表项目选用了这套排版规则。

## Evidence and Handoff

Track mechanical checks, full bilingual reading, limited review, decisions, applied edits, and runtime verification separately. A row may be revised and still have open questions. Identical submitted and accepted texts are valid after actual review; two populated columns do not prove two translations or any review occurred.

校对结果由项目已有的导入脚本按稳定 ID 单向写回唯一主表，记录修改前后值、理由及依据。下批工作表从主表重新导出。静态门禁、字库增量核对和人工分层审读的判据见[翻译与校对细则](references/two-pass-localization-rubric.md)。

Keep per-row findings for all four requirements and terminology, context/evidence IDs, raw/plain source hashes, reviewed plain-text and restored-final hashes, structure-map identity, tradeoff reasoning, and pending actions. Bind the existing final-text ledger only after restoration; retain plain-text review and restoration reports as linked evidence. Use referenced notes for naturalness/style findings; unresolved issues belong in pending_actions. Frozen reviews describe their recorded revision; only current matching evidence counts toward current coverage. For content outside the permitted review scope, retain locators and non-graphic findings without reconstructing restricted text or relabeling partial review as complete.

For repeated-text reconciliation, review ledgers, resumed imports, and external handoffs, read [references/review-and-handoff.md](references/review-and-handoff.md). It includes the input contract for `scripts/audit_review_ledger.py`, a read-only consistency/coverage checker.

Use `scripts/make_context_batches.py` to propose neighboring and branch-target context; confirm group and speaker bindings before relying on it. Use `scripts/audit_localization.py` for mechanical column, terminology-candidate, placeholder, punctuation, and byte checks. Supply the game's placeholder regex, including non-ASCII substitution markers and retained controls. Its `ok` is not a semantic approval or full-game completion certificate.

For PC-98, inherit `enable_project_vcs` and `text_csv_layout` from the calling skill. Use the [three-phase/five-column exchange contract](../build-pc98-text-toolchain/references/minimal-csv.md), retaining full source and glossary context separately. When project VCS is enabled, checkpoint explicit changed files in Git/SVN instead of making backups. Literal C0/DEL and placeholder checks here are preliminary; the PC-98 unified audit also requires the [final-byte OP report](../build-pc98-text-toolchain/references/op-static-audit.md). Omitted review/runtime work never waives that report. These PC-98 contracts do not replace other platforms' field mappings or parser checks.
