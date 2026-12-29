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

保留原始字节与定位信息。按已确认的结构位置或默认偏移回插一次。独立的指令、操作数和跳转目标由项目适配器在构建时复原。译者可以读取其语义说明。

Ask the developer before translation whether faithful localization may reorder presentation or wording, split/merge text, add contextual slang or short translator notes, and adjust controls even when source and target units no longer correspond one-to-one. Reuse an explicit answer for the current scope. For PC-98, `allow_localized_adaptation=null|false|true` carries this choice; other platforms use their project contract. Without an answer, continue preparation but do not start translation.

If an approved adaptation changes the correspondence of units or controls, retain the source-to-target mapping, target order, additions and control-change plan. Use the project adapter for those units. The generic offset restorer handles fixed units with unchanged inline items. Record the developer's choice in the handoff when the calling skill lacks the configuration field. See the [PC-98 translation contract](../translate-pc98-text/references/translation-contract.md).

## Establish the Current Text

- Identify the actual master files and effective translation fields, including locked-slot overrides and later approved revisions. A release folder, old review export, or populated `polished` column does not establish the current approved text.
- Separate prose from condition expressions, binary headers, internal lookup tables, resource keys, empty rows, and intentionally retained names. Give each exclusion a reason; do not count it as translated dialogue.
- Preserve stable IDs and source bytes. Record source and effective-translation fingerprints for review and import. Keep user edits and accepted later revisions when resuming.
- 确认为重译时，从原文和本轮批准的术语表重新建批。历史废稿可按版本追溯，但要从翻译上下文、翻译记忆的自动匹配和回写来源中隔离。续做时仍保留已获认可的修改。

## One translation followed by quality review

- **只查一句**。先看稳定 ID、上下文、说话人与对象、有效术语。同一语义组要连读，互斥分支分开取证。PC-98 可用 [CSV 滑动窗口](../translate-pc98-text/references/csv-window.md)。读取窗口不算全文验收。
- **实际翻译或校对**。按[完整流程与逐条规则](references/contextual-workflow.md)通读任务范围及相关分支。依原作核对事实与否定范围、角色身份与称谓、中文表达和原作风格。保留原文与初稿，修正写入终稿。恢复结构后检查字形、容量、控制与执行分支。
- **确定工作范围**。遇到受限内容、批量排除或历史排除争议时，先按[分支细化审核](references/restricted-content-scope-review.md)确认各 ID 的实际语境，不用整页或邻近人物代替判断。
- **机械检查**。`scripts/make_context_batches.py` 生成相邻记录和分支候选。`scripts/audit_localization.py` 检查术语、标记、标点和编码，结果不能代替语言审校。按任务需要取证，不默认展开全部表格、历史笔记或音频。

## Evidence and Handoff

回写和交付前按[证据清单](references/evidence-checklist.md)逐项核验版本、审读方法、原因和待办。按稳定 ID 通过现有导入器更新唯一主表，保留回插前后的证据。机械检查、人工审读、独立复核和实机验证分别记录，未执行的项目不得标成通过。PC-98 发行保留[最终字节 OP 审计](../build-pc98-text-toolchain/references/op-static-audit.md)，按项目决定使用版本管理和 CSV 视图。
