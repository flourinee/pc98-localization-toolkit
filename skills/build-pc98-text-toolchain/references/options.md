# build-pc98-text-toolchain 运行选项

通过 `--config` 读取默认配置，命令行显式参数优先覆盖同名配置项。默认模板见 [defaults.json](../config/defaults.json)，完整参数规范见 [options.json](../config/options.json)，跨模块开关见 [公共执行契约](../../pc98-runtime/USAGE.md)。

## 配置参数

| 配置键 | 默认值 | 类型或范围 | 说明 | 消费位置 |
|---|---|---|---|---|
| `allow_runtime_checks` | `true` | boolean | 允许运行游戏、原驱动、原生消费者或模拟器进行动态验证；false 保留所有静态检查和既有证据，不启动动态检查。 | 动态验证工作流 / run_probe.py 启动条件 / 项目阶段选择 |
| `encoding` | `"shift_jis"` | string | 依据已恢复的引擎选择基础编码。 | pc98_text_tool.py audit → --encoding |
| `field` | `"translation_final"` | string | 碰撞检查使用的 CSV 字段。 | pc98_text_tool.py audit → --field |
| `legacy_draft_field` | `"translation_draft"` | string | 旧 CSV 初稿列的显式迁移映射。 | text_manifest.py migrate → --first-field |
| `legacy_final_field` | `"translation_final"` | string | 旧 CSV 终稿列的显式迁移映射。 | text_manifest.py migrate → --final-field |
| `font_map` | `null` | string \| null | 稳定字符映射路径；相对本配置。 | pc98_text_tool.py audit → --map |
| `reserved_hex` | `[]` | strings | 从引擎确认的保留字节序列，逐项传入。 | pc98_text_tool.py audit → --reserved-hex |
| `reserved_json` | `null` | string \| null | 项目保留字节序列文件。审计要求至少一条已确认的保留序列。 | pc98_text_tool.py audit → --reserved-json |
| `enable_project_vcs` | `false` | boolean | 为汉化工程启用 Git/SVN 版本管理；总控检测并复用或初始化仓库，工程文件更新只用版本库留存，不生成旧文件备份。 | project_manifest.py / project_vcs.py / 文件更新工作流与 text_manifest.py |
| `text_csv_layout` | `"full"` | full / minimal | minimal 保留 id、offset、一次译文、兼容的二次译文字段和最终文本五列；未做额外翻译时不新增二次字段值，身份/冲突指纹与采用决定在配套文件。 | text_manifest.py export/import / translation_gaps.py export / 交接说明 |
| `allow_localized_adaptation` | `null` | boolean \| null | 翻译前询问开发者是否允许在准确反映原意的基础上重排文本／语序、增补俚语或短注释并相应调整控制符，允许原文与译文不逐条对应。null 表示尚未询问；true/false 为开发者明确选择。结构调整由项目适配器实现。 | 翻译前开发者契约 / 执行计划 / 共享交接 / 项目适配器构建 |

## 上下文文件 (`context`)

- `op_spec`  自动构建静态解释器所用的结构化 OP 规格，包含规则优先级、参数、状态、语义与逆向证据哈希。

- `op_profile`：源身份、实际编码、字体码表、OP 规格及项目解析器版本绑定的静态验收计划。

## 工具参数绑定

- `text_manifest.py:create`：无额外选项绑定
- `text_manifest.py:migrate`：`--first-field` ← `legacy_draft_field`, `--final-field` ← `legacy_final_field`
- `text_manifest.py:export`：`--csv-layout` ← `text_csv_layout`
- `text_manifest.py:import`：`--csv-layout` ← `text_csv_layout`
- `text_manifest.py:verify`：无额外选项绑定
- `export_stream_records.py`：`--csv-layout` ← `text_csv_layout`
- `pc98_text_tool.py:validate`：无额外选项绑定
- `pc98_text_tool.py:audit`：`--encoding` ← `encoding`, `--field` ← `field`, `--map` ← `font_map`, `--reserved-hex` ← `reserved_hex`, `--reserved-json` ← `reserved_json`
- `audit_ops.py`：无额外选项绑定；`--profile` ← `context.op_profile`

- `static_interpreter.py:build/decode/cfg/run/relocate/explore`：`--spec` ← `context.op_spec`。输入、输出和执行预算见[静态解释器契约](static-interpreter.md)。

## 核心不变量

- 游戏原文全部提取并确认完整性前，翻译阶段保持 blocked（full-source-extraction-incomplete）。
- 主清单保留完整原字节覆盖、稳定记录 ID、未知记录与源顺序。
- 翻译前分离正文与控制符，写回后通过解析器边界回放与无编辑逐字节一致校验。
