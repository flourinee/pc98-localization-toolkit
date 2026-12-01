---
name: translate-pc98-text
description: "PC-98 文本一遍翻译与质量校对，逐项验收忠实、角色、自然表达与原作文风；支持漏译补译、本地模型、分支范围审核和冲突校验回写。"
---

# PC-98 一遍翻译与质量校对

## 输入契约

上游文本工具链负责全游戏原文完整提取，提供绑定当前源版本与适配器的完成结论。复用有效交接；结论缺失、版本变化或出现遗漏时补查并继续提取，翻译前置条件见[完整提取契约](../build-pc98-text-toolchain/references/full-extraction-gate.md)。

翻译前由项目适配器按真实引擎语法分离正文与控制符；只翻译分离后的正文。原控制符、参数、位置和变量绑定作为结构数据保留，其显示效果可提供只读上下文；构建时依据映射重新合并，不能把分离理解为删除。细则见[文本与控制分离](../build-pc98-text-toolchain/references/extractor-packer-contract.md#text-and-control-separation)。

## 本地化调整选择

翻译前向开发者询问：**是否允许在准确反映原意、保持翻译忠实可靠的基础上，为本地化调整文本出现顺序、语序，补充符合语境的俚语、短注释等，并相应调整控制符，即使原文与译文不再逐条对应？** 当前会话已有适用于本项目和范围的明确回答直接复用，不能从默认模板或“开始翻译”推断答案。

`allow_localized_adaptation` 为 null / false / true，默认 null。null 表示等待回答；false 保持来源单元对应、呈现顺序和控制语义，完成准确自然表达所需的语言转换；true 允许上述本地化调整及明确的多对多对应。该许可保留忠实可靠的质量要求，注释标为译者增补，不冒充原文事实。

实际跨条目重排、拆分合并或控制符改写由项目适配器处理，交付源／目标映射、目标顺序、增补说明和控制变更计划。通用 CSV 与本地模型入口仍生成固定 ID 的逐条候选，不直接实施结构调整；验收方式见[翻译契约](references/translation-contract.md#localized-adaptation)。

## 执行契约

依据[执行契约与配置](../pc98-runtime/USAGE.md)，复用用户任务、项目配置及有效上游交接。开工前集中询问主要关键契约项，当前会话已确认的项直接沿用；常规实现参数自主决定。参数说明见[本技能选项](references/options.md)，通过 `--config` 提供默认配置，命令行显式参数优先覆盖。

使用[通用翻译与校对方法](../localize-game-text-two-pass/SKILL.md)的[四项质量要求与严格退让条件](../localize-game-text-two-pass/SKILL.md#翻译质量与取舍优先级)、标点、审校指纹及可逆交接规则。一次翻译完成全部要求，再由校对逐项验收并修正；`translation_subagents` 只决定可用执行者，减少翻译轮次不等于跳过校对。

选择 `translation_backend`（agent 或 local-openai）；本地模型使用项目指定的 API 基址、模型 ID 与调用预算。总控传来的 `translation_options` 直接复用。本地模型只生成候选，初翻协调仍按 translation_subagents 分配，校对角色和跳过规则保持独立。详见[补译与本地模型](references/gap-exchange-and-local-model.md)。

## 质量与方法契约

一次翻译须同时达到准确忠实且用词贴近原文、角色身份与个性化用语、中文自然表达、基于全文理解的原作风格表达四项要求。充分分析并尝试合理方案后，只有证据表明无论怎样调整都极大概率无法完成，才可按 4→3→2→1 逐级作最小范围退让，并记录依据、尝试、理由、影响和版本。费时、难译或暂时缺上下文不构成理由。校对逐项核验完成情况和退让资格，有限退让不能计为全部达标；连忠实准确也不能保证的条目保持不可靠或未决。

翻译时需要注意中文和日文之间的差别，充分发挥目标语种优势，以进行更好的本地化润色。按[语言差异与润色要求](../localize-game-text-two-pass/SKILL.md#日译中的语言差异与润色)结合语境处理语序、句式、省略、修饰关系、信息组织、语气和节奏，采用自然的目标语言表达，并保持忠实准确与人物口吻。

日译中时阅读[中日语言差异与本地化讨论](../localize-game-text-two-pass/references/japanese-chinese-localization.md)，将语言判断与文本框、控制符、分支和实际替换值一起核对。

第 3 项明确检查并避免照搬日语谓语后置语序（SOV）、机械被动式及破坏连贯性的断裂碎句，按语义关系组织自然中文，保留必要的被动视角和有原文依据的停顿、短句。

现行流程保持 `require_two_pass=false`、`skip_second_pass_and_review=false`，执行一遍翻译与质量校对。旧 `require_two_pass` 仅供用户另行明确要求额外翻译时使用，不能把校对算作第二遍；`require_full_read` 和 `require_independent_review` 仍为显式方法选项，四项质量目标不因此免除。审校完成依据当前文本指纹、逐项质量结论和覆盖范围，方法记录只描述实际执行过的工作。

需要全文快照时使用 `scripts/prepare_full_context.py`；文件本身是上下文资源。实际选用全文阅读时记录 `full_text_read`、`terminology_read` 与 `full_read_context`，可由专用检查核验。

## 输入与术语

遇到受限内容、拟成批排除或复核旧排除项时，先按[分支细化审核](../localize-game-text-two-pass/references/restricted-content-scope-review.md)追踪真实分支、角色/时间线和完整语义单元，逐 ID 记录允许、局部排除或未决依据。不得按整页、同场景或角色未成年一律排除；源文范围审核与译文审校分别记账，恢复项没有有效终稿时仍待翻译。

用户要求忠实翻译、由工作人员后续修改内容时，沿用 [忠实翻译与后续复核](../localize-game-text-two-pass/references/faithfulness-and-content-notes.md)：保留可处理原文的年龄、关系、语气与歧义，问题单独记录，不把后续修改提前写进译文。项目审查/成年声明注明来源与版本；实际未处理的条目保留安全定位，不据声明自动补成已完成。

- 使用 [文本工具链](../build-pc98-text-toolchain/SKILL.md) 的主清单作为正文、控制及译文来源。先核对已接受修订、锁定槽和按明确顺序提供的覆盖层。
- 术语表与人物设定独立版本化。批准译名、别名、全名／简称、场景／角色作用域及有理由的例外按 [术语与审校契约](references/translation-contract.md) 管理。
- `scripts/terminology.py` 校验术语结构和冲突，输出待复核候选；不自动替换译文，不把关键词匹配当作说话人或语义证明。
- `scripts/prepare_context.py` 读取完整场景、已确认分支和消费者上下文，不按固定行数拆场景。未知说话人和未确认边保留显式标记；分支目标文本不等于顺序执行。

## 结构分离、翻译、校对与回插

执行[纯文本与结构回插契约](../localize-game-text-two-pass/references/text-structure-roundtrip.md)。翻译前分离特殊符号、控制符、内联命令、变量和占位符，保留普通标点；结构本体、顺序和句内 Unicode 码点偏移另存，原文件字节偏移不变。译者和语言校对只处理纯文本，结构语义另作上下文。

正文校对后，按 `min(保存的纯文本偏移, 校对后正文长度)` 回插原结构项，越界项目追加该句／单元末尾，同位置保持原顺序。必须先回插，再将采用文本写回主清单并做 OP、控制符和编码验收；不直接导入纯文本候选。

1. 确认开发者的本地化调整选择，理解全文和术语后按完整场景翻译一次纯文本，在该次译文中完成四项质量要求和本地化处理，保留独立的纯文本初稿及结构映射。`translation_subagents=true` 时可按需委派，false 时由主执行者处理。agent 后端使用共用分离工具／项目适配器；local-openai 后端由 `local_model.py` 准备纯文本视图，保存 `structures.json`、`plain-review.json` 及待校对 CSV。不要把自然表达或文风留给另一轮翻译。
2. 校对对照纯文本原文和上下文，逐项检查四项要求及严格退让依据，按第 3 项处理语序、被动式和连贯性问题。只作必要修正并重查受影响上下文。校对后使用 `scripts/restore_text_structure.py` 或项目适配器回插，再将采用文本写入主清单 `translation_final` 并绑定最终指纹，关联纯文本校对和回插报告；无问题时正文可与初稿相同。主清单中的译文字段使用恢复结构后的文本，`translation_second` 保留历史兼容，不复制校对结果冒充第二遍。
3. 仅当用户另行选择跳过校对时，`skip_second_pass_and_review=true` 才生效；译者仍需在一次翻译中完成四项要求，并回插结构及执行技术检查。若本次任务包含直接构建，可将用户选择采用且已回插的译文写入 `translation_final`，但必须标注 `draft-only/unreviewed`，不能伪造审校账本；审计不会自动把空终稿替换为初稿。
4. 执行校对时，主执行者处理意见，记录采纳、未采纳依据及待解决事项。记录实际 `translation_agent` 和 `review_agent` 身份；主执行者自校时可以相同，不冒充独立代理。两列文本或两个身份字段本身不证明做过审校。最终审校记录绑定实际最终文本；旧审校保留历史覆盖范围。
5. 通过带指纹 CSV 视图回导主清单；保留有依据的排除项。工具不得把条件表达式、资源键或未触发文本混算为已翻译对白。

## 漏译、补译与主线回写

`scripts/translation_gaps.py scan` 区分缺少终稿、只有初稿，以及同原文／残留假名的疑似项；姓名和术语可能合法保留，不能自动判作漏译。锁定行、非编辑范围和覆盖层控制的条目不直接写进主线。

`export` 生成带基线指纹的 translations.csv、batch.json、full-context.json、扫描报告及本项目专用 HANDOFF.md。交接说明列出项目／源身份、本批范围、文件用途、实际运行设置、翻译校对要求和回写步骤；可用 --project-name 与 --handoff-notes 传入项目名称及补充说明。沿用已知项目名称与已确认选项，不混入其他项目要求；详见[单项目交接](references/project-gap-handoff.md)。

默认完整 CSV 只修改候选 translation、decision、comment；`text_csv_layout=minimal` 保留五列及配套 decisions.json。两种模式都是 decision=accept 才回写，pending/skip 保持主线，见[五列 CSV](../build-pc98-text-toolchain/references/minimal-csv.md)。本地生成后的正文校对使用 `plain-review.json` 和最新纯文本候选；回插后再用 `review-context` 绑定完整最终文本及原始上下文。含 `structures.json` 的候选目录会被直接导入检查拒绝，必须采用回插输出目录。交接文件不代替全量提取、范围或审校证据；有受限记录不能复制进快照时，由项目适配器采用引用型交接。

`import` 将已接受的条目原子回写明确指定的主清单；--check 只读预检。源、术语、覆盖层或待写行基线冲突时整批停止；主线其他行的新改动保留。用户已要求回写且选择明确时直接执行 import，无需额外重复确认。导入记录不代表审校通过；回写后重新核验当前审校指纹、漏译、字库覆盖、编码和容量，并让总控更新主清单产物及下游失效状态。

## 审计与交接

```powershell
python scripts/prepare_context.py --manifest work/text-manifest.json --out work/context.json
python scripts/terminology.py --terminology work/terminology.json --manifest work/text-manifest.json --report work/terms-report.json
python scripts/audit_translation.py --manifest work/text-manifest.json --terminology work/terminology.json --ledger work/reviews.jsonl --map work/font-map.json --op-report work/op-audit.json --report work/translation-audit.json
```

按需传 `--overrides`、项目 `--placeholder-regex` 和 `--max-total-bytes`。统一入口分别报告术语候选、机械结果、审校账本完整性及独立校对缺口。保留通用流程的冻结审校、逐句对齐、原子导入和冲突拒绝；对外发送仍须遵循用户选择与授权。

用户另行选择跳过校对时，审计允许不传 `--ledger`，返回 `completion_scope=mechanical-only`、`review_complete=false`。该模式的成功仅表示静态检查通过；一遍翻译流程本身不启用此跳过选项。关闭子代理但保留校对时仍需真实账本，独立性缺口单列报告。`allow_runtime_checks=false` 不关闭这些静态审计。

最终字节必须先通过文本模块的 [OP 静态验收](../build-pc98-text-toolchain/references/op-static-audit.md)，再把报告传给统一审计。分别报告 `encoded_text` 和 `controls`；通用逐条对应路径中的控制符保持原语义，不能丢失或被文本吞并。实际采用结构性本地化时，项目适配器负责按照声明的控制变更计划回放与验收；当前通用 OP 报告不覆盖该扩展路径。`op_report=null` 表示缺少证据，不能关闭检查。`ok` 和 `static_checks_complete` 都要求当前有效报告，旧 CLI 与跳过校对模式同样适用。字库映射、有效终稿、解析器或输入变化后重新验收；运行画面仍由调试模块验证。

启用 `enable_project_vcs` 后，工程内任何文件更新均按[版本管理流程](../build-pc98-release/references/project-version-control.md)使用 Git／SVN 提交，不留旧文件副本。最小 CSV 的身份文件与审校快照属于交接证据，不是备份。
