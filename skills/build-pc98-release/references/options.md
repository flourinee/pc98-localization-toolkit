# build-pc98-release 运行选项

首步按[公共配置说明](../../pc98-runtime/USAGE.md)汇总并确认本次有效选项。可复制的配置是 [defaults.json](../config/defaults.json)，机器可读参数表是 [options.json](../config/options.json)。只启用当前任务需要的 actions；已在会话中明确的值直接复用，只询问未确认或变化部分。

## 分离出的参数和启用条件

| 配置键 | 默认值 | 类型或范围 | 作用与选择依据 | 消费位置 |
|---|---|---|---|---|
| `actions` | `["project", "capacity", "verify-sources", "package-sources", "build", "install-check", "restore-check"]` | project / capacity / verify-sources / package-sources / build / install-check / restore-check | 本次启用的操作；未选的操作不自动执行。选择表示任务范围，不扩大外部操作授权。 | 技能工作流与工具执行条件 |
| `workflow` | `"localization"` | localization / music / images / font | 生成项目依赖图的任务类型。 | project_manifest.py init → --workflow |
| `require_complete` | `false` | boolean | 续做时可检查未完成清单；最终发行验收必须启用。 | project_manifest.py verify → --require-complete |
| `allocation_unit` | `1` | 1..不限 | 分配单位字节数，须按真实磁盘或容器确认。 | audit_capacity.py → --allocation-unit |
| `capacity_bytes` | `null` | 0..不限 | 已测存储容量；null 不声称完成磁盘容量验证。 | audit_capacity.py → --capacity-bytes |
| `fixed_overhead` | `0` | 0..不限 | 文件系统或容器固定开销字节数。 | audit_capacity.py → --fixed-overhead |
| `max_growth` | `0` | 0..不限 | 允许的总增长字节数，默认不增长。 | audit_capacity.py → --max-growth |
| `delivery` | `"overlay"` | overlay / patch / disk-image / assets-only | 目标产物形式；具体构建和安装由项目实现。 | 工作流 → 项目构建器 |
| `font_sources` | `"wqy"` | wqy / profile / none | WQY 或多来源字体源码包；none 表示本任务不发行字体。 | package_gpl_release.py 与项目工作流 |

## 项目参数

- `context.stages_file`：自定义阶段依赖图。
- `context.font_profile`：多来源字体源码与各自许可。

context 路径相对本技能配置文件解析，确认记录保存内容及哈希。项目明确值优先于表中的默认值；把实际 plan/profile 一起展示，不能只询问默认值。更改后更新确认记录；不把历史同名文件当作当前证据。

## 工具与启用动作

- `project_manifest.py:init` → project
- `project_manifest.py:add-artifact` → project
- `project_manifest.py:set-stage` → project
- `project_manifest.py:verify` → project
- `project_manifest.py:migrate` → project
- `audit_capacity.py` → capacity
- `package_gpl_release.py:verify` → verify-sources
- `package_gpl_release.py:package` → package-sources

表中标为“工作流”的设置由执行技能的代理或项目适配器消费，不宣称内置通用执行器。未选动作不自动启动；任务只完成部分阶段时如实报告完成范围。对共享技能传递已确认值及 context，不重复确认。

## 固定要求

- 输入变化使相关下游证据失效；verify 保持只读。
- 最终产物必须通过适用的安装、重复应用、拒绝未知输入和恢复验收。
- 源码、各自许可、哈希和确定性打包不可关闭。
- --force 仅是显式 CLI 输出替换，不保存为长期默认。

旧命令行不传 --config 时保留原有参数语义。技能执行使用 --config 与 --confirmation；--show-options 只预览而不执行。显式 CLI 若与配置绑定值冲突会拒绝，先修改配置并确认变化。未绑定的输入／输出路径仍使用各工具 --help 中的参数。
