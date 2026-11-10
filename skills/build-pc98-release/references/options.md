# build-pc98-release 运行选项

依据[公共执行契约](../../pc98-runtime/USAGE.md)，从任务、配置和默认值确定本次有效选项，开工先集中询问主要关键契约项，复用本会话已有确认；常规决策自主完成，只启用任务所需 actions。可复制配置见 [defaults.json](../config/defaults.json)，参数表见 [options.json](../config/options.json)。

## 分离出的参数和启用条件

| 配置键 | 默认值 | 类型或范围 | 作用与选择依据 | 消费位置 |
|---|---|---|---|---|
| `actions` | `["project", "capacity", "verify-sources", "package-sources", "build", "install-check", "restore-check"]` | project / capacity / verify-sources / package-sources / build / install-check / restore-check | 本次启用的操作；未选的操作不自动执行。选择表示任务范围，不扩大外部操作授权。 | 技能工作流与工具执行条件 |
| `font_deployment` | `"emulator"` | emulator / embedded | emulator 使用模拟器字体；embedded 使用游戏自带资源及项目加载／取字适配，与字库模块保持一致。 | 项目工作流 / project_manifest.py 的 font_embedded 阶段 |
| `build_both_emulator_fonts` | `false` | boolean | 仅用于 emulator；true 构建 NP2 和 DOSBox-X 两套外部字体，不能与 embedded 同时启用。 | 字库工作流 / project_manifest.py 的 font_np2、font_dosbox_x 阶段 |
| `translation_subagents` | `true` | boolean | 允许按需使用翻译或校对子代理；false 由主执行者完成。 | 翻译执行计划 / 共享翻译交接 / audit_translation.py |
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
| `build_hdi_image` | `false` | boolean | 是否构建 HDI 发行镜像；必须提供已确认的目标 HDI 模板与分区，静态验证始终执行。 | 项目 hdi_template / hdi_build / hdi_verify 阶段 |
| `translation_backend` | `"agent"` | agent / local-openai | 选择主执行者/子代理翻译，或本机 OpenAI 兼容模型生成候选。 | 翻译流程 / local_model.py |
| `target_language` | `"简体中文"` | string | 目标语言；忠实原意、术语和语气优先于自由改写。 | local_model.py → --target-language |
| `local_api_base` | `"http://127.0.0.1:1234/v1"` | string | 仅允许回环地址的 OpenAI 兼容 API 基址。 | local_model.py → --base |
| `local_model` | `null` | string | 明确指定服务提供的模型 ID；不自动选择或下载模型。 | local_model.py → --model |
| `local_api_key_env` | `null` | string | 可选的本地 API 密钥环境变量名；配置不保存密钥正文。 | local_model.py → --api-key-env |
| `local_temperature` | `0.0` | 0..2 | 生成温度，默认确定性优先。 | local_model.py → --temperature |
| `local_max_tokens` | `4096` | 1..不限 | 单次输出上限；遇到截断拒绝结果，不回写。 | local_model.py → --max-tokens |
| `local_timeout_seconds` | `120` | 0.1..600 | 单次本地请求超时秒数。 | local_model.py → --timeout |
| `local_retries` | `1` | 0..3 | 连接或临时 HTTP 错误的额外重试次数；不切换端点/模型。 | local_model.py → --retries |
| `local_batch_items` | `16` | 1..不限 | 每次生成的目标行数上限；每次仍提供全文和完整术语表。 | local_model.py → --batch-items |
| `local_max_input_chars` | `120000` | 1..不限 | 全文和术语输入字符上限；超过即停止，不截断；不是 token 估计。 | local_model.py → --max-input-chars |
| `local_max_response_bytes` | `4194304` | 1..不限 | 单次 HTTP 响应字节上限。 | local_model.py → --max-response-bytes |
| `local_json_mode` | `true` | boolean | 请求服务返回 JSON 对象；即使关闭此请求参数，也严格检查返回结构。 | local_model.py → --json-mode |
| `gap_include_suspects` | `false` | boolean | 补译导出是否包含同原文/残留假名等疑似项；默认只导出缺少终稿的可编辑项。 | translation_gaps.py export → --include-suspects |
| `gap_target_field` | `"translation_final"` | translation_draft / translation_second / translation_final | 补译回写字段；终稿列表示构建用文本，不代表已经校对。 | translation_gaps.py export → --target-field |
| `gap_project_name` | `null` | string，可为空值 | 当前项目的补译交接名称，通过 translation_options 与翻译模块共用。 | translation_gaps.py export → --project-name / HANDOFF.md |
| `enable_project_vcs` | `false` | boolean | 为汉化工程启用 Git/SVN 版本管理；总控检测并复用或初始化仓库，工程文件更新只用版本库留存，不生成旧文件备份。 | project_manifest.py / project_vcs.py / 文件更新工作流与 text_manifest.py |
| `project_vcs_backend` | `"auto"` | auto / git / svn | auto 复用已有仓库或优先 Git；新建 SVN 需 svn 和 svnadmin，使用本地仓库。 | project_vcs.py / project_manifest.py init |
| `text_csv_layout` | `"full"` | full / minimal | minimal 仅导出 id、offset、初翻、二次翻译、最终文本五列；身份/冲突指纹与补译采用决定保存在配套文件。 | text_manifest.py export/import / translation_gaps.py export / 交接说明 |

project_vcs_backend 只在 enable_project_vcs 启用时选择；初始化使用显式 --project-root，避免只管理 work 子目录。op_static_report 是汉化项目必需的产物角色，不是可关闭的检查选项。最小 CSV 布局经 translation_options 传给文本和翻译模块。

## 可选审校方法

`require_two_pass`、`require_independent_review`、`require_full_read` 均为 boolean，默认 false。分别要求实际两遍记录、不同审阅者、全文与术语阅读记录；与 `skip_second_pass_and_review=true` 互斥。项目 `translation_options` 可统一覆盖。完整质量审校不自动要求这些方法。

## 翻译前的本地化选择

| 配置键 | 默认值 | 类型 | 作用 |
|---|---|---|---|
| `allow_localized_adaptation` | `null` | boolean 或 null | 翻译前询问开发者；false 保持来源单元对应、呈现顺序和控制语义；true 允许准确反映原意的顺序／语序调整、俚语、短注释及相应控制调整，可不逐条对应 |

null 是尚未回答，不是自动采用 false。项目 translation_options 可以统一设置，已有适用回答直接复用。先分离正文与控制符，只翻译正文，构建时合并；实际多对多与控制改写由项目适配器负责，不会关闭现有通用 CSV 身份检查或静态验收。详细[调整契约](../../translate-pc98-text/references/translation-contract.md#localized-adaptation)。

## 项目参数

- `context.hdi_template`：目标 HDI 模板镜像，以内容哈希绑定确认；开启 build_hdi_image 后，构建前必须提供模板和磁盘模块的目标卷设置。

HDI 簇分配、容量策略和大小上限配置在磁盘模块：allocation_policy=resize-chain、capacity_policy=grow-hdi 启用按需扩容，max_image_bytes 约束完整输出大小。总控传递该模块的已确认配置并登记扩容报告，详见[HDI 动态容量](../../build-pc98-disk-toolchain/references/hdi-growth.md)。

- `context.stages_file`：自定义阶段依赖图。
- `context.font_profile`：多来源字体源码与各自许可。
- `context.deployment_profile`：与字库模块共用的资源、加载／取字接口、缓冲／内存和验收规格。确认绑定该 JSON 的哈希；其引用的最终程序、资源、码表和适配器仍须分别登记产物及来源依赖。

context 路径相对本技能配置文件解析，项目明确值优先于默认值。有效配置包含上下文指纹；选择使用确认记录时，参数或上下文变化后更新记录。

## 工具与启用动作

- `project_manifest.py:init` → project
- `project_manifest.py:add-artifact` → project
- `project_manifest.py:set-stage` → project
- `project_manifest.py:verify` → project
- `project_manifest.py:migrate` → project
- `audit_capacity.py` → capacity
- `package_gpl_release.py:verify` → verify-sources
- `package_gpl_release.py:package` → package-sources
- `project_vcs.py:init` → project
- `project_vcs.py:checkpoint` → project

表中标为“工作流”的设置由执行技能的代理或项目适配器消费，不宣称内置通用执行器。未选动作不自动启动；任务只完成部分阶段时如实报告完成范围。对共享技能传递已确认值及 context，不重复确认。

## 固定要求

- 最终编码文本必须通过 OP 解析与源控制符一致性检查；缺失、失败或过期的报告不算静态完成，运行／审校开关不豁免。
- 游戏原文全部提取且完整性证据有效前，所有翻译活动标记 blocked（full-source-extraction-incomplete）；任何运行开关均不豁免。
- 输入变化使相关下游证据失效；verify 保持只读。
- 最终产物保留适用的静态安装、重复应用、拒绝未知输入和恢复验收；被选项跳过的动态或语义检查明确列出，不标成已完成。
- 源码、各自许可、哈希和确定性打包不可关闭。
- --force 仅是显式 CLI 输出替换，不保存为长期默认。

本表翻译设置通过项目索引 `translation_options` 与 translate-pc98-text 共用；单独运行总控时将解析后的设置传给翻译模块。只在选择 local-openai 时确认本地服务和预算；本地生成沿用所选审校契约。执行者自主安排上下文阅读与复核，初翻与校对都要求忠实、可靠、准确。配置化汉化依赖图在字库前加入 translation_gaps 静态检查，回写后重登记主清单并刷新受影响下游证据。见[补译与本地模型](../../translate-pc98-text/references/gap-exchange-and-local-model.md)。

旧命令行不传 --config 时保留原有参数语义。技能执行使用 --config，可选提供 --confirmation；--show-options 只预览而不执行。显式 CLI 若与配置绑定值冲突会拒绝，先更新配置；使用选择快照时同步更新该记录。未绑定的输入／输出路径仍使用各工具 --help 中的参数。

项目索引的 `run_options` 可统一设置本表中的八项高层开关，优先于各技能的同名值；`show` 会标明 `project_overrides` 和实际 `execution_plan`。开工确认主要契约项后，复用已有选择并自主决定常规细项。参见[八项开关](../../pc98-runtime/USAGE.md#八项运行开关)。

启用 enable_project_vcs 时，沿用总控建立的工程 Git／SVN 仓库；更新工程文件前后提交明确文件，不创建旧文件备份。缺少版本库或提交失败时先解决，不伪称已留存历史。见[工程版本管理](../../build-pc98-release/references/project-version-control.md)。
