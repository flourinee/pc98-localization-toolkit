---
name: translate-pc98-text
description: "翻译 PC-98 文本，进行受限内容的分支范围审核、检查漏译、导出补译并冲突校验回写主线；支持本地兼容模型，要求通读全文与术语表并忠实准确地初翻和校对。"
---

# PC-98 术语、初翻与校对

## 强制前置条件：游戏原文已全部提取

执行任何翻译活动前，先核对[完整原文提取证据](../build-pc98-text-toolchain/references/full-extraction-gate.md)。证据缺失、过期或仍有遗漏时，全部翻译任务立即标记 `blocked`，原因为 `full-source-extraction-incomplete`，转回文本工具链继续提取；不能边提取边翻译已有部分。

阻塞范围包含术语译名、初翻／试译、复译、润色、译文语义校对、补译、译文统一、翻译交接及译文回导回写。主执行者、子代理和本地模型均不得启动这些活动，图像文字和原生 UI 也不例外。部分 CSV／全文快照、本地候选成功或跳过复译校对都不能放行。可继续源盘点、提取、覆盖核验、源文范围分类和现状的只读机械检查；保留历史译文。范围元数据更正和仅可处理原文的导出不构成翻译，也不解除此阻塞。

全游戏来源和原文索引核对完成、全部漏文与可能含文字的未知项关闭后，才解除此项阻塞。源身份或提取规则改变、发现新原文时重新阻塞；正常译文列变动本身不使原文提取证据失效。此条件不是可关闭的运行选项。

## 第一步：确认本次运行选项

先读[本技能选项](references/options.md)和[配置用法](../pc98-runtime/USAGE.md)，确定本次 actions、有效参数及 plan/profile 覆盖值。复用当前会话已明确的选择；其余相关选项集中询问一次，明确后再执行。默认模板不是用户确认，未启用功能的选项无需询问。

用本技能的 [config/defaults.json](config/defaults.json) 建立项目配置，以 show 核对并保存真实选择的确认记录。脚本执行传 --config 与 --confirmation；只读准备可先做。配置或计划变化时只补充受影响的未确认选择，匹配的共享技能沿用结果。原字节、控制语义等数据保真检查始终保留；由开关跳过的语义或动态检查明确记录为未完成。

使用 [通用两遍翻译方法](../localize-game-text-two-pass/SKILL.md) 的准确性、人物口吻、标点、审校指纹及可逆交接规则。先确认 `translation_subagents` 和 `skip_second_pass_and_review`；题材风格从原文推导。

同时确认 `translation_backend`（agent 或 local-openai）；选择本地模型时确认 API 基址、明确的模型 ID 与调用预算。总控传来的 `translation_options` 直接复用。本地模型只生成候选，初翻协调仍按 translation_subagents 分配，校对角色和跳过规则保持独立。详见[补译与本地模型](references/gap-exchange-and-local-model.md)。

## 忠实性与全文阅读要求

初翻和校对都必须以**忠实、可靠、准确**为首要标准：不得增删事实、编造人物／因果／解释、改变否定和数量、夸大或弱化信息，也不能为流畅而消除原有歧义。遵循已批准且作用域匹配的术语，保留角色语气、关系、立场和控制显示效果；无法确定的地方明确列为待确认，不猜测补齐。

翻译者与校对子代理在处理本批条目前，必须通读主清单所含的完整原文、现有有效译文和完整现行术语表，掌握人物、场景和分支关系。校对不能只读初稿、零散待译行、命中的几条术语或摘要。可分页逐段阅读全文，但工具输出被截断时必须继续读取未读部分，不能写成已完成。整篇任务逐句对照全部交付行；补译任务通读全文后逐项校对补译条目及受影响上下文。

使用 `scripts/prepare_full_context.py --manifest ... --terminology ... --out ...` 生成全文／术语快照；准备文件不等于已经阅读。真实完成阅读后，审校账本记录 full_text_read、terminology_read 及 full_read_context 的路径和哈希。配置执行的审计必须验证这些证据。历史记录缺少全文证据时保留缺口，不补造已读声明。

## 输入与术语

遇到受限内容、拟成批排除或复核旧排除项时，先按[分支细化审核](../localize-game-text-two-pass/references/restricted-content-scope-review.md)追踪真实分支、角色/时间线和完整语义单元，逐 ID 记录允许、局部排除或未决依据。不得按整页、同场景或角色未成年一律排除；源文范围审核与译文审校分别记账，恢复项没有有效终稿时仍待翻译。

用户要求忠实翻译、由工作人员后续修改内容时，沿用 [忠实翻译与后续复核](../localize-game-text-two-pass/references/faithfulness-and-content-notes.md)：保留可处理原文的年龄、关系、语气与歧义，问题单独记录，不把后续修改提前写进译文。项目审查/成年声明注明来源与版本；实际未处理的条目保留安全定位，不据声明自动补成已完成。

- 使用 [文本工具链](../build-pc98-text-toolchain/SKILL.md) 的主清单作为正文、控制及译文来源。先核对已接受修订、锁定槽和按明确顺序提供的覆盖层。
- 术语表与人物设定独立版本化。批准译名、别名、全名／简称、场景／角色作用域及有理由的例外按 [术语与审校契约](references/translation-contract.md) 管理。
- `scripts/terminology.py` 校验术语结构和冲突，输出待复核候选；不自动替换译文，不把关键词匹配当作说话人或语义证明。
- `scripts/prepare_context.py` 读取完整场景、已确认分支和消费者上下文，不按固定行数拆场景。未知说话人和未确认边保留显式标记；分支目标文本不等于顺序执行。

## 初翻与校对分工

1. 通读全文和术语后按完整场景初翻，保存 `translation_draft`。`translation_subagents=true` 时委派初翻子代理，false 时由主执行者处理。agent 后端直接翻译；local-openai 后端由该执行者调用本地模型、核对结果和整合候选。遵循批准术语，保留事实、歧义、控制、变量、人物关系和换行意图。
2. `skip_second_pass_and_review=false` 时执行第二遍翻译／润色，保存 `translation_second`，再对照原文校对并确定 `translation_final`。启用子代理时，校对使用与初翻不同的独立代理，提供原文、初稿、二次译文、上下文、术语、控制显示效果及字节约束，不提供期望结论。关闭子代理时，主执行者分别完成这些阶段，不自动召唤替代校对子代理，也不声称独立校对。旧项目缺少二次译文字段时保持空值，不复制初稿制造历史成果。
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

最终字节必须先通过文本模块的 [OP 静态验收](../build-pc98-text-toolchain/references/op-static-audit.md)，再把报告传给统一审计。分别报告 `encoded_text` 和 `controls`；控制符不得丢失、改变 OP／参数或被文本吞并。`op_report=null` 表示缺少证据，不能关闭检查。`ok` 和 `static_checks_complete` 都要求当前有效报告，旧 CLI 与跳过校对模式同样适用。字库映射、有效终稿、解析器或输入变化后重新验收；运行画面仍由调试模块验证。

启用 `enable_project_vcs` 后，工程内任何文件更新均按[版本管理流程](../build-pc98-release/references/project-version-control.md)使用 Git／SVN 提交，不留旧文件副本。最小 CSV 的身份文件与审校快照属于交接证据，不是备份。
