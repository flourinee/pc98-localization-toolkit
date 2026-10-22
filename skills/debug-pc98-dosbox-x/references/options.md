# debug-pc98-dosbox-x 运行选项

首步按[公共配置说明](../../pc98-runtime/USAGE.md)汇总并确认本次有效选项。可复制的配置是 [defaults.json](../config/defaults.json)，机器可读参数表是 [options.json](../config/options.json)。只启用当前任务需要的 actions；已在会话中明确的值直接复用，只询问未确认或变化部分。

## 分离出的参数和启用条件

| 配置键 | 默认值 | 类型或范围 | 作用与选择依据 | 消费位置 |
|---|---|---|---|---|
| `actions` | `["preflight", "compare-vram", "compare-events", "compare-binary", "route"]` | preflight / probe / compare-vram / compare-events / compare-binary / patch / route | 本次启用的操作；未选的操作不自动执行。选择表示任务范围，不扩大外部操作授权。 | 技能工作流与工具执行条件 |
| `allow_runtime_checks` | `true` | boolean | 允许运行游戏、原驱动、原生消费者或模拟器进行动态验证；false 保留所有静态检查和既有证据，不启动动态检查。 | 动态验证工作流 / run_probe.py 启动条件 / check-action runtime-check / 项目阶段选择 |
| `timeout_seconds` | `40` | 1..600 | 隔离探针最长运行秒数。 | run_probe.py → plan 缺省 timeout_seconds |
| `cycles` | `12000` | 1..不限 | DOSBox-X 固定周期值。 | run_probe.py → plan 缺省 cycles |
| `font_port_readback` | `false` | boolean | 是否为 CG 字库端口回读关闭 vsync 限制。 | run_probe.py → plan 缺省 font_port_readback |
| `font_log_marker` | `null` | string | null 使用 bmp/rom 对应加载日志标记；计划可覆盖。 | run_probe.py → plan 缺省 font_log_marker |
| `memsize` | `16` | 1..63 | DOS 内存大小 MiB。 | run_probe.py → [dosbox] memsize |
| `cpu_core` | `"normal"` | normal / simple / full / dynamic / auto | CPU 核心；切换后必须重新绑定运行证据。 | run_probe.py → [cpu] core |
| `output` | `"surface"` | surface / overlay / opengl / openglnb / ddraw | 显示输出后端；仅选择安装版本实际支持的值。 | run_probe.py → [sdl] output |
| `poll_seconds` | `0.2` | 0.01..10 | 检查捕获文件的轮询间隔。 | run_probe.py → run |
| `stable_polls` | `3` | 1..100 | 连续满足输出大小的采样次数。 | run_probe.py → run |
| `terminate_timeout_seconds` | `5` | 0.1..60 | 关闭自有探针后的等待时限。 | run_probe.py → run |
| `kill_timeout_seconds` | `5` | 0.1..60 | 终止自有探针后的等待时限。 | run_probe.py → run |
| `palette_format` | `null` | brg4-planar / rgb8-interleaved | 必须依据捕获方式明确选定，不能按文件长度猜。 | compare_vram.py → --palette-format |
| `vram_name` | `"CGVRAM.BIN"` | string | 捕获的显存文件名。 | compare_vram.py → --vram-name |
| `palette_name` | `"CGPAL.BIN"` | string | 捕获的调色板文件名。 | compare_vram.py → --palette-name |
| `previews` | `true` | boolean | 是否生成显存前后预览。 | compare_vram.py → --previews/--no-previews |
| `png_compress_level` | `9` | 0..9 | PNG 压缩等级，不改变像素。 | compare_vram.py → PNG writer |
| `ignore_fields` | `[]` | strings | 事件比较中明确忽略的字段；报告必须列出比较范围。 | compare_event_traces.py → --ignore-field |
| `compare_addresses` | `false` | boolean | 是否要求事件地址相等。 | compare_event_traces.py → --compare-addresses |
| `compare_text` | `false` | boolean | 是否要求事件显示文本相等。 | compare_event_traces.py → --compare-text |
| `binary_start` | `0` | 0..不限 | 二进制比较起始偏移。 | compare_binary_regions.py → --start |
| `binary_length` | `null` | 0..不限 | null 比较到文件末尾；否则精确范围。 | compare_binary_regions.py → --length |
| `expect_identical` | `false` | boolean | 是否以二进制相等作为本次命令退出条件。 | compare_binary_regions.py → --expect-identical |
| `base_ignored_fields` | `["file_offset", "index", "runtime_address", "timestamp", "timestamp_ms"]` | strings | compare_addresses=false 时的基础忽略字段；报告保留实际范围。 | compare_event_traces.py → --base-ignore-field |
| `enable_project_vcs` | `false` | boolean | 为汉化工程启用 Git/SVN 版本管理；总控检测并复用或初始化仓库，工程文件更新只用版本库留存，不生成旧文件备份。 | project_manifest.py / project_vcs.py / 文件更新工作流与 text_manifest.py |

## 项目参数

- `context.probe_plan`：隔离输入、输出和字库哈希计划；timeout/cycles/font 设置可覆盖默认值。

context 路径相对本技能配置文件解析，确认记录保存内容及哈希。项目明确值优先于表中的默认值；把实际 plan/profile 一起展示，不能只询问默认值。更改后更新确认记录；不把历史同名文件当作当前证据。

## 工具与启用动作

- `run_probe.py` → 按 --check 选择 preflight/probe
- `compare_vram.py` → compare-vram
- `compare_event_traces.py` → compare-events
- `compare_binary_regions.py` → compare-binary

表中标为“工作流”的设置由执行技能的代理或项目适配器消费，不宣称内置通用执行器。未选动作不自动启动；任务只完成部分阶段时如实报告完成范围。对共享技能传递已确认值及 context，不重复确认。

## 固定要求

- 全新隔离目录、精确输入哈希和输出大小、仅清理自有进程始终执行。
- 四平面 640×400/MSB-first/0x8000 布局是已验证格式事实，不是尺寸选项。
- 关闭预览不关闭像素、调色板和屏外显存比较。
- 直达探针不能替代正常路线证据。

旧命令行不传 --config 时保留原有参数语义。技能执行使用 --config 与 --confirmation；--show-options 只预览而不执行。显式 CLI 若与配置绑定值冲突会拒绝，先修改配置并确认变化。未绑定的输入／输出路径仍使用各工具 --help 中的参数。

项目索引的 `run_options` 可统一设置本表中的八项高层开关，优先于各技能的同名值；`show` 会标明 `project_overrides` 和实际 `execution_plan`。先确认这些开关，再确认当前动作需要的细项，避免在子模块重复询问。参见[八项开关](../../pc98-runtime/USAGE.md#八项首步运行开关)。

启用 enable_project_vcs 时，沿用总控建立的工程 Git／SVN 仓库；更新工程文件前后提交明确文件，不创建旧文件备份。缺少版本库或提交失败时先解决，不伪称已留存历史。见[工程版本管理](../../build-pc98-release/references/project-version-control.md)。
