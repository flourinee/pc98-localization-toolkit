---
name: translate-pc98-text
description: "翻译 PC-98 游戏文本，管理上下文术语、场景和分支，组织初翻与独立校对代理并校验当前审校证据。"
---

# PC-98 术语、初翻与独立校对


## 第一步：确认本次运行选项

先读[本技能选项](references/options.md)和[配置用法](../pc98-runtime/USAGE.md)，确定本次 actions、有效参数及 plan/profile 覆盖值。复用当前会话已明确的选择；其余相关选项集中询问一次，明确后再执行。默认模板不是用户确认，未启用功能的选项无需询问。

用本技能的 [config/defaults.json](config/defaults.json) 建立项目配置，以 show 核对并保存真实选择的确认记录。脚本执行传 --config 与 --confirmation；只读准备可先做。配置或计划变化时只补充受影响的未确认选择，匹配的共享技能沿用结果。选项不允许关闭原有数据保真和证据要求。

使用 [通用两遍翻译方法](../localize-game-text-two-pass/SKILL.md) 的准确性、人物口吻、标点、审校指纹及可逆交接规则；本技能将执行方式改为初翻与独立校对代理分工。题材风格从原文推导。

## 输入与术语

- 使用 [文本工具链](../build-pc98-text-toolchain/SKILL.md) 的主清单作为正文、控制及译文来源。先核对已接受修订、锁定槽和按明确顺序提供的覆盖层。
- 术语表与人物设定独立版本化。批准译名、别名、全名／简称、场景／角色作用域及有理由的例外按 [术语与审校契约](references/translation-contract.md) 管理。
- `scripts/terminology.py` 校验术语结构和冲突，输出待复核候选；不自动替换译文，不把关键词匹配当作说话人或语义证明。
- `scripts/prepare_context.py` 读取完整场景、已确认分支和消费者上下文，不按固定行数拆场景。未知说话人和未确认边保留显式标记；分支目标文本不等于顺序执行。

## 初翻与校对分工

1. 主执行者按完整场景初翻，保存 `translation_draft`；遵循批准术语，保留事实、歧义、控制、变量、人物关系和原有换行意图。
2. 为该批次调用独立校对代理。提供原文、初稿、上下文、术语／人物设定、控制显示效果及字节约束；不要提供期望结论。代理对照原文完成准确性、连贯性、口吻和技术问题检查。
3. 主执行者处理校对意见，记录采纳、未采纳依据及待解决事项，形成 `translation_final`。语义或措辞再次变更的行送回校对；最终审校记录绑定实际最终文本。
4. 账本除通用字段外记录不同的 `translation_agent` 和 `review_agent` 身份。两个字段或两列文本本身不证明执行了两遍；保留实际批次、校对产物与上下文引用。旧审校保留历史身份和覆盖范围，未知独立性不能补填为已证实。
5. 通过带指纹 CSV 视图回导主清单；保留有依据的排除项。工具不得把条件表达式、资源键或未触发文本混算为已翻译对白。

## 审计与交接

```powershell
python scripts/prepare_context.py --manifest work/text-manifest.json --out work/context.json
python scripts/terminology.py --terminology work/terminology.json --manifest work/text-manifest.json --report work/terms-report.json
python scripts/audit_translation.py --manifest work/text-manifest.json --terminology work/terminology.json --ledger work/reviews.jsonl --map work/font-map.json --report work/translation-audit.json
```

按需传 `--overrides`、项目 `--placeholder-regex` 和 `--max-total-bytes`。统一入口分别报告术语候选、机械结果、审校账本完整性及独立校对缺口。保留通用流程的冻结审校、逐句对齐、原子导入和冲突拒绝；对外发送仍须遵循用户选择与授权。

最终编码碰撞、指针和容量由文本／字库／发行模块复核，运行画面由调试模块验证。机检通过不等于语义或全游戏验证完成。
