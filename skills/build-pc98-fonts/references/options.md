# build-pc98-fonts 运行选项

通过 `--config` 读取默认配置，命令行显式参数优先覆盖同名配置项。默认模板见 [defaults.json](../config/defaults.json)，完整参数规范见 [options.json](../config/options.json)，跨模块开关见 [公共执行契约](../../pc98-runtime/USAGE.md)。

## 配置参数

| 配置键 | 默认值 | 类型或范围 | 说明 | 消费位置 |
|---|---|---|---|---|
| `font_deployment` | `"emulator"` | emulator / embedded | 字库部署方式：emulator 生成项目选择的模拟器字体；embedded 生成游戏自带点阵资源并由项目适配器接入加载/取字。 | 技能工作流 / pc98_options.py execution_plan / project_manifest.py 的 font_embedded 阶段 |
| `build_both_emulator_fonts` | `false` | boolean | 仅适用于 emulator。true 同时构建 NP2 与 DOSBox-X 字库，false 使用项目指定的单个目标。 | 字库工作流 / project_manifest.py 的 font_np2、font_dosbox_x 阶段 |
| `allow_runtime_checks` | `true` | boolean | 允许运行游戏、原驱动、原生消费者或模拟器进行动态验证；false 保留所有静态检查和既有证据，不启动动态检查。 | 动态验证工作流 / run_probe.py 启动条件 / 项目阶段选择 |
| `encoding` | `"shift_jis"` | string | 原生回退编码。 | collect_effective_chars.py / fontmap_tool.py collect |
| `selection` | `"cjk"` | cjk / unencodable / all | 选择需自定义槽的字符；不省略原文保留槽审计。 | collect_effective_chars.py / fontmap_tool.py collect |
| `overrides` | `[]` | strings | 按顺序应用的有效译文覆盖层。 | collect_effective_chars.py → --overrides |
| `extras` | `[]` | strings | 显式 UI、姓名、片尾等补充来源。 | collect_effective_chars.py → --extras |
| `font_size` | `18` | 1..不限 | WQY 预设字号。多来源配置为每个 source 指定字号。 | build_wqy_interchange.py → --font-size / fontmap_tool.py verify 原生来源核验 |
| `render_mode` | `"native-mask"` | native-mask / native / fit | 默认保持原生点阵；native/fit 需要本次任务明确选择并保留参数。 | WQY / 多来源缺省 source.render_mode |
| `threshold` | `128` | 0..255 | native/fit 的阈值；native-mask 仍要求原生 0/255 点阵。 | WQY / 多来源缺省 source.threshold |
| `x_offset` | `0` | integer | 字形横向偏移，越界仍拒绝。 | WQY / 多来源缺省 source.x_offset / fontmap_tool.py verify 原生来源核验 |
| `y_offset` | `0` | integer | 字形纵向偏移，越界仍拒绝。 | WQY / 多来源缺省 source.y_offset / fontmap_tool.py verify 原生来源核验 |
| `font_index` | `0` | 0..不限 | 多来源缺省的集合字体索引。 | build_font_interchange.py → source.font_index / fontmap_tool.py verify 原生来源核验 |
| `columns` | `32` | 1..不限 | 中性字形预览图每行列数，不改变字形字节。 | 两个 interchange 构建器 → --columns |
| `donor_policy` | `null` | assigned-cjk / assigned / all | null 沿用已确认布局 profile 的捐赠槽策略。 | fontmap_tool.py build-map → --donor-policy |
| `reserve` | `[]` | strings | 保留原生字形的代码。 | fontmap_tool.py build-map → --reserve |
| `target` | `[]` | strings | 显式 CHAR=SJISHEX 分配，保持既有码位稳定。 | fontmap_tool.py build-map → --target |
| `mapping_policy` | `"cjk"` | cjk / unencodable / non-ascii / all | 编码时使用自定义码表的字符范围。 | fontmap_tool.py encode → --mapping-policy |
| `decode_errors` | `"strict"` | strict / replace | replace 仅用于诊断预览，不用于无损重建。 | fontmap_tool.py decode → --errors |
| `canvas_enabled` | `false` | boolean | 需要整名/整句画布时启用，共享技能复用已确认尺寸与渲染选择。 | 工作流 → compose-native-font-canvas |
| `legacy_render_font_size` | `16` | 1..不限 | 旧 BMP 渲染器字号，保留原 CLI 默认。 | fontmap_tool.py render → --font-size |
| `legacy_render_scale` | `4` | 1..不限 | 旧 BMP fit 模式的采样倍率。 | fontmap_tool.py render → --scale |
| `legacy_render_mode` | `"fit"` | fit / native / native-mask | 旧 BMP CLI 兼容默认；技能构建优先选择原生 interchange。 | fontmap_tool.py render → --render-mode |
| `legacy_render_threshold` | `160` | 0..255 | 旧 BMP 渲染器阈值。 | fontmap_tool.py render → --threshold |
| `clear_unused` | `false` | boolean | 是否清空未使用捐赠槽；须符合原字形保留审计。 | fontmap_tool.py render → --clear-unused |
| `legacy_fields` | `[]` | strings | 旧 CSV/JSON 收集器的译文列；空数组沿用其字段规则。 | fontmap_tool.py collect → --field |
| `all_json_strings` | `false` | boolean | 旧 JSON 收集器是否收集全部非来源字符串；须确认范围。 | fontmap_tool.py collect → --all-json-strings |
| `map_encoding` | `null` | string \| null | null 使用码表自己的回退编码；显式值覆盖该编码。 | fontmap_tool.py encode/decode → --encoding |
| `legacy_collect_selection` | `"cjk"` | cjk / unencodable / non-ascii / all | 旧收集器额外支持 non-ascii；主清单收集使用 selection。 | fontmap_tool.py collect → --selection |
| `enable_project_vcs` | `false` | boolean | 为汉化工程启用 Git/SVN 版本管理；总控检测并复用或初始化仓库，工程文件更新只用版本库留存，不生成旧文件备份。 | project_manifest.py / project_vcs.py / 文件更新工作流与 text_manifest.py |

## 上下文文件 (`context`)


`canvas_recipe`、`deployment_profile` 由调用方通过配置解析结果或共享交接读取，记录路径和文件指纹，供项目适配器使用。

- `font_profile`：多来源字体及逐字选择；source 显式值覆盖配置的默认值。
- `layout_profile`：已恢复的原生布局和稳定码位范围。
- `canvas_recipe`：画布尺寸、行距、排布和切片参数，供共享画板使用。
- `deployment_profile`：项目字体部署规格：显示路径、资源/索引格式、加载与内存方案、适配器和验收产物；不提供通用引擎补丁。

## 工具参数绑定

- `collect_effective_chars.py`：`--encoding` ← `encoding`, `--selection` ← `selection`, `--overrides` ← `overrides`, `--extras` ← `extras`
- `build_wqy_interchange.py`：`--font-size` ← `font_size`, `--render-mode` ← `render_mode`, `--threshold` ← `threshold`, `--x-offset` ← `x_offset`, `--y-offset` ← `y_offset`, `--columns` ← `columns`
- `build_font_interchange.py:wqy-profile`：无额外选项绑定
- `build_font_interchange.py:build`：`--columns` ← `columns`；`--profile` ← `context.font_profile`
- `fontmap_tool.py:collect`：`--encoding` ← `encoding`, `--selection` ← `legacy_collect_selection`, `--field` ← `legacy_fields`, `--all-json-strings` ← `all_json_strings`
- `fontmap_tool.py:build-map`：`--donor-policy` ← `donor_policy`, `--reserve` ← `reserve`, `--target` ← `target`；`--profile` ← `context.layout_profile`
- `fontmap_tool.py:encode`：`--mapping-policy` ← `mapping_policy`, `--encoding` ← `map_encoding`
- `fontmap_tool.py:decode`：`--errors` ← `decode_errors`, `--encoding` ← `map_encoding`
- `fontmap_tool.py:render`：`--font-index` ← `font_index`, `--font-size` ← `legacy_render_font_size`, `--scale` ← `legacy_render_scale`, `--render-mode` ← `legacy_render_mode`, `--threshold` ← `legacy_render_threshold`, `--x-offset` ← `x_offset`, `--y-offset` ← `y_offset`, `--clear-unused` ← `clear_unused`
- `fontmap_tool.py:verify`：`--source-font-size` ← `font_size`, `--source-font-index` ← `font_index`, `--source-x-offset` ← `x_offset`, `--source-y-offset` ← `y_offset`
- `fontmap_tool.py:inspect`：无额外选项绑定

## 核心不变量

- 最终编码文本需通过 OP 解析与源控制符一致性检查。
- 字符收集覆盖有效译文、显式覆盖层及补充 UI/姓名/片尾来源。
- 保持原生几何、稳定码位、保留槽、来源哈希与各字体许可证。

## Win16 点阵字体

`build_win16_ttf.py --config` 绑定 `win16_family`、`win16_code_format`、`win16_advance_mode`、`win16_monochrome`。

- 默认检查 Shift-JIS 字节结构，保留自定义槽到 Unicode 字形的映射。JIS 区位须显式加 `--code-format jis`，例如 3021 将转换为 889F。自定义槽仍需在目标 GDI 验证。
- `--advance-mode slot` 对双字节使用完整字格，对单字节使用半个字高（向下取整，最小 1，不超过字格宽度）。`--advance-mode cell` 保留统一步进。每个条目的 `win16_advance` 可按实测指定像素步进，优先于上述策略。超出步进的墨迹会被拒绝，不缩放或裁切。
- 同一字体名写入英文和日文 Windows 名称记录。`--monochrome` 添加请求网格拟合、关闭灰度的 `gasp` 偏好。栅格器可自行决定效果，发布前应在实际 Windows 环境检查枚举、选字和字距。
