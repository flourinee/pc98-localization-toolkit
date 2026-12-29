# debug-pc98-dosbox-x 运行选项

通过 `--config` 读取默认配置，命令行显式参数优先覆盖同名配置项。默认模板见 [defaults.json](../config/defaults.json)，完整参数规范见 [options.json](../config/options.json)，跨模块开关见 [公共执行契约](../../pc98-runtime/USAGE.md)。

## 配置参数

| 配置键 | 默认值 | 类型或范围 | 说明 | 消费位置 |
|---|---|---|---|---|
| `allow_runtime_checks` | `true` | boolean | 允许运行游戏、原驱动、原生消费者或模拟器进行动态验证；false 保留所有静态检查和既有证据，不启动动态检查。 | 动态验证工作流 / run_probe.py 与 x86_probe.py 启动条件 / 项目阶段选择 |
| `timeout_seconds` | `40` | 1..600 | 隔离探针最长运行秒数。 | run_probe.py → plan 缺省 timeout_seconds |
| `cycles` | `12000` | 1..不限 | DOSBox-X 固定周期值。 | run_probe.py → plan 缺省 cycles |
| `font_port_readback` | `false` | boolean | 是否为 CG 字库端口回读关闭 vsync 限制。 | run_probe.py → plan 缺省 font_port_readback |
| `font_log_marker` | `null` | string \| null | null 使用 bmp/rom 对应加载日志标记；计划可覆盖。 | run_probe.py → plan 缺省 font_log_marker |
| `memsize` | `16` | 1..63 | DOS 内存大小 MiB。 | run_probe.py → [dosbox] memsize |
| `cpu_core` | `"normal"` | normal / simple / full / dynamic / auto | CPU 核心。切换后重新绑定运行证据。 | run_probe.py → [cpu] core |
| `output` | `"surface"` | surface / overlay / opengl / openglnb / ddraw | 显示输出后端；仅选择安装版本实际支持的值。 | run_probe.py → [sdl] output |
| `poll_seconds` | `0.2` | 0.01..10 | 检查捕获文件的轮询间隔。 | run_probe.py → run |
| `stable_polls` | `3` | 1..100 | 连续满足输出大小的采样次数。 | run_probe.py → run |
| `terminate_timeout_seconds` | `5` | 0.1..60 | 关闭自有探针后的等待时限。 | run_probe.py → run |
| `kill_timeout_seconds` | `5` | 0.1..60 | 终止自有探针后的等待时限。 | run_probe.py → run |
| `palette_format` | `null` | brg4-planar / rgb8-interleaved | 按显存捕获方式选择调色板格式。 | compare_vram.py → --palette-format |
| `vram_name` | `"CGVRAM.BIN"` | string | 捕获的显存文件名。 | compare_vram.py → --vram-name |
| `palette_name` | `"CGPAL.BIN"` | string | 捕获的调色板文件名。 | compare_vram.py → --palette-name |
| `previews` | `true` | boolean | 是否生成显存前后预览。 | compare_vram.py → --previews/--no-previews |
| `png_compress_level` | `9` | 0..9 | PNG 压缩等级，不改变像素。 | compare_vram.py → PNG writer |
| `ignore_fields` | `[]` | strings | 事件比较时忽略的字段。报告列出比较范围。 | compare_event_traces.py → --ignore-field |
| `compare_addresses` | `false` | boolean | 是否要求事件地址相等。 | compare_event_traces.py → --compare-addresses |
| `compare_text` | `false` | boolean | 是否要求事件显示文本相等。 | compare_event_traces.py → --compare-text |
| `binary_start` | `0` | 0..不限 | 二进制比较起始偏移。 | compare_binary_regions.py → --start |
| `binary_length` | `null` | 0..不限 | null 比较到文件末尾；否则精确范围。 | compare_binary_regions.py → --length |
| `expect_identical` | `false` | boolean | 是否以二进制相等作为本次命令退出条件。 | compare_binary_regions.py → --expect-identical |
| `base_ignored_fields` | `["file_offset", "index", "runtime_address", "timestamp", "timestamp_ms"]` | strings | compare_addresses=false 时的基础忽略字段；报告保留实际范围。 | compare_event_traces.py → --base-ignore-field |
| `enable_project_vcs` | `false` | boolean | 为汉化工程启用 Git/SVN 版本管理；总控检测并复用或初始化仓库，工程文件更新只用版本库留存，不生成旧文件备份。 | project_manifest.py / project_vcs.py / 文件更新工作流与 text_manifest.py |

## 上下文文件 (`context`)

- `probe_plan`：隔离输入、输出和字库哈希计划；timeout/cycles/font 设置可覆盖默认值。

## 工具参数绑定

- `compare_routes.py` 使用 `--compare-addresses` 和 `--compare-text` 指定跨模拟器事件差异比较范围。

- `run_probe.py`：无额外选项绑定；`--plan` ← `context.probe_plan`
- `compare_vram.py`：`--palette-format` ← `palette_format`, `--vram-name` ← `vram_name`, `--palette-name` ← `palette_name`, `--previews` ← `previews`, `--png-compress-level` ← `png_compress_level`
- `compare_event_traces.py`：`--ignore-field` ← `ignore_fields`, `--compare-addresses` ← `compare_addresses`, `--compare-text` ← `compare_text`, `--base-ignore-field` ← `base_ignored_fields`
- `compare_binary_regions.py`：`--start` ← `binary_start`, `--length` ← `binary_length`, `--expect-identical` ← `expect_identical`

## 核心不变量

- 探针在独立输出目录运行，校验输入哈希与输出字节数，仅管理当前启动的子进程。
- VRAM 对比遵循 640×400 四平面 MSB-first（每平面 0x8000 字节）格式。
