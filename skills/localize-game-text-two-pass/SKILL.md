---
name: localize-game-text-two-pass
description: Translate game scripts once in contextual batches, then proofread against the source for faithful wording, character voice, natural Chinese, and source style. Use for terminology, branch-aware consistency, justified quality tradeoffs, review provenance, handoff, punctuation, and encoded text budgets.
---

# 游戏剧本一遍翻译与独立质量校对

1. 接手已有译稿，先核对当前版本、稳定 ID 和用户手改。PC-98 项目需有[全游戏提取结果](../build-pc98-text-toolchain/references/full-extraction-gate.md)。旧稿被明确作废时，不再把它放入提示或术语匹配。
2. 按[场景](references/contextual-workflow.md)阅读同路线对白，确认说话人、听话人和称谓。互斥分支分开看。遇到[范围争议](references/restricted-content-scope-review.md)逐条核实，记下排除原因。
3. [拆出控制符](references/text-structure-roundtrip.md)，在一次翻译里兼顾忠实、角色语气、自然表达和原作文风。日译中参考[语序、主语和节奏示例](references/japanese-chinese-localization.md)。
4. 按[四项质量要求](references/translation-quality.md)逐句校对，只改有问题的地方。默认独立审校。明确允许自校时仍需逐条复核。只有明确跳过审校时才按未审校稿交付。
5. 还原控制符，把审校记录绑定到实际采用的终稿。对照[交接清单](references/evidence-checklist.md)核对范围、指纹、未决项和静态检查。PC-98 构建还要检查[实际脚本字节](../build-pc98-text-toolchain/references/op-static-audit.md)。

<a id="text-controls-and-developer-choice"></a>

跨句调整前沿用[作者的选择](../pc98-runtime/USAGE.md#正文分离与开发者选择)。未决定时先确认。拆合条目或改控制指令时由适配器保留映射并核验。另选复译或全文阅读时看[审校与交接](references/review-and-handoff.md)。
