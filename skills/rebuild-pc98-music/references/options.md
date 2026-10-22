# rebuild-pc98-music 运行选项

首步按[公共配置说明](../../pc98-runtime/USAGE.md)汇总并确认本次有效选项。可复制的配置是 [defaults.json](../config/defaults.json)，机器可读参数表是 [options.json](../config/options.json)。只启用当前任务需要的 actions；已在会话中明确的值直接复用，只询问未确认或变化部分。

## 分离出的参数和启用条件

| 配置键 | 默认值 | 类型或范围 | 作用与选择依据 | 消费位置 |
|---|---|---|---|---|
| `actions` | `["analyze", "reconstruct", "audit"]` | analyze / reconstruct / audit | 本次启用的操作；未选的操作不自动执行。选择表示任务范围，不扩大外部操作授权。 | 技能工作流与工具执行条件 |
| `build_music` | `false` | boolean | 本次是否构建音乐；关闭时不启动重建，既有音频的静态验收仍可执行。 | 音乐工作流 reconstruct 条件 / 项目 music_rebuild、audio_verify 阶段 |
| `allow_runtime_checks` | `true` | boolean | 允许运行游戏、原驱动、原生消费者或模拟器进行动态验证；false 保留所有静态检查和既有证据，不启动动态检查。 | 动态验证工作流 / run_probe.py 启动条件 / check-action runtime-check / 项目阶段选择 |
| `source_kind` | `"identify"` | identify / samples / sequence | 先凭数据和驱动识别采样或序列，不能从扩展名猜测。 | 工作流 → 项目音乐适配器 |
| `compression` | `"preserve"` | preserve / reencode | 未编辑资源保留压缩原字节；编辑后重压需原生验证。 | 工作流 → game-compression-codecs |
| `read_frames` | `65536` | 1..1048576 | 每批读取的 PCM 帧数；始终读取全部数据。 | audit_audio.py → scan_wav |
| `decode_timeout_seconds` | `120` | 0.001..不限 | 压缩音频完整解码时限，超时为失败。 | audit_audio.py → 每轨默认 |
| `decode_codec` | `"pcm_s16le"` | pcm_u8 / pcm_s16le | FFmpeg 解码精度，支持 8/16 位以兼容 Python 3.11；统计量按该精度报告。 | audit_audio.py → FFmpeg -c:a |
| `duration_tolerance_seconds` | `null` | 0..不限 | null 表示一个采样周期；每轨可显式覆盖。 | audit_audio.py → 每轨默认 |
| `tail_seconds` | `0` | 0..不限 | 释放尾音声明的默认秒数，已包含在预期总时长。 | audit_audio.py → 每轨默认 |
| `fade_seconds` | `0` | 0..不限 | 淡出声明的默认秒数，已包含在预期总时长。 | audit_audio.py → 每轨默认 |
| `max_full_scale_samples` | `0` | 0..不限 | 允许的满幅采样计数；放宽值仍须保留削波复核依据。 | audit_audio.py → 每轨默认 |
| `ffmpeg` | `null` | string | FFmpeg 可执行文件；null 使用 PATH 搜索。 | audit_audio.py → --ffmpeg |
| `enable_project_vcs` | `false` | boolean | 为汉化工程启用 Git/SVN 版本管理；总控检测并复用或初始化仓库，工程文件更新只用版本库留存，不生成旧文件备份。 | project_manifest.py / project_vcs.py / 文件更新工作流与 text_manifest.py |

## 项目参数

- `context.audio_plan`：完整音频验收计划；每轨明确值覆盖同名配置默认值。
- `context.adapter_profile`：项目驱动、芯片、循环、混音和重采样参数；由项目执行器消费。

context 路径相对本技能配置文件解析，确认记录保存内容及哈希。项目明确值优先于表中的默认值；把实际 plan/profile 一起展示，不能只询问默认值。更改后更新确认记录；不把历史同名文件当作当前证据。

## 工具与启用动作

- `audit_audio.py` → audit

表中标为“工作流”的设置由执行技能的代理或项目适配器消费，不宣称内置通用执行器。未选动作不自动启动；任务只完成部分阶段时如实报告完成范围。对共享技能传递已确认值及 context，不重复确认。

## 固定要求

- 自然结束或各活动声道循环结束必须有证据；超时不是成功。
- 完整解码、时长、非静音和削波检查不可关闭。
- 驱动执行器与芯片合成器仍由项目提供。

旧命令行不传 --config 时保留原有参数语义。技能执行使用 --config 与 --confirmation；--show-options 只预览而不执行。显式 CLI 若与配置绑定值冲突会拒绝，先修改配置并确认变化。未绑定的输入／输出路径仍使用各工具 --help 中的参数。

项目索引的 `run_options` 可统一设置本表中的八项高层开关，优先于各技能的同名值；`show` 会标明 `project_overrides` 和实际 `execution_plan`。先确认这些开关，再确认当前动作需要的细项，避免在子模块重复询问。参见[八项开关](../../pc98-runtime/USAGE.md#八项首步运行开关)。

启用 enable_project_vcs 时，沿用总控建立的工程 Git／SVN 仓库；更新工程文件前后提交明确文件，不创建旧文件备份。缺少版本库或提交失败时先解决，不伪称已留存历史。见[工程版本管理](../../build-pc98-release/references/project-version-control.md)。
