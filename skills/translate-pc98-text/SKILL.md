---
name: translate-pc98-text
description: "翻译 PC-98 游戏文本，管理术语和分支上下文，按运行选项组织初翻、复译及校对，并分别报告机械检查和审校证据。"
---

# PC-98 术语、初翻与校对


## 第一步：确认本次运行选项

先读[本技能选项](references/options.md)和[配置用法](../pc98-runtime/USAGE.md)，确定本次 actions、有效参数及 plan/profile 覆盖值。复用当前会话已明确的选择；其余相关选项集中询问一次，明确后再执行。默认模板不是用户确认，未启用功能的选项无需询问。

用本技能的 [config/defaults.json](config/defaults.json) 建立项目配置，以 show 核对并保存真实选择的确认记录。脚本执行传 --config 与 --confirmation；只读准备可先做。配置或计划变化时只补充受影响的未确认选择，匹配的共享技能沿用结果。原字节、控制语义等数据保真检查始终保留；由开关跳过的语义或动态检查明确记录为未完成。

使用 [通用两遍翻译方法](../localize-game-text-two-pass/SKILL.md) 的准确性、人物口吻、标点、审校指纹及可逆交接规则。先确认 `translation_subagents` 和 `skip_second_pass_and_review`；题材风格从原文推导。

## 输入与术语

- 使用 [文本工具链](../build-pc98-text-toolchain/SKILL.md) 的主清单作为正文、控制及译文来源。先核对已接受修订、锁定槽和按明确顺序提供的覆盖层。
- 术语表与人物设定独立版本化。批准译名、别名、全名／简称、场景／角色作用域及有理由的例外按 [术语与审校契约](references/translation-contract.md) 管理。
- `scripts/terminology.py` 校验术语结构和冲突，输出待复核候选；不自动替换译文，不把关键词匹配当作说话人或语义证明。
- `scripts/prepare_context.py` 读取完整场景、已确认分支和消费者上下文，不按固定行数拆场景。未知说话人和未确认边保留显式标记；分支目标文本不等于顺序执行。

## 初翻与校对分工

1. 按完整场景初翻，保存 `translation_draft`。`translation_subagents=true` 时委派初翻子代理，主执行者协调上下文与整合；false 时由主执行者初翻。遵循批准术语，保留事实、歧义、控制、变量、人物关系和换行意图。
2. `skip_second_pass_and_review=false` 时执行第二遍翻译／润色和对照原文的校对。启用子代理时，校对使用与初翻不同的独立代理，提供原文、初稿、上下文、术语、控制显示效果及字节约束，不提供期望结论。关闭子代理时，主执行者分别完成这些阶段，不自动召唤替代校对子代理，也不声称独立校对。
3. 跳过开关为 true 时不执行第二遍或语义校对。仍检查术语、占位符、控制、编码、字节预算和回导冲突。若本次任务包含直接构建，可将用户选择采用的初稿写入 `translation_final` 作为构建文本，但必须标注 `draft-only/unreviewed`，不能伪造审校账本；审计不会自动把空终稿替换为初稿。
4. 执行校对时，主执行者处理意见，记录采纳、未采纳依据及待解决事项。记录实际 `translation_agent` 和 `review_agent` 身份；主执行者自校时可以相同，不冒充独立代理。两列文本或两个身份字段本身不证明做过审校。最终审校记录绑定实际最终文本；旧审校保留历史覆盖范围。
5. 通过带指纹 CSV 视图回导主清单；保留有依据的排除项。工具不得把条件表达式、资源键或未触发文本混算为已翻译对白。

## 审计与交接

```powershell
python scripts/prepare_context.py --manifest work/text-manifest.json --out work/context.json
python scripts/terminology.py --terminology work/terminology.json --manifest work/text-manifest.json --report work/terms-report.json
python scripts/audit_translation.py --manifest work/text-manifest.json --terminology work/terminology.json --ledger work/reviews.jsonl --map work/font-map.json --report work/translation-audit.json
```

按需传 `--overrides`、项目 `--placeholder-regex` 和 `--max-total-bytes`。统一入口分别报告术语候选、机械结果、审校账本完整性及独立校对缺口。保留通用流程的冻结审校、逐句对齐、原子导入和冲突拒绝；对外发送仍须遵循用户选择与授权。

跳过复译／校对时，审计允许不传 `--ledger`，返回 `completion_scope=mechanical-only`、`review_complete=false`。该模式的成功仅表示静态检查通过。关闭子代理但保留校对时仍需真实账本，独立性缺口单列报告。`allow_runtime_checks=false` 不关闭这些静态审计。

最终编码碰撞、指针和容量由文本／字库／发行模块复核，运行画面由调试模块验证。机检通过不等于语义或全游戏验证完成。
