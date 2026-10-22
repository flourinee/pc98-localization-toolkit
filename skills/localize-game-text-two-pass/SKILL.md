---
name: localize-game-text-two-pass
description: Translate and review game scripts in contextual batches with separate accuracy and character-aware polish passes. Use for terminology, branch-aware sentence consistency, restricted-content scope review, review provenance, human handoff, punctuation, and encoded text budgets.
---

# Two-Pass Game Localization


## PC-98 调用时复用选项确认

仅当由 PC-98 模块调用时，接收调用者已确认的选项、有效参数和 plan/profile 上下文，不重复询问同一选择。存在新参数或矛盾时只补充确认该部分；未启用的功能不自动执行。独立用于其他平台时保持原工作流，不要求 PC-98 配置。

PC-98 调用必须先满足[全游戏原文已全部提取](../build-pc98-text-toolchain/references/full-extraction-gate.md)这一固定前置条件。证据缺失、过期或有漏文时，术语译名、初翻、复译、译文语义校对、补译、翻译交接和译文回写等翻译活动全部标记 blocked（full-source-extraction-incomplete），不启动主执行者翻译、翻译子代理或本地模型；可继续原文提取、覆盖核验及不生成译文的源文范围分类。部分 CSV、章节、全文快照和跳过校对开关均不能解除翻译阻塞。上游必须提供已核对的完整提取证据，而非仅声称“已有文本”。

PC-98 的 `translation_subagents` 同时控制初翻与校对子代理；关闭后由主执行者工作。`skip_second_pass_and_review=true` 覆盖下方默认两遍流程：只执行初翻和静态技术检查，跳过复译、润色与语义校对，不伪造完成记录。关闭动态检查只禁止游戏／原驱动／模拟器验证，保留静态检查及可逆交接。已确认的上游选择直接继承。

PC-98 初翻与校对均以忠实、可靠、准确为首要标准。校对子代理必须通读完整原文、现有译文和完整术语表，再对交付范围逐句核对，不能用摘要、抽样或局部术语替代全文。分页读取时保留真实进度；未读完不得声明已读。记录全文上下文文件及哈希、full_text_read 和 terminology_read，变更后的最终文本重新绑定审校指纹。本地模型候选仍走此流程，不因模型返回成功而自动通过校对。

Translate and review the requested scope yourself unless the user has chosen another translation workflow. Read the complete relevant scenes, branches, and approved terminology; for a whole-game task, inventory the full corpus. Do not treat isolated rows as independent sentences or impose a genre voice that the source does not have.

## Establish the Current Text

- Identify the actual master files and effective translation fields, including locked-slot overrides and later approved revisions. A release folder, old review export, or populated `polished` column does not establish the current approved text.
- Separate prose from condition expressions, binary headers, internal lookup tables, resource keys, empty rows, and intentionally retained names. Give each exclusion a reason; do not count it as translated dialogue.
- Preserve stable IDs and source bytes. Record source and effective-translation fingerprints for review and import. Keep user edits and accepted later revisions when resuming.

## Required Passes

When restricted content is encountered, bulk exclusions are proposed, or old exclusions are disputed, first read [branch-level scope review](references/restricted-content-scope-review.md). Follow actual branches and complete semantic spans; do not inherit an exclusion from a whole page, nearby scene, or unrelated character. Keep source-scope review separate from translation review, preserve the user's selected review/runtime settings, and retain per-ID decisions and unresolved evidence.

1. **Context preparation:** read all source text, control-rendered punctuation metadata, scene order, speaker identities, branches, and the reviewed terminology table. Build character voice notes and scene summaries.
2. **First-pass translation:** translate in scene-sized batches. Preserve facts, intent, relationships, uncertainty, register, and line function. Apply the approved terminology exactly unless the source clearly uses a variant.
3. **Second-pass polish:** reread the source alongside neighboring translated lines. Improve continuity, Chinese syntax, punctuation and rhythm while preserving the source's established tone and each character's personality, without adding or deleting information.
4. **Accuracy review:** check every polished line against the source and first pass. Resolve pronouns, subjects omitted in Japanese, tense/aspect, negation, numbers, names, clues, and branch conditions.
5. **Technical review:** merge literal punctuation with control-rendered punctuation, remove accidental duplicates, encode through the final font map, audit parser collisions, and enforce the total byte budget.
6. **Branch review:** follow branch targets and variable substitutions, not only neighboring file offsets. Protect placeholders and review every reachable variant.

For shared archives, bind text IDs to consumers, conditions, speaker selection, and substitution sites. An adjacent ID, suffix, pronoun, or actor name alone does not prove who speaks. Separate the player, performer, fictional role, narrator, and quoted speaker. Keep unresolved identities explicit.

## Translation Rules

When faithful translation and later content editing are separate assignments, read [faithfulness and content notes](references/faithfulness-and-content-notes.md). Preserve source facts in permitted translations and record follow-up concerns separately. Treat adult-status or prior-review statements as attributed project context, not as a blanket override of explicit contradictory source facts or applicable content limits.

- The reviewed “suggested translation” terminology column is authoritative.
- Preserve ambiguity when the source is ambiguous. Do not invent explanations to make a line smoother.
- Character voice affects diction and rhythm, not factual meaning.
- Horror atmosphere comes from restraint, timing, concrete imagery, and reaction—not arbitrary gore or added exclamations.
- B-movie energy may sharpen punch lines and panic, but plot facts and causality remain exact.
- Translate punctuation as part of the sentence. Before adding a mark, check whether an adjacent control instruction already renders one or changes timing/cursor state.
- Prefer natural concise Chinese when storage is tight. Never solve capacity by deleting essential meaning.
- Keep both passes in separate columns until accuracy and technical QA are complete.
- Version the terminology table and character bible separately from translated text. Record any deliberate exception.
- Scope terminology by scene, role, full name versus short name, and documented exceptions. Keyword matches are review candidates, not instructions for global substitution.
- Preserve the difference between a character's claim and an established fact, current advantage and completed victory, conditional outcome and certainty. Do not add identity, age, gender, motives, or diagnoses to resolve uncertainty.
- For repeated sentences across adaptations, use source-span positions and actual bilingual alignment. Equal line counts, punctuation splitting, frequency, or identical Japanese alone cannot establish interchangeable Chinese. Reread affected scenes after applying choices.
- Preserve native wrapping unless the task calls for layout changes. Measure expanded names/macros, font advances, and punctuation rules; distinguish ordinary line breaks from engine paragraph/page controls.

## Evidence and Handoff

Track mechanical checks, full bilingual reading, limited review, decisions, applied edits, and runtime verification separately. A row may be revised and still have open questions. Two identical pass texts are valid when both were actually reviewed; two populated columns do not prove two passes occurred.

Keep per-row accuracy, terminology, and voice findings, context/evidence IDs, source/translation hashes, and pending actions. Frozen reviews describe their recorded revision; only current matching evidence counts toward current coverage. For content outside the permitted review scope, retain locators and non-graphic findings without reconstructing restricted text or relabeling partial review as complete.

For repeated-text reconciliation, review ledgers, resumed imports, and external handoffs, read [references/review-and-handoff.md](references/review-and-handoff.md). It includes the input contract for `scripts/audit_review_ledger.py`, a read-only consistency/coverage checker.

Use `scripts/make_context_batches.py` to propose neighboring and branch-target context; confirm group and speaker bindings before relying on it. Use `scripts/audit_localization.py` for mechanical column, terminology-candidate, placeholder, punctuation, and byte checks. Supply the game's placeholder regex, including non-ASCII substitution markers and retained controls. Its `ok` is not a semantic approval or full-game completion certificate. Read [references/two-pass-localization-rubric.md](references/two-pass-localization-rubric.md) for detailed linguistic criteria.

For PC-98, inherit `enable_project_vcs` and `text_csv_layout` from the calling skill. Use the [three-phase/five-column exchange contract](../build-pc98-text-toolchain/references/minimal-csv.md), retaining full source and glossary context separately. When project VCS is enabled, checkpoint explicit changed files in Git/SVN instead of making backups. Literal C0/DEL and placeholder checks here are preliminary; the PC-98 unified audit also requires the [final-byte OP report](../build-pc98-text-toolchain/references/op-static-audit.md). Omitted review/runtime work never waives that report. These PC-98 contracts do not replace other platforms' field mappings or parser checks.
