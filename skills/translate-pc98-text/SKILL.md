---
name: translate-pc98-text
description: "对 PC-98 游戏剧本执行一遍纯文本翻译与独立质量校对，逐项核查忠实度、角色语气、自然中文与原作文风；支持漏译扫描导出、本地模型批量生成、分支范围审核与防冲突导回。"
---

# PC-98 剧本翻译与独立校对

## 开始翻译前的前提

翻译阶段接收文本提取模块已经核查通过的[全游戏原文提取结果](../build-pc98-text-toolchain/references/full-extraction-gate.md)（绑定当前原文件哈希与解析器版本）；如果发现还有漏提的剧本文件或未解析区间，先退回文本模块补齐再开翻。

送进翻译批次的只应是剥离了底层控制字节的纯正文，停顿、换页、变色等控制指令含义作为上下文备注一并提供，详见[正文与控制分离说明](../build-pc98-text-toolchain/references/extractor-packer-contract.md#text-and-control-separation)。

同时沿用负责人在[开工前确认问题](../pc98-runtime/USAGE.md#正文分离与开发者选择)里对 `allow_localized_adaptation` 的答复：通用 CSV 与本地模型批次处理一一对应的记录 ID；若负责人批准做跨句顺序调整、拆合台词或改动控制符，涉及变动的区间由项目适配器按[映射与变更说明](references/translation-contract.md#localized-adaptation)处理。

## 运行配置与上下文读取

按[协作流程说明](../pc98-runtime/USAGE.md#agent-首读范围)沿用项目配置，具体参数见[选项说明](references/options.md)。定点查看某几句的前后文时，先用 `scripts/csv_context.py --csv FILE --id ID --context-mode window` 读取[CSV 滑动窗口](references/csv-window.md)（五列精简 CSV 需同时传 `--manifest` 或 `--batch`）；遇到指代不清或分支跳转时再展开完整场景阅读。通用译校原则与账本格式继承自 [`localize-game-text-two-pass`](../localize-game-text-two-pass/SKILL.md)。

通过 `translation_backend` 选择由 Agent 直接翻译（`agent`）或调用兼容 OpenAI 接口的本地模型服务（`local-openai`，按项目配置的接口地址、模型名和请求预算运行）。本地模型只负责产出待审初稿候选，后续校对分工与采纳决定依然独立进行，详见[补译与本地模型用法](references/gap-exchange-and-local-model.md)。

## 质量要求与审校选项

译者与校对者共用同一套[四项质量标准与受限退让原则](../localize-game-text-two-pass/references/translation-quality.md)；日译中处理长句、敬语、省略与句式衔接时参考[中日语言差异与本地化讨论](../localize-game-text-two-pass/references/japanese-chinese-localization.md)，同时兼顾 PC-98 文本框宽高、控制符位置和运行时动态替换变量。

- **默认流程（一遍翻译 + 独立校对）**：默认配置为 `require_two_pass=false`、`skip_second_pass_and_review=false`、`require_independent_review=true`，即由译者完成一遍高质量纯文本初稿后，交由不同的审阅者独立校对（`review_agent != translation_agent`）。
- **单执行者与自校**：如果关闭了子代理（`translation_subagents=false`）由主 Agent 独自完成，若未显式把 `require_independent_review` 设为 `false`，配置不会报错阻断，但 `audit_translation.py` 会单独列出缺少独立审阅的提示；自校时务必如实把 `translation_agent` 与 `review_agent` 写成同一标识，绝不伪造不同的审阅者名字。
- **跳过校对 / 双遍润色 / 全文通读**：仅在用户明确要求跳过校对时才设 `skip_second_pass_and_review=true`（会自动关闭继承的默认审校要求）；旧的 `require_two_pass` 仅在用户明确要求做第二遍翻译时开启（常规校对不算第二遍翻译）；需要全文快照辅助通读时运行 `scripts/prepare_full_context.py`，若开启了 `require_full_read=true`，需在账本中如实登记 `full_text_read`、`terminology_read` 与 `full_read_context`。

## 原文范围核查与术语管理

遇到受限内容、拟批量排除的段落或需要复查旧排除列表时，先按[分支范围审核说明](../localize-game-text-two-pass/references/restricted-content-scope-review.md)顺着实际剧情分支、人物时间线和完整语义单元逐个 ID 记录“正常翻译 / 局部排除 / 待确认”及理由，不要按整页文件、同一场景或角色年龄一刀切整片排除；重新恢复纳入翻译范围的条目在补齐终稿前仍保持待翻译状态。

当用户要求“先忠实直译原文、后续再由人工编辑调整敏感表述”时，按[忠实翻译与后续复核说明](../localize-game-text-two-pass/references/faithfulness-and-content-notes.md)如实翻出可处理原文中的人物年龄、关系、语气与双关含义，把存疑点单独记入复核笔记，不要在初翻阶段擅自替后续编辑改写剧情；项目年龄或合规声明需注明来源与版本，尚未实际翻译的条目保留原状，不凭一纸声明直接标成已完成。

- 以 [`build-pc98-text-toolchain`](../build-pc98-text-toolchain/SKILL.md) 生成的 `text-manifest.json` 作为唯一权威底稿，开翻前先核对已有定稿、锁定槽位（`locked`）以及按顺序叠加的目标覆盖层。
- 术语表与角色设定单独维护版本：批准译名、别名、全名／简称、限定生效场景／说话人以及有理有据的特殊例外按[术语与审校规范](references/translation-contract.md)登记。
- `scripts/terminology.py` 用于检查术语表结构冲突并扫描待复核命中行，它不会自动批量查找替换译文，也不能仅凭字面包含某个词就断定说话人身份。
- `scripts/prepare_context.py` 按完整场景组织对白，保留尚未确认的跳转边与说话人标记，并把分支跳转目标单独列作参考上下文。

## 标准译校与控制符还原步骤

按[控制符分离与还原说明](../localize-game-text-two-pass/references/text-structure-roundtrip.md)保存好结构映射文件，字节偏移继续由主清单维护：

1. **一遍纯文本翻译**：确认负责人的 `allow_localized_adaptation` 答复后，结合场景上下文和批准术语表一次性翻好纯文本初稿（在初稿中直接落实四项质量要求和自然中文语序，不留半成品等下一轮大改）。`agent` 后端使用通用分离脚本或项目适配器；`local-openai` 后端由 `local_model.py` 生成纯文本候选 CSV、`structures.json` 和 `plain-review.json`。
2. **独立纯文本校对与还原控制符**：校对者对照日文纯文本与场景上下文逐句核查四项质量标准，只对确有问题的地方做精准修订并复核前后衔接（原初稿没问题时终稿可直接与初稿一致）。校对定稿后，运行 `scripts/restore_text_structure.py`（或项目适配器）把内嵌控制符还原回译文，再将还原后的完整文本写入主清单 `translation_final`（历史兼容列 `translation_second` 仅在明确启用双遍翻译时写入），同时把纯文本校对账本与控制符还原报告关联留档。
3. **跳过校对的特殊情况**：只有用户明确开启 `skip_second_pass_and_review=true` 时才跳过第 2 步校对，但仍须完成控制符还原与静态技术检查；若用户要求直接用这版未校对初稿试构建，写入 `translation_final` 时须如实标注 `draft-only` / 未审阅状态。
4. **登记审校账本与导回主清单**：按实际分工如实填写 `translation_agent`、`review_agent`、采纳／未采纳理由与待办项，审校记录绑定最终采纳文本的 SHA-256；通过带基线指纹的 CSV 视图导回主清单，条件表达式、内部资源键名等非对白行继续保持排除原因，不混算为已翻台词。

## 漏译扫描、补译导出与防冲突导回

- `scripts/translation_gaps.py scan` 会分别列出“缺终稿”、“只有初稿”以及“终稿与日文原文相同／残留假名”的可疑行（注意外来语或日文原名合法保留时不等于漏译；`locked` 锁定行和由覆盖层接管的条目不会被直接改写进主线）。
- `export` 导出带基线哈希的 `translations.csv`、`batch.json`、`full-context.json`、扫描报告以及专属于当前项目的 `HANDOFF.md`（可用 `--project-name` 和 `--handoff-notes` 写入项目名与补充说明，详见[单项目补译交接](references/project-gap-handoff.md)）。
- 默认完整 CSV 只编辑候选 `translation`、`decision`、`comment` 三列；`text_csv_layout=minimal` 则输出[五列精简 CSV](../build-pc98-text-toolchain/references/minimal-csv.md) 与配套 `decisions.json`。两种布局都只把 `decision=accept` 的行写回主清单，`pending` / `skip` 保持原主线不变。注意带有 `structures.json` 的未还原纯文本候选目录不能直接导回主清单，必须先跑控制符还原生成输出目录后再导回。
- 正式导回前先跑 `import --check` 检查原文、术语表、覆盖层和单行基线哈希是否发生并发改动（存在冲突时整批中止）；确认无冲突后再执行 `import` 原子写回，并重跑审校哈希、漏译、字库缺字、编码与容量检查。

## 综合翻译审计命令

```powershell
python scripts/prepare_context.py --manifest work/text-manifest.json --out work/context.json
python scripts/terminology.py --terminology work/terminology.json --manifest work/text-manifest.json --report work/terms-report.json
python scripts/audit_translation.py --manifest work/text-manifest.json --terminology work/terminology.json --ledger work/reviews.jsonl --map work/font-map.json --op-report work/op-audit.json --report work/translation-audit.json
```

可按需附加 `--overrides`、项目占位符正则 `--placeholder-regex` 与 `--max-total-bytes`。`audit_translation.py` 会统一汇总术语命中候选、占位符／标点／编码检查、审校账本覆盖率以及独立校对情况，并强制核对重建脚本的 [OP 静态校验报告](../build-pc98-text-toolchain/references/op-static-audit.md)（`op_report=null` 视为缺少打包校验依据）。当用户显式开启跳过校对时，可不传 `--ledger`，报告会标记 `completion_scope=mechanical-only` 与 `review_complete=false`。

开启 `enable_project_vcs` 后，主清单、术语表与账本更新一律按[工程版本管理](../build-pc98-release/references/project-version-control.md)提交到 Git 或 SVN，不留零散旧备份文件（五列 CSV 配套的身份指纹文件与审校快照属于正常校验数据，不是冗余备份）。
