# translate-pc98-text 运行选项

首步按[公共配置说明](../../pc98-runtime/USAGE.md)汇总并确认本次有效选项。可复制的配置是 [defaults.json](../config/defaults.json)，机器可读参数表是 [options.json](../config/options.json)。只启用当前任务需要的 actions；已在会话中明确的值直接复用，只询问未确认或变化部分。

## 分离出的参数和启用条件

| 配置键 | 默认值 | 类型或范围 | 作用与选择依据 | 消费位置 |
|---|---|---|---|---|
| `actions` | `["context", "terminology", "draft", "polish", "review", "audit", "handoff"]` | context / terminology / draft / polish / review / audit / handoff | 本次启用的操作；未选的操作不自动执行。选择表示任务范围，不扩大外部操作授权。 | 技能工作流与工具执行条件 |
| `translation_subagents` | `true` | boolean | 同时控制初翻和校对子代理；false 全部由主执行者完成，不自动调用翻译或校对子代理。 | 翻译执行计划 / 共享翻译交接 / audit_translation.py |
| `skip_second_pass_and_review` | `false` | boolean | 跳过二次翻译、润色及语义校对，仍执行术语、占位符、编码和容量等静态检查；不生成已审校声明。 | 翻译工作流 / audit_translation.py / 项目阶段选择 |
| `allow_runtime_checks` | `true` | boolean | 允许运行游戏、原驱动、原生消费者或模拟器进行动态验证；false 保留所有静态检查和既有证据，不启动动态检查。 | 动态验证工作流 / run_probe.py 启动条件 / check-action runtime-check / 项目阶段选择 |
| `encoding` | `"shift_jis"` | string | 基础编码；应与文本模块及目标引擎一致。 | audit_translation.py → --encoding / 共享译文预算 |
| `font_map` | `null` | string | 稳定字体映射文件。 | audit_translation.py → --map |
| `overrides` | `[]` | strings | 显式按数组顺序应用的译文覆盖层。 | 三个翻译工具 → --overrides |
| `placeholder_regex` | `null` | string | 项目占位符正则；null 复用通用机械审计默认表达式。 | audit_translation.py → --placeholder-regex |
| `max_total_bytes` | `null` | 0..不限 | 有效译文总体编码预算；null 只不设置总体预算，其他检查仍执行。 | audit_translation.py → --max-total-bytes |
| `handoff_mode` | `"local"` | local / external-requested | local 保存可逆交接产物；external-requested 表示用户另行要求外部发送。 | 工作流 → localize-game-text-two-pass；本工具不发送消息 |

## 项目参数

本技能没有额外 plan/profile 绑定。输入主清单和输出路径仍由具体命令指定。

context 路径相对本技能配置文件解析，确认记录保存内容及哈希。项目明确值优先于表中的默认值；把实际 plan/profile 一起展示，不能只询问默认值。更改后更新确认记录；不把历史同名文件当作当前证据。

## 工具与启用动作

- `prepare_context.py` → context
- `terminology.py` → terminology
- `audit_translation.py` → audit

表中标为“工作流”的设置由执行技能的代理或项目适配器消费，不宣称内置通用执行器。未选动作不自动启动；任务只完成部分阶段时如实报告完成范围。对共享技能传递已确认值及 context，不重复确认。

## 固定要求

- 场景和分支分组使用已确认上下文，不以固定行数代替。
- PC-98 固定使用 translation_draft / translation_final；旧列名在文本迁移中映射。
- 按选项真实记录已执行的翻译与校对阶段；跳过不等于完成，同一执行者不能伪装成独立校对。

旧命令行不传 --config 时保留原有参数语义。技能执行使用 --config 与 --confirmation；--show-options 只预览而不执行。显式 CLI 若与配置绑定值冲突会拒绝，先修改配置并确认变化。未绑定的输入／输出路径仍使用各工具 --help 中的参数。

项目索引的 `run_options` 可统一设置本表中的六项高层开关，优先于各技能的同名值；`show` 会标明 `project_overrides` 和实际 `execution_plan`。先确认这些开关，再确认当前动作需要的细项，避免在子模块重复询问。参见[六项开关](../../pc98-runtime/USAGE.md#六项首步运行开关)。
