# build-pc98-release 运行选项

通过 `--config` 读取默认配置，命令行显式参数优先覆盖同名配置项。默认模板见 [defaults.json](../config/defaults.json)，完整参数规范见 [options.json](../config/options.json)，跨模块开关见 [公共执行契约](../../pc98-runtime/USAGE.md)。

## 配置参数

| 配置键 | 默认值 | 类型或范围 | 说明 | 消费位置 |
|---|---|---|---|---|
| `font_deployment` | `"emulator"` | emulator / embedded | 字库部署方式：emulator 生成项目选择的模拟器字体；embedded 生成游戏自带点阵资源并由项目适配器接入加载/取字。 | 技能工作流 / pc98_options.py execution_plan / project_manifest.py 的 font_embedded 阶段 |
| `build_both_emulator_fonts` | `false` | boolean | 仅适用于 emulator。true 同时构建 NP2 与 DOSBox-X 字库，false 使用项目指定的单个目标。 | 字库工作流 / project_manifest.py 的 font_np2、font_dosbox_x 阶段 |
| `translation_subagents` | `true` | boolean | 允许执行者按任务需要使用翻译或校对子代理；false 由主执行者工作，独立审校需配合本地模型初翻、外部审阅者或显式关闭。 | 翻译执行计划 / 共享翻译交接 / audit_translation.py |
| `skip_second_pass_and_review` | `false` | boolean | 仅在用户另行选择时跳过语义校对（保留旧键名）；一次翻译仍须完成全部四项质量要求并执行静态检查，不生成已审校声明。 | 翻译工作流 / audit_translation.py / 项目阶段选择 |
| `allow_runtime_checks` | `true` | boolean | 允许运行游戏、原驱动、原生消费者或模拟器进行动态验证；false 保留所有静态检查和既有证据，不启动动态检查。 | 动态验证工作流 / run_probe.py 启动条件 / 项目阶段选择 |
| `build_music` | `false` | boolean | 本次是否构建音乐；关闭时不启动重建，既有音频的静态验收仍可执行。 | 音乐工作流 reconstruct 条件 / 项目 music_rebuild、audio_verify 阶段 |
| `extract_cg` | `false` | boolean | 本次是否提取 CG；关闭时不安排 CG 导出，已有图像仍可比较或按任务回插。 | 图像工作流 export 条件 / 项目 cg_extract、cg_verify 阶段 |
| `workflow` | `"localization"` | localization / music / images / font / disk | 生成项目依赖图的任务类型。 | project_manifest.py init → --workflow |
| `require_complete` | `false` | boolean | 最终发行时要求全部阶段完成。续做时可核对待完成清单。 | project_manifest.py verify → --require-complete |
| `allocation_unit` | `1` | 1..不限 | 分配单位字节数，须按真实磁盘或容器确认。 | audit_capacity.py → --allocation-unit |
| `capacity_bytes` | `null` | 0..不限 | 已测存储容量；null 不声称完成磁盘容量验证。 | audit_capacity.py → --capacity-bytes |
| `fixed_overhead` | `0` | 0..不限 | 文件系统或容器固定开销字节数。 | audit_capacity.py → --fixed-overhead |
| `max_growth` | `0` | 0..不限 | 允许的总增长字节数，默认不增长。 | audit_capacity.py → --max-growth |
| `delivery` | `"overlay"` | overlay / patch / disk-image / assets-only | 目标产物形式；具体构建和安装由项目实现。 | 工作流 → 项目构建器 |
| `font_sources` | `"wqy"` | wqy / profile / none | WQY 或多来源字体源码包；none 表示本任务不发行字体。 | package_gpl_release.py 与项目工作流 |
| `build_hdi_image` | `false` | boolean | 使用已确认的 HDI 模板及分区构建发行映像并执行静态验证。 | 项目 hdi_template / hdi_build / hdi_verify 阶段 |
| `translation_backend` | `"agent"` | agent / local-openai | 选择主执行者/子代理翻译，或本机 OpenAI 兼容模型生成候选。 | 翻译流程 / local_model.py |
| `target_language` | `"简体中文"` | string | 目标语言；忠实原意、术语和语气优先于自由改写。 | local_model.py → --target-language |
| `local_api_base` | `"http://127.0.0.1:1234/v1"` | string | OpenAI 兼容 API 基址。 | local_model.py → --base |
| `local_model` | `null` | string \| null | 明确指定服务提供的模型 ID；不自动选择或下载模型。 | local_model.py → --model |
| `local_api_key_env` | `null` | string \| null | 可选的本地 API 密钥环境变量名；配置不保存密钥正文。 | local_model.py → --api-key-env |
| `local_temperature` | `0.0` | 0..2 | 生成温度，默认确定性优先。 | local_model.py → --temperature |
| `local_max_tokens` | `4096` | 1..不限 | 单次输出上限；遇到截断拒绝结果，不回写。 | local_model.py → --max-tokens |
| `local_timeout_seconds` | `120` | 0.1..600 | 单次本地请求超时秒数。 | local_model.py → --timeout |
| `local_retries` | `1` | 0..3 | 连接或临时 HTTP 错误的额外重试次数；不切换端点/模型。 | local_model.py → --retries |
| `local_batch_items` | `16` | 1..不限 | 每次请求的最大目标数。场景和窗口模式保留语义组。 | local_model.py → --batch-items |
| `local_context_mode` | `"full"` | full / scene / window | 完整快照、同路径场景或滑动窗口。按窗口生成不能视为全文阅读。 | local_model.py / csv_context.py → --context-mode |
| `local_window_before` | `8` | 0..不限 | 窗口中每个目标前的同路径邻句数上限。完整语义组和分支证据单独保留。 | local_model.py / csv_context.py → --window-before |
| `local_window_after` | `8` | 0..不限 | 窗口中每个目标后的同路径邻句数上限。超预算会先减少可选邻句。 | local_model.py / csv_context.py → --window-after |
| `local_max_input_chars` | `120000` | 1..不限 | 单次请求系统提示和用户正文的字符预算，按序列化文本计数。 | local_model.py → --max-input-chars |
| `local_max_response_bytes` | `4194304` | 1..不限 | 单次 HTTP 响应字节上限。 | local_model.py → --max-response-bytes |
| `local_json_mode` | `true` | boolean | 请求服务返回 JSON 对象；即使关闭此请求参数，也严格检查返回结构。 | local_model.py → --json-mode |
| `gap_include_suspects` | `false` | boolean | 补译导出是否包含同原文/残留假名等疑似项；默认只导出缺少终稿的可编辑项。 | translation_gaps.py export → --include-suspects |
| `gap_target_field` | `"translation_final"` | translation_draft / translation_second / translation_final | 补译回写字段。构建使用终稿列，审校状态由账本记录。 | translation_gaps.py export → --target-field |
| `gap_project_name` | `null` | string \| null | 本项目补译交接说明中的项目名称；未提供时使用主清单文件名和指纹标识，不猜测游戏名。 | translation_gaps.py export → --project-name / HANDOFF.md |
| `enable_project_vcs` | `false` | boolean | 为汉化工程启用 Git/SVN 版本管理；总控检测并复用或初始化仓库，工程文件更新只用版本库留存，不生成旧文件备份。 | project_manifest.py / project_vcs.py / 文件更新工作流与 text_manifest.py |
| `evidence_policy` | `"strict"` | strict / trust-ai | 逐阶段核验证据，或仅保留原有必过检查。 | project_manifest.py init |
| `project_vcs_backend` | `"auto"` | auto / git / svn | auto 复用已有仓库或优先 Git；新建 SVN 需 svn 和 svnadmin，使用本地仓库。 | project_vcs.py / project_manifest.py init |
| `text_csv_layout` | `"full"` | full / minimal | minimal 保留 id、offset、一次译文、兼容的二次译文字段和最终文本五列；未做额外翻译时不新增二次字段值，身份/冲突指纹与采用决定在配套文件。 | text_manifest.py export/import / translation_gaps.py export / 交接说明 |
| `require_two_pass` | `false` | boolean | 仅在明确要求额外翻译时启用，默认一遍翻译加校对。 | 审校契约 / audit_translation.py / 项目工作流 |
| `require_independent_review` | `true` | boolean | 要求实际审阅者与翻译者不同；默认开启，跳过校对时不生效。 | 审校契约 / audit_translation.py / 项目工作流 |
| `require_full_read` | `false` | boolean | 要求当前全文及完整术语表的阅读记录；默认按任务需要组织上下文。 | 审校契约 / audit_translation.py / 项目工作流 |
| `allow_localized_adaptation` | `null` | boolean \| null | 翻译前询问开发者是否允许在准确反映原意的基础上重排文本／语序、增补俚语或短注释并相应调整控制符，允许原文与译文不逐条对应。null 表示尚未询问；true/false 为开发者明确选择。结构调整由项目适配器实现。 | 翻译前开发者契约 / 执行计划 / 共享交接 / 项目适配器构建 |

## 上下文文件 (`context`)


`hdi_template`、`deployment_profile` 由调用方通过配置解析结果或共享交接读取，记录路径和文件指纹，供项目适配器使用。

- `stages_file`：自定义阶段依赖图。
- `font_profile`：多来源字体源码与各自许可。
- `hdi_template`：目标 HDI 模板镜像，绑定本次确认的文件哈希；卷选择由磁盘模块配置确定。
- `deployment_profile`：项目字体部署规格：显示路径、资源/索引格式、加载与内存方案、适配器和验收产物；不提供通用引擎补丁。

## 工具参数绑定

- `project_manifest.py:init`：`--workflow` ← `workflow`；`--stages-file` ← `context.stages_file`
- `project_manifest.py:add-artifact`：无额外选项绑定
- `project_manifest.py:set-stage`：无额外选项绑定
- `project_manifest.py:verify`：`--require-complete` ← `require_complete`
- `project_manifest.py:migrate`：无额外选项绑定
- `audit_capacity.py`：`--allocation-unit` ← `allocation_unit`, `--capacity-bytes` ← `capacity_bytes`, `--fixed-overhead` ← `fixed_overhead`, `--max-growth` ← `max_growth`
- `package_gpl_release.py` 的 `verify` 和 `package` 共用 `context.font_profile`，可用 `--profile` 覆盖。
- `project_vcs.py:init`：`--enabled` ← `enable_project_vcs`, `--backend` ← `project_vcs_backend`
- `project_vcs.py:checkpoint`：`--backend` ← `project_vcs_backend`

## 核心不变量

- 游戏原文全部提取并确认完整性前，翻译阶段保持 blocked（full-source-extraction-incomplete）。
- 翻译前按引擎语法分离正文与控制符，构建时由项目适配器按映射合并并完成 OP 静态校验。
- 开始生成译文前向开发者确认 allow_localized_adaptation（null 表示待确认）。
- 上游产物变化自动使下游阶段标记为 stale；字体源码包保留许可证、哈希与确定性归档。

## 生产计划

`production.py` 和 `pc98-runtime/plan_tools.py` 都接受发布配置的 `context.production_plan` 作为默认 JSON 计划。可用 `--show-options --config FILE` 预览。显式 `--plan` 优先。
