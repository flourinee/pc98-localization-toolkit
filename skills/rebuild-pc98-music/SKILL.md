---
name: rebuild-pc98-music
description: "恢复 PC-98 采样或驱动序列音乐，定义原驱动回放与音源适配并校验音频成品；驱动执行器由项目提供。"
---

# PC-98 音乐重建

## 执行契约

依据[执行契约与配置](../pc98-runtime/USAGE.md)，复用用户任务、项目配置及有效上游交接。开工前集中询问主要关键契约项，当前会话已确认的项直接沿用；常规实现参数自主决定。参数说明见[本技能选项](references/options.md)，通过 `--config` 提供默认配置，命令行显式参数优先覆盖。

先判断负载是采样音频还是驻留驱动解释的序列。使用项目已有、哈希匹配的分析；需要新分析时调用 [PC-98 IDA 逆向](../reverse-pc98-ida/SKILL.md)。

按 `build_music` 选择流程。启用时执行项目构建器及成品审计，关闭时可分析已有来源或核对现有音频。

## 重建与证据

- 恢复驱动安装／调用接口、活动声道、乐器、端口、IRQ、芯片时钟及定时器更新。时间戳来自实际定时器变化。
- 优先复用已验证的原驱动执行和芯片合成器，保留带时间戳的寄存器事件日志作为无损中间物。执行器和音源适配由项目实现。
- 明确每声道循环结束、自然结束、释放尾音与淡出。超时、预算耗尽、未知服务／端口或芯片模式都是失败。
- 循环曲必须复核前奏只播一次、中间轮不播放释放尾音、最终轮保留尾音。检查接缝、暂停和跨音源恢复，保留原谱休止。使用共享库 `pc98_toolkit.music` 生成和校验循环区。
- FM/SSG 重建必须核对首拍及短音符的逻辑音量、软件包络和寄存器写入顺序。先用匹配驱动的轨迹确认音量控制权，再选用 `volume_update`。参见[循环与包络实例](references/sequence-audio.md)。
- 记录混音、重采样、归一化与滤波参数，并以隔离模拟器录音核对代表性时序和声音。文件载入／内存载入 API 可用时相互对照。
- 使用 [序列重建方法与历史证据](references/sequence-audio.md)，其中 CINEMA 驱动哈希和端口只用于匹配版本。

## 成品检查

读 [音频验收契约](references/audio-contract.md)，准备包含源哈希、结束证据、预期总时长和循环信息的计划，再运行：

```powershell
python scripts/audit_audio.py --plan work/audio-validation.json --report work/audio-report.json
```

RIFF/WAVE 文件按 PCM 完整读取，结构损坏记为失败。其余格式通过 FFmpeg 解码，可使用 `--ffmpeg` 指定程序。按轨记录实际状态、时长、循环、音量及问题。

输出音频、事件日志、输入与驱动身份、结束策略、渲染参数和验证报告。模拟器取证交给 [调试](../debug-pc98-dosbox-x/SKILL.md)，发行与来源交给 [构建发行版](../build-pc98-release/SKILL.md)。

原件与驱动保持只读。保留输入哈希，更新派生文件时使用原子替换。压缩层参见[通用压缩技能](../game-compression-codecs/SKILL.md)。

## 0.4.0

跨版本配乐匹配使用 `pc98_toolkit.multimedia` 的场景核对，语音候选、角色与完整片号证据见 `pc98_toolkit.voices`。调用驱动可参考[端口实测](../debug-pc98-dosbox-x/references/x86-probe.md)。
