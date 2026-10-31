# build-pc98-fonts 运行选项

首步按[公共配置说明](../../pc98-runtime/USAGE.md)汇总并确认本次有效选项。可复制的配置是 [defaults.json](../config/defaults.json)，机器可读参数表是 [options.json](../config/options.json)。只启用当前任务需要的 actions；已在会话中明确的值直接复用，只询问未确认或变化部分。

## 分离出的参数和启用条件

| 配置键 | 默认值 | 类型或范围 | 作用与选择依据 | 消费位置 |
|---|---|---|---|---|
| `actions` | `["collect", "map", "build", "canvas", "verify", "inspect", "encode", "decode"]` | collect / map / build / canvas / verify / inspect / encode / decode | 本次启用的操作；未选的操作不自动执行。选择表示任务范围，不扩大外部操作授权。 | 技能工作流与工具执行条件 |
| `font_deployment` | `"emulator"` | emulator / embedded | emulator 构建项目选择的模拟器字体；embedded 构建游戏自带资源并接入加载／取字接口，见[内置字库](embedded-fonts.md)。 | 技能工作流 / execution_plan / project_manifest.py 的 font_embedded 阶段 |
| `build_both_emulator_fonts` | `false` | boolean | 仅用于 emulator；true 同时构建 NP2 与 DOSBox-X 字体，false 沿用单个项目目标。不能与 embedded 同时启用。 | 字库工作流 / project_manifest.py 的 font_np2、font_dosbox_x 阶段 |
| `allow_runtime_checks` | `true` | boolean | 允许运行游戏、原驱动、原生消费者或模拟器进行动态验证；false 保留所有静态检查和既有证据，不启动动态检查。 | 动态验证工作流 / run_probe.py 启动条件 / check-action runtime-check / 项目阶段选择 |
| `encoding` | `"shift_jis"` | string | 原生回退编码。 | collect_effective_chars.py / fontmap_tool.py collect |
| `selection` | `"cjk"` | cjk / unencodable / all | 选择需自定义槽的字符；不省略原文保留槽审计。 | collect_effective_chars.py / fontmap_tool.py collect |
| `overrides` | `[]` | strings | 按顺序应用的有效译文覆盖层。 | collect_effective_chars.py → --overrides |
| `extras` | `[]` | strings | 显式 UI、姓名、片尾等补充来源。 | collect_effective_chars.py → --extras |
| `font_size` | `18` | 1..不限 | WQY 预设字号；多来源必须在每个 source 指定字号。 | build_wqy_interchange.py → --font-size / fontmap_tool.py verify 原生来源核验 |
| `render_mode` | `"native-mask"` | native-mask / native / fit | 默认保持原生点阵；native/fit 需要本次任务明确选择并保留参数。 | WQY / 多来源缺省 source.render_mode |
| `threshold` | `128` | 0..255 | native/fit 的阈值；native-mask 仍要求原生 0/255 点阵。 | WQY / 多来源缺省 source.threshold |
| `x_offset` | `0` | integer | 字形横向偏移，越界仍拒绝。 | WQY / 多来源缺省 source.x_offset / fontmap_tool.py verify 原生来源核验 |
| `y_offset` | `0` | integer | 字形纵向偏移，越界仍拒绝。 | WQY / 多来源缺省 source.y_offset / fontmap_tool.py verify 原生来源核验 |
| `font_index` | `0` | 0..不限 | 多来源缺省的集合字体索引。 | build_font_interchange.py → source.font_index / fontmap_tool.py verify 原生来源核验 |
| `columns` | `32` | 1..不限 | 中性字形预览图每行列数，不改变字形字节。 | 两个 interchange 构建器 → --columns |
| `donor_policy` | `null` | assigned-cjk / assigned / all | null 沿用已确认布局 profile 的捐赠槽策略。 | fontmap_tool.py build-map → --donor-policy |
| `reserve` | `[]` | strings | 必须保留原生字形的代码。 | fontmap_tool.py build-map → --reserve |
| `target` | `[]` | strings | 显式 CHAR=SJISHEX 分配；不可改动既有码位。 | fontmap_tool.py build-map → --target |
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
| `map_encoding` | `null` | string | null 使用码表自己的回退编码；显式值覆盖该编码。 | fontmap_tool.py encode/decode → --encoding |
| `legacy_collect_selection` | `"cjk"` | cjk / unencodable / non-ascii / all | 旧收集器额外支持 non-ascii；主清单收集使用 selection。 | fontmap_tool.py collect → --selection |
| `enable_project_vcs` | `false` | boolean | 为汉化工程启用 Git/SVN 版本管理；总控检测并复用或初始化仓库，工程文件更新只用版本库留存，不生成旧文件备份。 | project_manifest.py / project_vcs.py / 文件更新工作流与 text_manifest.py |

## 项目参数

- `context.font_profile`：多来源字体及逐字选择；source 显式值覆盖配置的默认值。
- `context.layout_profile`：已恢复的原生布局和稳定码位范围。
- `context.canvas_recipe`：画布尺寸、行距、排布和切片参数，供共享画板使用。
- `context.deployment_profile`：项目字体部署规格，绑定码域／模式、资源与字模布局、取字 ABI／缓冲生命周期、内存方案和验收方法；具体格式由项目定义。字体与总控绑定同一规格，引用的程序／资源／适配器另登记哈希依赖，见[内置接口](embedded-fonts.md#取字接口与绘制缓冲)。

context 路径相对本技能配置文件解析，确认记录保存内容及哈希。项目明确值优先于表中的默认值；把实际 plan/profile 一起展示，不能只询问默认值。更改后更新确认记录；不把历史同名文件当作当前证据。

## 工具与启用动作

- `collect_effective_chars.py` → collect
- `build_wqy_interchange.py` → build
- `build_font_interchange.py:wqy-profile` → build
- `build_font_interchange.py:build` → build
- `fontmap_tool.py:collect` → collect
- `fontmap_tool.py:build-map` → map
- `fontmap_tool.py:encode` → encode
- `fontmap_tool.py:decode` → decode
- `fontmap_tool.py:render` → build
- `fontmap_tool.py:verify` → verify
- `fontmap_tool.py:inspect` → inspect

表中标为“工作流”的设置由执行技能的代理或项目适配器消费，不宣称内置通用执行器。未选动作不自动启动；任务只完成部分阶段时如实报告完成范围。对共享技能传递已确认值及 context，不重复确认。

## 固定要求

- 最终编码文本必须通过 OP 解析与源控制符一致性检查；缺失、失败或过期的报告不算静态完成，运行／审校开关不豁免。
- 有效译文、显式覆盖层及 UI/姓名/片尾来源必须按实际任务覆盖。
- 原生几何、稳定码位、保留槽、来源哈希与许可不可关闭。
- 不新增姓名输入器；现有自定义姓名渲染及回退仍需验证。

旧命令行不传 --config 时保留原有参数语义。技能执行使用 --config 与 --confirmation；--show-options 只预览而不执行。显式 CLI 若与配置绑定值冲突会拒绝，先修改配置并确认变化。未绑定的输入／输出路径仍使用各工具 --help 中的参数。

项目索引的 `run_options` 可统一设置 `font_deployment` 及适用的布尔开关，优先于各技能的同名值；`show` 会标明 `project_overrides` 和实际 `execution_plan`。复用当前选择，避免在子模块重复询问。参见[公共选项](../../pc98-runtime/USAGE.md#八项首步运行开关)。

启用 enable_project_vcs 时，沿用总控建立的工程 Git／SVN 仓库；更新工程文件前后提交明确文件，不创建旧文件备份。缺少版本库或提交失败时先解决，不伪称已留存历史。见[工程版本管理](../../build-pc98-release/references/project-version-control.md)。
