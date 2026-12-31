---
name: translate-pc98-text
description: "对 PC-98 游戏剧本执行一遍纯文本翻译与独立质量校对，逐项核查忠实度、角色语气、自然中文与原作文风；支持漏译扫描导出、本地模型批量生成、分支范围审核与防冲突导回。"
---

# PC-98 剧本翻译与独立校对

1. 先核对[全游戏提取结果](../build-pc98-text-toolchain/references/full-extraction-gate.md)。原文有缺口先补提。作者还没决定[能否改写](../pc98-runtime/USAGE.md#正文分离与开发者选择)时，只做准备工作。
2. 用 `python scripts/csv_context.py --csv work/text.csv --id 目标ID --context-mode window` 看前后文。五列表还要带清单或批次。称谓有歧义就查看整个场景。
3. [分离控制符](../localize-game-text-two-pass/references/text-structure-roundtrip.md)后翻译正文。按[质量标准](../localize-game-text-two-pass/references/translation-quality.md)逐句校对，默认另请一人。允许自校用 `--review self` 初始化配置。
4. 用 `restore_text_structure.py` 还原控制符，核对锚点。按最终文本记录真实译者、审校者和指纹。跳过校对须由用户明确选择，标注未审校。
5. 用 `translation_gaps.py scan` 查漏。单批先跑 `import --check`，分片先跑 `merge --check`。处理冲突后再去掉 `--check` 写回。
6. 重建脚本后用 `audit_translation.py` 核对术语、编码、账本和最终 OP 报告。核对[审计命令与交付要求](references/review-commands.md)。

需要多人并行就看[分片和汇总](references/parallel-translation.md)。补译交接看[单批说明](references/project-gap-handoff.md)，调用本地模型看[候选与回插](references/gap-exchange-and-local-model.md)。涉及[分支排除](../localize-game-text-two-pass/references/restricted-content-scope-review.md)时逐条核实，保留未决项。

术语范围、姓名例外和对应关系看[译校约定](references/translation-contract.md)。日译中对照[语序和语气示例](../localize-game-text-two-pass/references/japanese-chinese-localization.md)。

沿用[已确认的项目设置](../pc98-runtime/USAGE.md#agent-首读范围)。需要改参数时查[本技能选项](references/options.md)。
