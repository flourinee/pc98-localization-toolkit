# build-pc98-text-toolchain 运行选项

首步按[公共配置说明](../../pc98-runtime/USAGE.md)汇总并确认本次有效选项。可复制的配置是 [defaults.json](../config/defaults.json)，机器可读参数表是 [options.json](../config/options.json)。只启用当前任务需要的 actions；已在会话中明确的值直接复用，只询问未确认或变化部分。

## 分离出的参数和启用条件

| 配置键 | 默认值 | 类型或范围 | 作用与选择依据 | 消费位置 |
|---|---|---|---|---|
| `actions` | `["extract", "migrate", "export", "import", "verify", "audit", "rebuild"]` | extract / migrate / export / import / verify / audit / rebuild | 本次启用的操作；未选的操作不自动执行。选择表示任务范围，不扩大外部操作授权。 | 技能工作流与工具执行条件 |
| `allow_runtime_checks` | `true` | boolean | 允许运行游戏、原驱动、原生消费者或模拟器进行动态验证；false 保留所有静态检查和既有证据，不启动动态检查。 | 动态验证工作流 / run_probe.py 启动条件 / check-action runtime-check / 项目阶段选择 |
| `encoding` | `"shift_jis"` | string | 无字体映射时的基础编码；必须符合已恢复的引擎。 | pc98_text_tool.py audit → --encoding |
| `field` | `"translation_final"` | string | 碰撞检查使用的 CSV 字段。 | pc98_text_tool.py audit → --field |
| `legacy_draft_field` | `"translation_draft"` | string | 旧 CSV 初稿列的显式迁移映射。 | text_manifest.py migrate → --first-field |
| `legacy_final_field` | `"translation_final"` | string | 旧 CSV 终稿列的显式迁移映射。 | text_manifest.py migrate → --final-field |
| `font_map` | `null` | string | 稳定字符映射路径；相对本配置。 | pc98_text_tool.py audit → --map |
| `reserved_hex` | `[]` | strings | 从引擎确认的保留字节序列，逐项传入。 | pc98_text_tool.py audit → --reserved-hex |
| `reserved_json` | `null` | string | 保留序列文件路径；不能用空配置绕过引擎保留码审计。 | pc98_text_tool.py audit → --reserved-json |
| `enable_project_vcs` | `false` | boolean | 为汉化工程启用 Git/SVN 版本管理；总控检测并复用或初始化仓库，工程文件更新只用版本库留存，不生成旧文件备份。 | project_manifest.py / project_vcs.py / 文件更新工作流与 text_manifest.py |
| `text_csv_layout` | `"full"` | full / minimal | minimal 仅导出 id、offset、初翻、二次翻译、最终文本五列；身份/冲突指纹与补译采用决定保存在配套文件。 | text_manifest.py export/import / translation_gaps.py export / 交接说明 |

## 项目参数

`context.op_profile` 绑定 OP 静态验收计划的内容与哈希；CLI 的 --profile 必须指向同一文件。输入主清单、源目录、最终消费者流目录和报告路径仍由命令指定，见[OP 校验](op-static-audit.md)。text_csv_layout 绑定主清单及流导出的 --csv-layout，见[最小 CSV](minimal-csv.md)。

context 路径相对本技能配置文件解析，确认记录保存内容及哈希。项目明确值优先于表中的默认值；把实际 plan/profile 一起展示，不能只询问默认值。更改后更新确认记录；不把历史同名文件当作当前证据。

## 工具与启用动作

- `text_manifest.py:create` → extract
- `text_manifest.py:migrate` → migrate
- `text_manifest.py:export` → export
- `text_manifest.py:import` → import
- `text_manifest.py:verify` → verify
- `export_stream_records.py` → extract
- `pc98_text_tool.py:validate` → verify
- `pc98_text_tool.py:audit` → audit
- `audit_ops.py` → audit
- `static_interpreter.py:build/decode` → extract
- `static_interpreter.py:cfg/run` → audit（离线执行，不启动游戏）

静态解释器的 `--spec` 绑定 `context.op_spec`，采用带哈希证据的结构化 OP JSON；生成目录、消费者流、状态输入和步数限制由命令指定。见[静态解释器契约](static-interpreter.md)。

表中标为“工作流”的设置由执行技能的代理或项目适配器消费，不宣称内置通用执行器。未选动作不自动启动；任务只完成部分阶段时如实报告完成范围。对共享技能传递已确认值及 context，不重复确认。

## 固定要求

- 最终编码流必须通过实际解析器的文本/OP 边界检测，并逐项核对源控制符、参数、顺序和目标；缺少证据不能通过静态验收。
- 游戏原文全部提取且完整性证据有效前，所有翻译活动标记 blocked（full-source-extraction-incomplete）；任何运行开关均不豁免。
- 原字节、完整稳定 ID、未知记录与源顺序始终保留。
- 复杂写回验证目标身份、控制语义及无编辑逐字节一致。
- pack-spans 已废弃。

旧命令行不传 --config 时保留原有参数语义。技能执行使用 --config 与 --confirmation；--show-options 只预览而不执行。显式 CLI 若与配置绑定值冲突会拒绝，先修改配置并确认变化。未绑定的输入／输出路径仍使用各工具 --help 中的参数。

项目索引的 `run_options` 可统一设置本表中的八项高层开关，优先于各技能的同名值；`show` 会标明 `project_overrides` 和实际 `execution_plan`。先确认这些开关，再确认当前动作需要的细项，避免在子模块重复询问。参见[八项开关](../../pc98-runtime/USAGE.md#八项首步运行开关)。

启用 enable_project_vcs 时，沿用总控建立的工程 Git／SVN 仓库；更新工程文件前后提交明确文件，不创建旧文件备份。缺少版本库或提交失败时先解决，不伪称已留存历史。见[工程版本管理](../../build-pc98-release/references/project-version-control.md)。
