---
name: rebuild-pc98-music
description: "恢复 PC-98 采样或驱动序列音乐，定义原驱动回放与音源适配并校验音频成品；驱动执行器由项目提供。"
---

# PC-98 音乐重建


## 第一步：确认本次运行选项

先读[本技能选项](references/options.md)和[配置用法](../pc98-runtime/USAGE.md)，确定本次 actions、有效参数及 plan/profile 覆盖值。复用当前会话已明确的选择；其余相关选项集中询问一次，明确后再执行。默认模板不是用户确认，未启用功能的选项无需询问。

用本技能的 [config/defaults.json](config/defaults.json) 建立项目配置，以 show 核对并保存真实选择的确认记录。脚本执行传 --config 与 --confirmation；只读准备可先做。配置或计划变化时只补充受影响的未确认选择，匹配的共享技能沿用结果。原字节、控制语义等数据保真检查始终保留；由开关跳过的语义或动态检查明确记录为未完成。

先判断负载是采样音频还是驻留驱动解释的序列。使用项目已有、哈希匹配的分析；需要新分析时调用 [PC-98 IDA 逆向](../reverse-pc98-ida/SKILL.md)。

先确认 `build_music`。false 时不调用项目音乐构建器；仍可按任务分析来源或审计已有音频。true 时安排重建和音频静态验收。运行项目构建器前使用配置工具 `check-action --action reconstruct` 核对已确认条件。`allow_runtime_checks=false` 时不启动原驱动、游戏或模拟器验证；依赖此类执行的构建步骤明确列为受阻，离线解码、合成及音频文件检查可继续。

## 重建与证据

- 恢复驱动安装／调用接口、活动声道、乐器、端口、IRQ、芯片时钟及定时器更新。时间戳来自实际定时器变化。
- 优先复用已验证的原驱动执行和芯片合成器，保留带时间戳的寄存器事件日志作为无损中间物。执行器和音源适配由项目实现。
- 明确每声道循环结束、自然结束、释放尾音与淡出。超时、预算耗尽、未知服务／端口或芯片模式都是失败。
- 记录混音、重采样、归一化与滤波参数，并以隔离模拟器录音核对代表性时序和声音。文件载入／内存载入 API 可用时相互对照。
- 使用 [序列重建方法与历史证据](references/sequence-audio.md)，其中 CINEMA 驱动哈希和端口只用于匹配版本。

## 成品检查

读 [音频验收契约](references/audio-contract.md)，准备包含源哈希、结束证据、预期总时长和循环信息的计划，再运行：

```powershell
python scripts/audit_audio.py --plan work/audio-validation.json --report work/audio-report.json
```

WAV 完整读取；其他格式通过可用 FFmpeg 完整解码，也可显式传 `--ffmpeg`。报告分别列出已验证、失败和解码器缺失导致的未验证。满幅采样点是削波复核候选，不能单凭计数断言模拟波形削波。

输出音频、事件日志、输入与驱动身份、结束策略、渲染参数和验证报告。模拟器取证交给 [调试](../debug-pc98-dosbox-x/SKILL.md)，发行与来源交给 [构建发行版](../build-pc98-release/SKILL.md)。

原始资源和驱动保持只读；重建结果写入新文件，并保留输入哈希。压缩层按需使用 [通用压缩技能](../game-compression-codecs/SKILL.md) 的真实解码语义、原生验证与容量规则。
