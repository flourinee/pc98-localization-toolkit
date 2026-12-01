---
name: localize-game-text-two-pass
description: Translate and review game scripts in contextual batches with accuracy and character-aware review, with optional separate polish passes. Use for terminology, branch-aware sentence consistency, restricted-content scope review, review provenance, human handoff, punctuation, and encoded text budgets.
---

# Two-Pass Game Localization


## 调用契约

PC-98 调用复用上游任务范围、配置和有效交接，开工询问主要关键契约项并复用本会话已有确认，常规实现由执行者自主完成；翻译忠实可靠，打包前通过静态校验。公共约定见[执行契约](../pc98-runtime/USAGE.md)。独立使用时采用当前任务约定；用户明确的范围与关闭选项优先。

PC-98 翻译接收上游已完成的[全游戏提取交接](../build-pc98-text-toolchain/references/full-extraction-gate.md)。有效结论直接复用，缺失、变更或矛盾时由提取责任方补齐。

PC-98 的 `translation_subagents` 允许按需要使用子代理；关闭后由主执行者工作。`skip_second_pass_and_review=true` 选择仅初翻流程：只执行初翻和静态技术检查，跳过复译、润色与语义校对，不伪造完成记录。关闭动态检查只禁止游戏／原驱动／模拟器验证，保留静态检查及可逆交接。已确认的上游选择直接继承。

PC-98 交付以忠实、准确、上下文一致与完整覆盖为契约。执行者按需要组织阅读和复核；`require_two_pass`、`require_independent_review`、`require_full_read` 记录显式选用的方法。仅对实际完成的方法记录身份和证据。

Translate and review the requested scope yourself unless the user has chosen another translation workflow. Read the complete relevant scenes, branches, and approved terminology; for a whole-game task, inventory the full corpus. Do not treat isolated rows as independent sentences or impose a genre voice that the source does not have.

## Text, controls and developer choice

Before translating, the project adapter separates translatable prose from control instructions, operands and substitution bindings. Translate only the prose; keep control effects as read-only context and merge structure at build time. Preserve source bytes and anchors for reconstruction; separating controls does not mean discarding them or guessing their syntax.

Ask the developer before translation whether faithful localization may reorder presentation or wording, split/merge text, add contextual slang or short translator notes, and adjust controls even when source and target units no longer correspond one-to-one. Reuse an explicit answer for the current scope. For PC-98, `allow_localized_adaptation=null|false|true` carries this choice; other platforms use their project contract. Without an answer, continue preparation but do not start translation.

When allowed, retain a complete source-to-target mapping, target order, additions and control-change plan. The project adapter owns structural rebuilding and corresponding static checks. Existing fixed-ID CSV and ledger tools retain their original contracts; see the [PC-98 adaptation handoff](../translate-pc98-text/references/translation-contract.md#localized-adaptation).

## Establish the Current Text

- Identify the actual master files and effective translation fields, including locked-slot overrides and later approved revisions. A release folder, old review export, or populated `polished` column does not establish the current approved text.
- Separate prose from condition expressions, binary headers, internal lookup tables, resource keys, empty rows, and intentionally retained names. Give each exclusion a reason; do not count it as translated dialogue.
- Preserve stable IDs and source bytes. Record source and effective-translation fingerprints for review and import. Keep user edits and accepted later revisions when resuming.
- 确认为重译时，从原文和本轮批准的术语表重新建批。历史废稿可按版本追溯，但要从翻译上下文、翻译记忆的自动匹配和回写来源中隔离。续做时仍保留已获认可的修改。

## Suggested methods

When restricted content is encountered, bulk exclusions are proposed, or old exclusions are disputed, first read [branch-level scope review](references/restricted-content-scope-review.md). Follow actual branches and complete semantic spans; do not inherit an exclusion from a whole page, nearby scene, or unrelated character. Keep source-scope review separate from translation review, preserve the user's selected review/runtime settings, and retain per-ID decisions and unresolved evidence.

The following passes are a useful recipe. Select and combine them to meet the delivery contract; a user-requested two-pass workflow uses both passes.

1. **Context preparation:** read the relevant source text, control-rendered punctuation metadata, scene order, speaker identities, branches, and the reviewed terminology table. Build character voice notes and scene summaries.
2. **First-pass translation:** translate in scene-sized batches. Preserve facts, intent, relationships, uncertainty, register, and line function. Apply the approved terminology exactly unless the source clearly uses a variant.
3. **Second-pass polish:** reread the source alongside neighboring translated lines. Improve continuity, Chinese syntax, punctuation and rhythm while preserving the source's established tone and each character's personality, without adding or deleting information.
4. **Accuracy review:** check every polished line against the source and first pass. Resolve pronouns, subjects omitted in Japanese, tense/aspect, negation, numbers, names, clues, and branch conditions.
5. **Technical review:** merge literal punctuation with control-rendered punctuation, remove accidental duplicates, encode through the final font map, audit parser collisions, and enforce the total byte budget.
6. **Branch review:** follow branch targets and variable substitutions, not only neighboring file offsets. Protect placeholders and review every reachable variant.

For shared archives, bind text IDs to consumers, conditions, speaker selection, and substitution sites. An adjacent ID, suffix, pronoun, or actor name alone does not prove who speaks. Separate the player, performer, fictional role, narrator, and quoted speaker. Keep unresolved identities explicit.

## Translation Rules

When faithful translation and later content editing are separate assignments, read [faithfulness and content notes](references/faithfulness-and-content-notes.md). Preserve source facts in permitted translations and record follow-up concerns separately. Treat adult-status or prior-review statements as attributed project context, not as a blanket override of explicit contradictory source facts or applicable content limits.

- 动笔前通读本次范围的文本及相关分支，共用一份有版本的权威术语表，以已审定的推荐译名为准。事先记明项目对可处理的敏感／露骨内容采用的翻译尺度，以及允许保留原文的词项和场合（如职员表中的笔名、惯用缩写）。
- 初译先核对谁对谁做了什么、动作已发生还是仍在进行、成立的条件及否定范围。保留原作的含混处。原文没有的形容词、内心活动或环境描写一律不添。定稿可调整语序、节奏和口语表达，情绪强度与题材风格以原文为据。
- 主要人物共用一份角色矩阵，按说话人、受话人和剧情阶段记录自称、称呼、敬语层级及口癖。称呼变化若体现关系拉近、回忆或伪装揭露，按原文保留，并记下对应场景或文本 ID，供其他支线复核。
- 行宽拆开的同一句话，先在同一控制段内连读，理清整句语义，再按中文自然停顿分配到允许的行位。等待、清屏、分支、选项、赋值等控制边界两侧可以互作上下文，译文始终归回各自的段和行位。
- Translate punctuation as part of the sentence. Before adding a mark, check whether an adjacent control instruction already renders one or changes timing/cursor state.
- Prefer natural concise Chinese when storage is tight. Never solve capacity by deleting essential meaning.
- 分开保留初译和定稿。进入校对后冻结原文与初译，修订只写入定稿层。能指出错漏、指代、声线、术语或标点等具体问题时，作足以修复问题的最小改动，保留符合原作的原有说法。
- 用脚本扫描全量专名、技能名和菜单项。结合术语表的适用义项、场景、角色及全称／简称逐项判定命中，记录有原文依据的例外，禁止按字面全局替换。术语表与角色矩阵分别管理版本。
- Preserve the difference between a character's claim and an established fact, current advantage and completed victory, conditional outcome and certainty. Do not add identity, age, gender, motives, or diagnoses to resolve uncertainty.
- For repeated sentences across adaptations, use source-span positions and actual bilingual alignment. Equal line counts, punctuation splitting, frequency, or identical Japanese alone cannot establish interchangeable Chinese. Reread affected scenes after applying choices.
- Keep control instructions outside translated prose; preserve native wrapping unless the selected adaptation contract calls for layout changes. Measure expanded names/macros, font advances, and punctuation rules; distinguish ordinary line breaks from engine paragraph/page controls.

仅在项目明确选用这套段内排版规则时，才查阅[分句、续行缩进与超宽折半](references/project-paragraph-reflow.md)。选择 PC-98 平台或允许本地化调整，都不代表项目选用了这套排版规则。

## Evidence and Handoff

Track mechanical checks, full bilingual reading, limited review, decisions, applied edits, and runtime verification separately. A row may be revised and still have open questions.

校对结果由项目已有的导入脚本按稳定 ID 单向写回唯一主表，记录修改前后值、理由及依据。下批工作表从主表重新导出。静态门禁、字库增量核对和人工分层审读的判据见[两遍翻译校对细则](references/two-pass-localization-rubric.md)。

Keep per-row accuracy, terminology, and voice findings, context/evidence IDs, source/translation hashes, and pending actions. Frozen reviews describe their recorded revision; only current matching evidence counts toward current coverage. For content outside the permitted review scope, retain locators and non-graphic findings without reconstructing restricted text or relabeling partial review as complete.

For repeated-text reconciliation, review ledgers, resumed imports, and external handoffs, read [references/review-and-handoff.md](references/review-and-handoff.md). It includes the input contract for `scripts/audit_review_ledger.py`, a read-only consistency/coverage checker.

Use `scripts/make_context_batches.py` to propose neighboring and branch-target context; confirm group and speaker bindings before relying on it. Use `scripts/audit_localization.py` for mechanical column, terminology-candidate, placeholder, punctuation, and byte checks. Supply the game's placeholder regex, including non-ASCII substitution markers and retained controls. Its `ok` is not a semantic approval or full-game completion certificate.

For PC-98, inherit `enable_project_vcs` and `text_csv_layout` from the calling skill. Use the [three-phase/five-column exchange contract](../build-pc98-text-toolchain/references/minimal-csv.md), retaining full source and glossary context separately. When project VCS is enabled, checkpoint explicit changed files in Git/SVN instead of making backups. Literal C0/DEL and placeholder checks here are preliminary; the PC-98 unified audit also requires the [final-byte OP report](../build-pc98-text-toolchain/references/op-static-audit.md). Omitted review/runtime work never waives that report. These PC-98 contracts do not replace other platforms' field mappings or parser checks.
