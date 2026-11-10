---
name: translate-pc98-text
description: "翻译 PC-98 文本，进行受限内容的分支范围审核、检查漏译、导出补译并冲突校验回写主线；支持本地兼容模型，以忠实准确、上下文一致和完整覆盖为交付契约。"
---

# PC-98 术语、初翻与校对

## 输入契约

上游文本工具链负责全游戏原文完整提取，提供绑定当前源版本与适配器的完成结论。复用有效交接；结论缺失、版本变化或出现遗漏时补查并继续提取，翻译前置条件见[完整提取契约](../build-pc98-text-toolchain/references/full-extraction-gate.md)。

翻译前由项目适配器按真实引擎语法分离正文与控制符；只翻译分离后的正文。原控制符、参数、位置和变量绑定作为结构数据保留，其显示效果可提供只读上下文；构建时依据映射重新合并，不能把分离理解为删除。细则见[文本与控制分离](../build-pc98-text-toolchain/references/extractor-packer-contract.md#text-and-control-separation)。

## 本地化调整选择

翻译前向开发者询问：**是否允许在准确反映原意、保持翻译忠实可靠的基础上，为本地化调整文本出现顺序、语序，补充符合语境的俚语、短注释等，并相应调整控制符，即使原文与译文不再逐条对应？** 当前会话已有适用于本项目和范围的明确回答直接复用，不能从默认模板或“开始翻译”推断答案。

`allow_localized_adaptation` 为 null / false / true，默认 null。null 表示等待回答；false 保持来源单元对应、呈现顺序和控制语义，完成准确自然表达所需的语言转换；true 允许上述本地化调整及明确的多对多对应。该许可保留忠实可靠的质量要求，注释标为译者增补，不冒充原文事实。

实际跨条目重排、拆分合并或控制符改写由项目适配器处理，交付源／目标映射、目标顺序、增补说明和控制变更计划。通用 CSV 与本地模型入口仍生成固定 ID 的逐条候选，不直接实施结构调整；验收方式见[翻译契约](references/translation-contract.md#localized-adaptation)。

## 执行契约

依据[执行契约与配置](../pc98-runtime/USAGE.md)，复用用户任务、项目配置及有效上游交接，自主选择常规参数、工具和顺序。开工前集中询问主要关键契约项，当前会话已确认的项直接沿用；常规实现参数自主决定。翻译忠实可靠，正式打包前通过适用静态校验。参数说明见[本技能选项](references/options.md)。

配置执行使用 `--config`；`--confirmation` 是可选的选择快照。交付说明实际产物、验证范围和未决事项，方法与批次由执行者安排。

使用 [通用两遍翻译方法](../localize-game-text-two-pass/SKILL.md) 的准确性、人物口吻、标点、审校指纹及可逆交接规则。按任务选择 `translation_subagents` 和 `skip_second_pass_and_review`；题材风格从原文推导。

选择 `translation_backend`（agent 或 local-openai）；本地模型使用项目指定的 API 基址、模型 ID 与调用预算。总控传来的 `translation_options` 直接复用。本地模型只生成候选，初翻协调仍按 translation_subagents 分配，校对角色和跳过规则保持独立。详见[补译与本地模型](references/gap-exchange-and-local-model.md)。

## 质量与方法契约

交付译文保持原文事实、否定、数量、人物关系、语气与歧义，采用当前适用术语，覆盖任务要求的文本及受影响上下文。执行者自主安排上下文阅读、批次和复核，复用已经掌握的项目知识；不确定项保留为待处理事项。

全文阅读、两遍流程和独立审校由 `require_full_read`、`require_two_pass`、`require_independent_review` 显式选择，默认关闭。用户指定这些方法时执行并记录实际结果；`translation_subagents` 仅表示允许使用子代理。审校完成依据当前文本指纹、质量结论和覆盖范围，方法记录只描述实际执行过的工作。

需要全文快照时使用 `scripts/prepare_full_context.py`；文件本身是上下文资源。实际选用全文阅读时记录 `full_text_read`、`terminology_read` 与 `full_read_context`，可由专用检查核验。

## 输入与术语

遇到受限内容、拟成批排除或复核旧排除项时，先按[分支细化审核](../localize-game-text-two-pass/references/restricted-content-scope-review.md)追踪真实分支、角色/时间线和完整语义单元，逐 ID 记录允许、局部排除或未决依据。不得按整页、同场景或角色未成年一律排除；源文范围审核与译文审校分别记账，恢复项没有有效终稿时仍待翻译。

用户要求忠实翻译、由工作人员后续修改内容时，沿用 [忠实翻译与后续复核](../localize-game-text-two-pass/references/faithfulness-and-content-notes.md)：保留可处理原文的年龄、关系、语气与歧义，问题单独记录，不把后续修改提前写进译文。项目审查/成年声明注明来源与版本；实际未处理的条目保留安全定位，不据声明自动补成已完成。

- 使用 [文本工具链](../build-pc98-text-toolchain/SKILL.md) 的主清单作为正文、控制及译文来源。先核对已接受修订、锁定槽和按明确顺序提供的覆盖层。
- 术语表与人物设定独立版本化。批准译名、别名、全名／简称、场景／角色作用域及有理由的例外按 [术语与审校契约](references/translation-contract.md) 管理。
- `scripts/terminology.py` 校验术语结构和冲突，输出待复核候选；不自动替换译文，不把关键词匹配当作说话人或语义证明。
- `scripts/prepare_context.py` 读取完整场景、已确认分支和消费者上下文，不按固定行数拆场景。未知说话人和未确认边保留显式标记；分支目标文本不等于顺序执行。

## 初翻与校对分工

1. 完成开发者选择和文本／控制分离后，结合相关上下文和术语初翻，保存 `translation_draft`。`translation_subagents=true` 时可按需委派子代理，false 时由主执行者处理。agent 后端直接翻译；local-openai 后端由该执行者调用本地模型、核对结果和整合候选。遵循批准术语，保留事实、歧义、控制、变量、人物关系和换行意图。
2. 未跳过审校时，按质量契约覆盖当前交付文本。执行者选择阅读和复核方法；实际采用第二遍时保存 translation_second，明确选用独立审校时记录不同审阅者。关闭子代理由主执行者完成，未执行的方法字段保持空缺或真实的 false。
3. 跳过开关为 true 时不执行第二遍或语义校对。仍检查术语、占位符、控制、编码、字节预算和回导冲突。若本次任务包含直接构建，可将用户选择采用的初稿写入 `translation_final` 作为构建文本，但必须标注 `draft-only/unreviewed`，不能伪造审校账本；审计不会自动把空终稿替换为初稿。
4. 执行校对时，主执行者处理意见，记录采纳、未采纳依据及待解决事项。记录实际 `translation_agent` 和 `review_agent` 身份；主执行者自校时可以相同，不冒充独立代理。两列文本或两个身份字段本身不证明做过审校。最终审校记录绑定实际最终文本；旧审校保留历史覆盖范围。
5. 通过带指纹 CSV 视图回导主清单；保留有依据的排除项。工具不得把条件表达式、资源键或未触发文本混算为已翻译对白。

## 漏译、补译与主线回写

`scripts/translation_gaps.py scan` 区分缺少终稿、只有初稿，以及同原文／残留假名的疑似项；姓名和术语可能合法保留，不能自动判作漏译。锁定行、非编辑范围和覆盖层控制的条目不直接写进主线。

`export` 生成带基线指纹的 translations.csv、batch.json、full-context.json、扫描报告及本项目专用 HANDOFF.md。交接说明列出项目／源身份、本批范围、文件用途、实际运行设置、翻译校对要求和回写步骤；可用 --project-name 与 --handoff-notes 传入项目名称及补充说明。沿用已知项目名称与已确认选项，不混入其他项目要求；详见[单项目交接](references/project-gap-handoff.md)。

默认完整 CSV 只修改候选 translation、decision、comment；`text_csv_layout=minimal` 时只含 ID、原始偏移及三个译文阶段，决定和评论改在配套 decisions.json 中。两种模式都是 decision=accept 才回写，pending/skip 保持主线，见[五列 CSV](../build-pc98-text-toolchain/references/minimal-csv.md)。补译或本地生成后，用 `review-context` 把候选放入完整当前上下文，交给所选实际审阅者阅读全文与术语表后核对。交接文件不代替全量提取、范围或审校证据；有受限记录不能复制进快照时，由项目适配器采用引用型交接，不能直接使用包含全部原文的普通快照包。

`import` 将已接受的条目原子回写明确指定的主清单；--check 只读预检。源、术语、覆盖层或待写行基线冲突时整批停止；主线其他行的新改动保留。用户已要求回写且选择明确时直接执行 import，无需额外重复确认。导入记录不代表审校通过；回写后重新核验当前审校指纹、漏译、字库覆盖、编码和容量，并让总控更新主清单产物及下游失效状态。

## 审计与交接

```powershell
python scripts/prepare_context.py --manifest work/text-manifest.json --out work/context.json
python scripts/terminology.py --terminology work/terminology.json --manifest work/text-manifest.json --report work/terms-report.json
python scripts/audit_translation.py --manifest work/text-manifest.json --terminology work/terminology.json --ledger work/reviews.jsonl --map work/font-map.json --op-report work/op-audit.json --report work/translation-audit.json
```

按需传 `--overrides`、项目 `--placeholder-regex` 和 `--max-total-bytes`。统一入口分别报告术语候选、机械结果、审校账本完整性及独立校对缺口。保留通用流程的冻结审校、逐句对齐、原子导入和冲突拒绝；对外发送仍须遵循用户选择与授权。

跳过复译／校对时，审计允许不传 `--ledger`，返回 `completion_scope=mechanical-only`、`review_complete=false`。该模式的成功仅表示静态检查通过。关闭子代理但保留校对时仍需真实账本，独立性缺口单列报告。`allow_runtime_checks=false` 不关闭这些静态审计。

最终字节必须先通过文本模块的 [OP 静态验收](../build-pc98-text-toolchain/references/op-static-audit.md)，再把报告传给统一审计。分别报告 `encoded_text` 和 `controls`；通用逐条对应路径中的控制符保持原语义，不能丢失或被文本吞并。实际采用结构性本地化时，项目适配器负责按照声明的控制变更计划回放与验收；当前通用 OP 报告不覆盖该扩展路径。`op_report=null` 表示缺少证据，不能关闭检查。`ok` 和 `static_checks_complete` 都要求当前有效报告，旧 CLI 与跳过校对模式同样适用。字库映射、有效终稿、解析器或输入变化后重新验收；运行画面仍由调试模块验证。

启用 `enable_project_vcs` 后，工程内任何文件更新均按[版本管理流程](../build-pc98-release/references/project-version-control.md)使用 Git／SVN 提交，不留旧文件副本。最小 CSV 的身份文件与审校快照属于交接证据，不是备份。
