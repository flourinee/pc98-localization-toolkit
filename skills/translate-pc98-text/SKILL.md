---
name: translate-pc98-text
description: "PC-98 文本一遍翻译与质量校对，逐项验收忠实、角色、自然表达与原作文风；支持漏译补译、本地模型、分支范围审核和冲突校验回写。"
---

# PC-98 一遍翻译与质量校对

## 输入契约

接收与当前源版本、适配器绑定的[完整提取交接](../build-pc98-text-toolchain/references/full-extraction-gate.md)。覆盖结论有缺口时交回文本模块补查。

将已分离的正文送入翻译批次，必要的控制语义随上下文提供。见[文本提取与构建接口](../build-pc98-text-toolchain/references/extractor-packer-contract.md#text-and-control-separation)。

## 本地化调整选择

沿用作者在[开工询问](../pc98-runtime/USAGE.md#正文分离与开发者选择)中对 `allow_localized_adaptation` 的明确回答。

本地模型和通用 CSV 按固定 ID 交付。跨条目重排、拆分合并及控制改写由项目适配器接收[映射与变更计划](references/translation-contract.md#localized-adaptation)。

## 执行契约

依据[执行契约与配置](../pc98-runtime/USAGE.md)，复用用户任务、项目配置及有效上游交接。开工前集中询问主要关键契约项，当前会话已确认的项直接沿用；常规实现参数自主决定。参数说明见[本技能选项](references/options.md)，通过 `--config` 提供默认配置，命令行显式参数优先覆盖。

按[共享翻译方法](../localize-game-text-two-pass/SKILL.md)交接校对结果与当前文本指纹。

选择 `translation_backend`（agent 或 local-openai）；本地模型使用项目指定的 API 基址、模型 ID 与调用预算。总控传来的 `translation_options` 直接复用。本地模型只生成候选，初翻协调仍按 translation_subagents 分配，校对角色和跳过规则保持独立。详见[补译与本地模型](references/gap-exchange-and-local-model.md)。

## 质量与方法契约

译者和校对者使用同一份[四项质量要求与退让条件](../localize-game-text-two-pass/references/translation-quality.md)。

日译中时阅读[中日语言差异与本地化讨论](../localize-game-text-two-pass/references/japanese-chinese-localization.md)，将语言判断与文本框、控制符、分支和实际替换值一起核对。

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

按[结构回插契约](../localize-game-text-two-pass/references/text-structure-roundtrip.md)保留结构映射，文件字节定位随主清单保留。

将回插输出交给主清单导入和最终 OP 审计。保留对应的纯文本校对记录与回插报告。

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

将有效的[最终字节 OP 报告](../build-pc98-text-toolchain/references/op-static-audit.md)传给统一审计，包括跳过校对的运行。`op_report=null` 表示缺少证据。结构性本地化采用项目声明的控制变更计划及验证器。

启用 `enable_project_vcs` 后，工程内任何文件更新均按[版本管理流程](../build-pc98-release/references/project-version-control.md)使用 Git／SVN 提交，不留旧文件副本。最小 CSV 的身份文件与审校快照属于交接证据，不是备份。
