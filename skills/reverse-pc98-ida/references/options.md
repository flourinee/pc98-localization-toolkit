# reverse-pc98-ida 运行选项

首步按[公共配置说明](../../pc98-runtime/USAGE.md)汇总并确认本次有效选项。可复制的配置是 [defaults.json](../config/defaults.json)，机器可读参数表是 [options.json](../config/options.json)。只启用当前任务需要的 actions；已在会话中明确的值直接复用，只询问未确认或变化部分。

## 分离出的参数和启用条件

| 配置键 | 默认值 | 类型或范围 | 作用与选择依据 | 消费位置 |
|---|---|---|---|---|
| `actions` | `["inspect", "unpack", "loader", "interpreter", "render", "consumers"]` | inspect / unpack / loader / interpreter / render / consumers / idb-annotations | 本次启用的操作；未选的操作不自动执行。选择表示任务范围，不扩大外部操作授权。 | 技能工作流与工具执行条件 |
| `allow_runtime_checks` | `true` | boolean | 允许运行游戏、原驱动、原生消费者或模拟器进行动态验证；false 保留所有静态检查和既有证据，不启动动态检查。 | 动态验证工作流 / run_probe.py 启动条件 / check-action runtime-check / 项目阶段选择 |
| `connection` | `"existing-evidence"` | existing-evidence / mcp / cli / local-static | 优先使用与源哈希匹配的既有分析；需要实时分析时选 mcp 或 cli。 | 工作流 → ida-mcp-reverse |
| `evidence_reuse` | `true` | boolean | 复用哈希匹配的分析，输入变更时重新定位。 | 工作流 → ida-mcp-reverse |
| `native_probes` | `false` | boolean | 是否安排原生组件取证；执行由调试技能与项目提供。 | 工作流 → debug-pc98-dosbox-x |
| `address_view` | `"all"` | all / file / runtime | 报告使用文件偏移、运行地址或二者；证据始终保留各地址空间。 | 工作流 → ida-mcp-reverse |
| `enable_project_vcs` | `false` | boolean | 为汉化工程启用 Git/SVN 版本管理；总控检测并复用或初始化仓库，工程文件更新只用版本库留存，不生成旧文件备份。 | project_manifest.py / project_vcs.py / 文件更新工作流与 text_manifest.py |

## 项目参数

- `context.analysis_profile`：项目分析范围、目标实例与源版本说明；不能替代实际 IDB 身份检查。

context 路径相对本技能配置文件解析，确认记录保存内容及哈希。项目明确值优先于表中的默认值；把实际 plan/profile 一起展示，不能只询问默认值。更改后更新确认记录；不把历史同名文件当作当前证据。

## 工具与启用动作

本模块通过 IDA／本地分析工作流消费设置，没有内置引擎执行器。

表中标为“工作流”的设置由执行技能的代理或项目适配器消费，不宣称内置通用执行器。未选动作不自动启动；任务只完成部分阶段时如实报告完成范围。对共享技能传递已确认值及 context，不重复确认。

## 固定要求

- 实例、源文件、IDB 和解包层身份必须匹配。
- 地址空间与消费者证据不可省略。
- IDB 注释只在任务授权范围内执行；配置不是额外授权。

旧命令行不传 --config 时保留原有参数语义。技能执行使用 --config 与 --confirmation；--show-options 只预览而不执行。显式 CLI 若与配置绑定值冲突会拒绝，先修改配置并确认变化。未绑定的输入／输出路径仍使用各工具 --help 中的参数。

项目索引的 `run_options` 可统一设置本表中的八项高层开关，优先于各技能的同名值；`show` 会标明 `project_overrides` 和实际 `execution_plan`。先确认这些开关，再确认当前动作需要的细项，避免在子模块重复询问。参见[八项开关](../../pc98-runtime/USAGE.md#八项首步运行开关)。

启用 enable_project_vcs 时，沿用总控建立的工程 Git／SVN 仓库；更新工程文件前后提交明确文件，不创建旧文件备份。缺少版本库或提交失败时先解决，不伪称已留存历史。见[工程版本管理](../../build-pc98-release/references/project-version-control.md)。
