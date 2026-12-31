---
name: rebuild-pc98-music
description: "还原与核查 PC-98 采样音频或驻留驱动序列音乐，规范原驱动回放、音源芯片事件日志与循环接缝检查，并对导出音频做完整性校验；具体驱动执行器由各项目提供。"
---

# PC-98 音乐重建与音频核查

1. 先看本次是否包含音乐重建。核对已提供素材、驱动版本、来源哈希与用途。原件只读。
2. 按[音频检查计划](references/audio-contract.md)记录每条音轨的预期时长、结束方式和循环位置。
3. 运行 `python scripts/audit_audio.py --plan work/audio-validation.json --report work/audio-report.json`。
4. 逐项排查静音、削顶、截断和循环接缝。需要[人工核听](references/human-listening.md)时交给实际听过的人记录结果。
5. 交付检查报告和原始依据。清楚写明哪些曲目已检查，哪些仍待听音或实际运行验证。

需要区分驱动事件与录音时看[序列与音频说明](references/sequence-audio.md)。实际运行前核对动态验证开关。

沿用[已确认的项目设置](../pc98-runtime/USAGE.md#agent-首读范围)。需要改参数时查[本技能选项](references/options.md)。
