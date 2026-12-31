---
name: localize-game-text-two-pass
description: Translate game scripts once in contextual batches, then proofread against the source for faithful wording, character voice, natural Chinese, and source style. Use for terminology, branch-aware consistency, justified quality tradeoffs, review provenance, handoff, punctuation, and encoded text budgets.
---

# 游戏剧本一遍翻译与独立质量校对

当前标准流程为：**分离内嵌控制符 → 一遍纯文本翻译 → 独立纯文本校对 → 还原内嵌控制符 → 静态技术校验**。译者在第一遍翻译时就要同时落实忠实度、角色语气、自然中文表达和原作文风四项要求；校对者对照原文与前后文逐句核查、定位偏差并做必要修订，不再机械重翻整篇或做无差别二次改写（技能目录保留旧名 `localize-game-text-two-pass` 仅为兼容既有安装与配置引用）。

## 翻译质量标准与中日语言差异

译者与校对者统一参照[四项质量标准、受限退让原则与记录规范](references/translation-quality.md)，每条校对结论都需对应实际审阅的那一版译文哈希。

### 日译中的自然表达与分寸

日译中需要在准确传达原意、保留人物身份与说话习惯的前提下，顺应中文表达习惯理顺语序、长定语、被动句、主语省略与句间衔接，避免生硬照搬日文词序或死套固定句式模板；原文省略的主语或宾语只有在上下文依据确凿、且不补出来会导致中文费解或歧义时才适度补全。这类顺句属于自然表达层面的打磨，不能借口“润色”擅自加戏、改写因果先后、抹平原作刻意留下的双关歧义或改变人物口吻。具体语境例句见[中日语言差异与本地化讨论](references/japanese-chinese-localization.md)（结合场景灵活判断，不要把例句当成死板的查找替换表）。

### 翻译前拆开控制符、校对后还原

译者和校对者只编辑剥离了底层控制码的纯正文（控制指令含义通过独立的上下文说明提供）；按[控制符分离与还原说明](references/text-structure-roundtrip.md)保存好结构映射文件，等纯文本校对定稿后再一次性把控制符还原回去。

## 运行配置与审校分工

在 PC-98 项目中调用本技能时，直接继承上游已确认的任务范围与配置，详见[协作流程与配置说明](../pc98-runtime/USAGE.md)，并接收文本模块已完成核查的[全游戏原文提取结果](../build-pc98-text-toolchain/references/full-extraction-gate.md)（若发现原文仍有漏提或文件版本对不上，先交回提取模块补齐）。单独用于其他平台剧本译校时，按用户当前要求执行。

- **子代理与独立校对（默认开启）**：`translation_subagents` 默认为 `true`，且 `require_independent_review` 默认为 `true`，即默认要求审阅者与初稿译者不是同一个执行者（`review_agent != translation_agent`）。当 `translation_subagents=false` 由当前主 Agent 独立完成时，若未显式将 `require_independent_review` 设为 `false`，配置仍可正常运行，但翻译审计会如实提示缺少独立第三人审阅。
- **跳过校对模式**：只有用户明确指定 `skip_second_pass_and_review=true` 时，才只交付一遍初稿与静态技术检查（此时继承的默认审校要求会自动关闭，账本标记为未做人工／语义校对）；即便跳过校对，初稿译者依然要在这一遍里把四项质量要求做到位，不能把顺句工作推给并不存在的下一轮。
- **旧版双遍开关与全文通读**：`require_two_pass` 默认 `false`，仅在用户明确要求“额外做第二遍翻译”时开启，常规校对不计作第二遍翻译；`require_full_read` 开启时需登记绑定当前上下文哈希的全文与术语表通读记录。账本中只如实记录真正做过的审校工作。

除非用户指定了本地模型或其他外部译稿来源，否则由 Agent 亲自通读相关完整场景、剧情分支和已批准术语表后完成译校，绝不把剧本拆成孤立单行盲翻，也不强行套用原作没有的网文／舞台腔。

## 跨句调整开关（`allow_localized_adaptation`）

正式开翻前必须先向项目负责人确认：在忠实原意的前提下，是否允许调整台词出场先后或句序、拆分／合并相邻行、加入贴合语境的口语或简短注释，并相应改动控制指令（即便原文行与译文行不再一一对应）？同一会话已有明确答复时直接沿用；PC-98 项目将结果记入 `allow_localized_adaptation=null|false|true`（默认 `null` 代表尚未确认——拿到明确答复前可以先准备上下文与术语，但不要开始生成译文）。

如果负责人批准了跨行拆合或控制符改写，涉及改动的区间由项目适配器按源到目标映射表和控制变更计划处理；一对一保持不变的常规行继续使用通用偏移／锚点还原工具，详见 [PC-98 翻译与术语规范](../translate-pc98-text/references/translation-contract.md)。

## 动手前先理清当前有效底稿

- 认准唯一有效的文本主清单和当前生效译文列（含锁定槽位覆盖层及之前已确认的修订），不要把旧发布包、过期的校对导出表或残留的历史 `polished` 列误当成最新定稿。
- 把真正的台词正文与条件表达式、二进制文件头、内部查找表、资源键名、空行以及刻意保留不翻的原文名称区分开，每类不翻条目都写明原因，不混进已翻译台词字数里充数。
- 全程保留稳定记录 ID、原始字节与原文／译文哈希；中途续做时保留用户手改和已验收通过的修订；若用户明确要求推翻重译，则以原文和本轮术语表为准重新建批，把作废旧稿隔离在上下文提示词和自动匹配之外，防止旧错回流。

## 日常译校四步法

1. **定点查单句上下文**：核查单句或称谓时，先看稳定 ID、同路线前后对白、说话人与听话人以及命中术语；同一语义组连贯阅读，互斥分支分开看。PC-98 项目可用 [CSV 滑动窗口](../translate-pc98-text/references/csv-window.md) 快速定位（注意局部窗口查看不等于完成了全文通读）。
2. **按场景成批翻译与校对**：按照[场景化工作流与逐条细则](references/contextual-workflow.md)通读本批完整场景与关联分支，对照日文原文核查事实与否定范围、人物身份与敬语称谓、中文自然度及原作语气；保留原文和初稿列，修改统一写入终稿列，还原控制符后再核查字库覆盖、字节长度上限与分支跳转。
3. **遇到受限或争议范围先逐条核实**：碰到受限内容或历史成批排除行时，先按[分支范围审核说明](references/restricted-content-scope-review.md)逐个 ID 查清实际剧情分支与上下文，不用整页排除代替判断。
4. **运行自动化辅助检查**：用 `scripts/make_context_batches.py` 组织相邻行与分支上下文，用 `scripts/audit_localization.py` 检查术语漏用、占位符、连续标点和编码字节预算（机器脚本只能抓格式硬伤，不能代替语义校对）。

## 交付与账本核对

导回主清单前对照[交付核查清单](references/evidence-checklist.md)确认版本哈希、审校方式记录和遗留待办事项：按稳定 ID 原子更新主清单，把自动化格式检查、语义校对、独立审阅和实机测试分别如实记账，没跑过的环节绝不标为已通过。PC-98 工程在打包前还须通过重建脚本的 [OP 静态校验](../build-pc98-text-toolchain/references/op-static-audit.md)。
