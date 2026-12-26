# rebuild-pc98-music 运行选项

通过 `--config` 读取默认配置，命令行显式参数优先覆盖同名配置项。默认模板见 [defaults.json](../config/defaults.json)，完整参数规范见 [options.json](../config/options.json)，跨模块开关见 [公共执行契约](../../pc98-runtime/USAGE.md)。

## 配置参数

| 配置键 | 默认值 | 类型或范围 | 说明 | 消费位置 |
|---|---|---|---|---|
| `build_music` | `false` | boolean | 本次是否构建音乐；关闭时不启动重建，既有音频的静态验收仍可执行。 | 音乐工作流 reconstruct 条件 / 项目 music_rebuild、audio_verify 阶段 |
| `allow_runtime_checks` | `true` | boolean | 允许运行游戏、原驱动、原生消费者或模拟器进行动态验证；false 保留所有静态检查和既有证据，不启动动态检查。 | 动态验证工作流 / run_probe.py 启动条件 / 项目阶段选择 |
| `source_kind` | `"identify"` | identify / samples / sequence | 依据数据与驱动识别采样或序列。 | 工作流 → 项目音乐适配器 |
| `compression` | `"preserve"` | preserve / reencode | 未编辑资源保留压缩原字节；编辑后重压需原生验证。 | 工作流 → game-compression-codecs |
| `read_frames` | `65536` | 1..1048576 | 每批读取的 PCM 帧数；始终读取全部数据。 | audit_audio.py → scan_wav |
| `decode_timeout_seconds` | `120` | 0.001..不限 | 压缩音频完整解码时限，超时为失败。 | audit_audio.py → 每轨默认 |
| `decode_codec` | `"pcm_s16le"` | pcm_u8 / pcm_s16le | FFmpeg 解码精度，支持 8/16 位以兼容 Python 3.11；统计量按该精度报告。 | audit_audio.py → FFmpeg -c:a |
| `duration_tolerance_seconds` | `null` | 0..不限 | null 表示一个采样周期；每轨可显式覆盖。 | audit_audio.py → 每轨默认 |
| `tail_seconds` | `0` | 0..不限 | 释放尾音声明的默认秒数，已包含在预期总时长。 | audit_audio.py → 每轨默认 |
| `fade_seconds` | `0` | 0..不限 | 淡出声明的默认秒数，已包含在预期总时长。 | audit_audio.py → 每轨默认 |
| `max_full_scale_samples` | `0` | 0..不限 | 允许的满幅采样计数；放宽值仍须保留削波复核依据。 | audit_audio.py → 每轨默认 |
| `ffmpeg` | `null` | string \| null | FFmpeg 可执行文件；null 使用 PATH 搜索。 | audit_audio.py → --ffmpeg |
| `enable_project_vcs` | `false` | boolean | 为汉化工程启用 Git/SVN 版本管理；总控检测并复用或初始化仓库，工程文件更新只用版本库留存，不生成旧文件备份。 | project_manifest.py / project_vcs.py / 文件更新工作流与 text_manifest.py |

## 上下文文件 (`context`)


`adapter_profile` 由调用方通过配置解析结果或共享交接读取，记录路径和文件指纹，供项目适配器使用。

- `audio_plan`：完整音频验收计划，可逐轨提供 loop、volume_events 和 volume_events_before。每轨明确值覆盖同名配置默认值。
- `adapter_profile`：项目驱动、芯片、循环、混音和重采样参数；由项目执行器消费。

## 工具参数绑定

- `audit_audio.py`：`--read-frames` ← `read_frames`, `--decode-timeout-seconds` ← `decode_timeout_seconds`, `--decode-codec` ← `decode_codec`, `--duration-tolerance-seconds` ← `duration_tolerance_seconds`, `--tail-seconds` ← `tail_seconds`, `--fade-seconds` ← `fade_seconds`, `--max-full-scale-samples` ← `max_full_scale_samples`, `--ffmpeg` ← `ffmpeg`；`--plan` ← `context.audio_plan`

## 核心不变量

- 每条音轨需具备自然结束或全部活动声道循环结束证据。
- 完整解码音频并校验时长、非静音与满幅采样阈值。
