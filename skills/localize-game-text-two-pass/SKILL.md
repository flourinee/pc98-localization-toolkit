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

- The reviewed “suggested translation” terminology column is authoritative.
- Preserve ambiguity when the source is ambiguous. Do not invent explanations to make a line smoother.
- Character voice affects diction and rhythm, not factual meaning.
- Horror atmosphere comes from restraint, timing, concrete imagery, and reaction—not arbitrary gore or added exclamations.
- B-movie energy may sharpen punch lines and panic, but plot facts and causality remain exact.
- Translate punctuation as part of the sentence. Before adding a mark, check whether an adjacent control instruction already renders one or changes timing/cursor state.
- Prefer natural concise Chinese when storage is tight. Never solve capacity by deleting essential meaning.
- When using two passes, keep their actual texts in separate columns through accuracy and technical QA.
- Version the terminology table and character bible separately from translated text. Record any deliberate exception.
- Scope terminology by scene, role, full name versus short name, and documented exceptions. Keyword matches are review candidates, not instructions for global substitution.
- Preserve the difference between a character's claim and an established fact, current advantage and completed victory, conditional outcome and certainty. Do not add identity, age, gender, motives, or diagnoses to resolve uncertainty.
- For repeated sentences across adaptations, use source-span positions and actual bilingual alignment. Equal line counts, punctuation splitting, frequency, or identical Japanese alone cannot establish interchangeable Chinese. Reread affected scenes after applying choices.
- Keep control instructions outside translated prose; preserve native wrapping unless the selected adaptation contract calls for layout changes. Measure expanded names/macros, font advances, and punctuation rules; distinguish ordinary line breaks from engine paragraph/page controls.

## Evidence and Handoff

Track mechanical checks, full bilingual reading, limited review, decisions, applied edits, and runtime verification separately. A row may be revised and still have open questions. Two identical pass texts are valid when both were actually reviewed; two populated columns do not prove two passes occurred.

Keep per-row accuracy, terminology, and voice findings, context/evidence IDs, source/translation hashes, and pending actions. Frozen reviews describe their recorded revision; only current matching evidence counts toward current coverage. For content outside the permitted review scope, retain locators and non-graphic findings without reconstructing restricted text or relabeling partial review as complete.

For repeated-text reconciliation, review ledgers, resumed imports, and external handoffs, read [references/review-and-handoff.md](references/review-and-handoff.md). It includes the input contract for `scripts/audit_review_ledger.py`, a read-only consistency/coverage checker.

Use `scripts/make_context_batches.py` to propose neighboring and branch-target context; confirm group and speaker bindings before relying on it. Use `scripts/audit_localization.py` for mechanical column, terminology-candidate, placeholder, punctuation, and byte checks. Supply the game's placeholder regex, including non-ASCII substitution markers and retained controls. Its `ok` is not a semantic approval or full-game completion certificate. Read [references/two-pass-localization-rubric.md](references/two-pass-localization-rubric.md) for detailed linguistic criteria.

For PC-98, inherit `enable_project_vcs` and `text_csv_layout` from the calling skill. Use the [three-phase/five-column exchange contract](../build-pc98-text-toolchain/references/minimal-csv.md), retaining full source and glossary context separately. When project VCS is enabled, checkpoint explicit changed files in Git/SVN instead of making backups. Literal C0/DEL and placeholder checks here are preliminary; the PC-98 unified audit also requires the [final-byte OP report](../build-pc98-text-toolchain/references/op-static-audit.md). Omitted review/runtime work never waives that report. These PC-98 contracts do not replace other platforms' field mappings or parser checks.
