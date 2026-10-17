# build-pc98-release 运行选项

首步按[公共配置说明](../../pc98-runtime/USAGE.md)汇总并确认本次有效选项。可复制的配置是 [defaults.json](../config/defaults.json)，机器可读参数表是 [options.json](../config/options.json)。只启用当前任务需要的 actions；已在会话中明确的值直接复用，只询问未确认或变化部分。

## 分离出的参数和启用条件

| 配置键 | 默认值 | 类型或范围 | 作用与选择依据 | 消费位置 |
|---|---|---|---|---|
| `actions` | `["project", "capacity", "verify-sources", "package-sources", "build", "install-check", "restore-check"]` | project / capacity / verify-sources / package-sources / build / install-check / restore-check | 本次启用的操作；未选的操作不自动执行。选择表示任务范围，不扩大外部操作授权。 | 技能工作流与工具执行条件 |
| `build_hdi_image` | `false` | boolean | 是否额外构建 HDI 发行镜像，必须提供目标模板及已确认卷。 | hdi_template / hdi_build / hdi_verify |
| `build_both_emulator_fonts` | `false` | boolean | 同时构建 NP2 与 DOSBox-X 字库；false 仅保留项目原定目标，不猜测其格式。 | 字库工作流 / project_manifest.py 的 font_np2、font_dosbox_x 阶段 |
| `translation_subagents` | `true` | boolean | 同时控制初翻和校对子代理；false 全部由主执行者完成，不自动调用翻译或校对子代理。 | 翻译执行计划 / 共享翻译交接 / audit_translation.py |
| `skip_second_pass_and_review` | `false` | boolean | 跳过二次翻译、润色及语义校对，仍执行术语、占位符、编码和容量等静态检查；不生成已审校声明。 | 翻译工作流 / audit_translation.py / 项目阶段选择 |
| `allow_runtime_checks` | `true` | boolean | 允许运行游戏、原驱动、原生消费者或模拟器进行动态验证；false 保留所有静态检查和既有证据，不启动动态检查。 | 动态验证工作流 / run_probe.py 启动条件 / check-action runtime-check / 项目阶段选择 |
| `build_music` | `false` | boolean | 本次是否构建音乐；关闭时不启动重建，既有音频的静态验收仍可执行。 | 音乐工作流 reconstruct 条件 / 项目 music_rebuild、audio_verify 阶段 |
| `extract_cg` | `false` | boolean | 本次是否提取 CG；关闭时不安排 CG 导出，已有图像仍可比较或按任务回插。 | 图像工作流 export 条件 / 项目 cg_extract、cg_verify 阶段 |
| `workflow` | `"localization"` | localization / music / images / font / disk | 生成项目依赖图的任务类型。 | project_manifest.py init → --workflow |
| `require_complete` | `false` | boolean | 续做时可检查未完成清单；最终发行验收必须启用。 | project_manifest.py verify → --require-complete |
| `allocation_unit` | `1` | 1..不限 | 分配单位字节数，须按真实磁盘或容器确认。 | audit_capacity.py → --allocation-unit |
| `capacity_bytes` | `null` | 0..不限 | 已测存储容量；null 不声称完成磁盘容量验证。 | audit_capacity.py → --capacity-bytes |
| `fixed_overhead` | `0` | 0..不限 | 文件系统或容器固定开销字节数。 | audit_capacity.py → --fixed-overhead |
| `max_growth` | `0` | 0..不限 | 允许的总增长字节数，默认不增长。 | audit_capacity.py → --max-growth |
| `delivery` | `"overlay"` | overlay / patch / disk-image / assets-only | 目标产物形式；具体构建和安装由项目实现。 | 工作流 → 项目构建器 |
| `font_sources` | `"wqy"` | wqy / profile / none | WQY 或多来源字体源码包；none 表示本任务不发行字体。 | package_gpl_release.py 与项目工作流 |

## 项目参数

- `context.hdi_template`：目标 HDI 模板镜像，以内容哈希绑定确认；开启 build_hdi_image 后，构建前必须提供模板和磁盘模块的目标卷设置。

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
- 最终产物保留适用的静态安装、重复应用、拒绝未知输入和恢复验收；被选项跳过的动态或语义检查明确列出，不标成已完成。
- 源码、各自许可、哈希和确定性打包不可关闭。
- --force 仅是显式 CLI 输出替换，不保存为长期默认。

旧命令行不传 --config 时保留原有参数语义。技能执行使用 --config 与 --confirmation；--show-options 只预览而不执行。显式 CLI 若与配置绑定值冲突会拒绝，先修改配置并确认变化。未绑定的输入／输出路径仍使用各工具 --help 中的参数。

项目索引的 `run_options` 可统一设置本表中的七项高层开关，优先于各技能的同名值；`show` 会标明 `project_overrides` 和实际 `execution_plan`。先确认这些开关，再确认当前动作需要的细项，避免在子模块重复询问。参见[七项开关](../../pc98-runtime/USAGE.md#七项首步运行开关)。
