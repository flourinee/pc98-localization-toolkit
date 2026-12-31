# translate-pc98-text 运行选项

通过 `--config` 读取默认配置，命令行显式参数优先覆盖同名配置项。默认模板见 [defaults.json](../config/defaults.json)，完整参数规范见 [options.json](../config/options.json)，跨模块开关见 [公共执行契约](../../pc98-runtime/USAGE.md)。

## 配置参数

| 配置键 | 默认值 | 类型或范围 | 说明 | 消费位置 |
|---|---|---|---|---|
| `translation_subagents` | `true` | boolean | 允许执行者按任务需要使用翻译或校对子代理；false 由主执行者工作，独立审校需配合本地模型初翻、外部审阅者或显式关闭。 | 翻译执行计划 / 共享翻译交接 / audit_translation.py |
| `skip_second_pass_and_review` | `false` | boolean | 仅在用户另行选择时跳过语义校对（保留旧键名）；一次翻译仍须完成全部四项质量要求并执行静态检查，不生成已审校声明。 | 翻译工作流 / audit_translation.py / 项目阶段选择 |
| `allow_runtime_checks` | `true` | boolean | 允许运行游戏、原驱动、原生消费者或模拟器进行动态验证；false 保留所有静态检查和既有证据，不启动动态检查。 | 动态验证工作流 / run_probe.py 启动条件 / 项目阶段选择 |
| `encoding` | `"shift_jis"` | string | 基础编码；应与文本模块及目标引擎一致。 | audit_translation.py → --encoding / 共享译文预算 |
| `font_map` | `null` | string \| null | 稳定字体映射文件。 | audit_translation.py → --map |
| `overrides` | `[]` | strings | 显式按数组顺序应用的译文覆盖层。 | 上下文、术语、审计及补译工具 → --overrides |
| `placeholder_regex` | `null` | string \| null | 项目占位符正则；null 复用通用机械审计默认表达式。 | 审计、补译导入及本地模型 → --placeholder-regex |
| `max_total_bytes` | `null` | 0..不限 | 有效译文总体编码预算；null 只不设置总体预算，其他检查仍执行。 | audit_translation.py → --max-total-bytes |
| `handoff_mode` | `"local"` | local / external-requested | local 保存可逆交接产物；external-requested 表示用户另行要求外部发送。 | 工作流 → localize-game-text-two-pass；本工具不发送消息 |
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
| `op_report` | `null` | string \| null | 当前最终编码数据的 OP 静态验收报告；缺失或过期时整体验收不通过。 | audit_translation.py → --op-report |
| `enable_project_vcs` | `false` | boolean | 为汉化工程启用 Git/SVN 版本管理；总控检测并复用或初始化仓库，工程文件更新只用版本库留存，不生成旧文件备份。 | project_manifest.py / project_vcs.py / 文件更新工作流与 text_manifest.py |
| `text_csv_layout` | `"full"` | full / minimal | minimal 保留 id、offset、一次译文、兼容的二次译文字段和最终文本五列；未做额外翻译时不新增二次字段值，身份/冲突指纹与采用决定在配套文件。 | text_manifest.py export/import / translation_gaps.py export / 交接说明 |
| `require_two_pass` | `false` | boolean | 仅在明确要求额外翻译时启用，默认一遍翻译加校对。 | 审校契约 / audit_translation.py / 项目工作流 |
| `require_independent_review` | `true` | boolean | 要求实际审阅者与翻译者不同；默认开启，跳过校对时不生效。 | 审校契约 / audit_translation.py / 项目工作流 |
| `require_full_read` | `false` | boolean | 要求当前全文及完整术语表的阅读记录；默认按任务需要组织上下文。 | 审校契约 / audit_translation.py / 项目工作流 |
| `allow_localized_adaptation` | `null` | boolean \| null | 翻译前询问开发者是否允许在准确反映原意的基础上重排文本／语序、增补俚语或短注释并相应调整控制符，允许原文与译文不逐条对应。null 表示尚未询问；true/false 为开发者明确选择。结构调整由项目适配器实现。 | 翻译前开发者契约 / 执行计划 / 共享交接 / 项目适配器构建 |

## 上下文文件 (`context`)

- `batch`  待回插的补译批次目录
- `reviewed_csv`  已校对的纯正文 CSV
- `structure`  正文结构映射 JSON

- `handoff_notes`：可选的本项目 UTF-8 补充交接说明；与 --handoff-notes 指向同一文件并绑定内容哈希。

现行流程为一遍翻译加独立质量校对，`require_independent_review=true`、`require_two_pass=false`、`skip_second_pass_and_review=false`。`require_two_pass` 仅在用户明确要求额外翻译时启用（同时启用 `polish` 阶段）；`require_full_read` 默认 `false`，按需核验全文与术语表阅读记录。显式开启上述审校要求与跳过校对互斥；仅设置跳过校对时，默认独立审校自动不生效。

## 工具参数绑定

- `restore_text_structure.py` 可用 `options.strict_anchors` 要求确认风险落点。`--anchors` 按文本 ID 和结构项序号指定。默认将提示写入 `restoration.json`。使用 `context.batch`、`context.reviewed_csv`、`context.structure`，显式传入同名 CLI 参数可覆盖路径。

- `prepare_context.py`：`--overrides` ← `overrides`
- `terminology.py`：`--overrides` ← `overrides`
- `audit_translation.py`：`--encoding` ← `encoding`, `--map` ← `font_map`, `--overrides` ← `overrides`, `--placeholder-regex` ← `placeholder_regex`, `--max-total-bytes` ← `max_total_bytes`, `--translation-subagents` ← `translation_subagents`, `--skip-second-pass-and-review` ← `skip_second_pass_and_review`, `--op-report` ← `op_report`, `--require-two-pass` ← `require_two_pass`, `--require-independent-review` ← `require_independent_review`, `--require-full-read` ← `require_full_read`
- `translation_gaps.py:scan`：`--overrides` ← `overrides`
- `translation_gaps.py:export`：`--overrides` ← `overrides`, `--include-suspects` ← `gap_include_suspects`, `--target-field` ← `gap_target_field`, `--project-name` ← `gap_project_name`, `--csv-layout` ← `text_csv_layout`；`--handoff-notes` ← `context.handoff_notes`
- `translation_gaps.py:import`：`--overrides` ← `overrides`, `--placeholder-regex` ← `placeholder_regex`
- `translation_gaps.py:review-context`：`--overrides` ← `overrides`
- `prepare_full_context.py`：`--overrides` ← `overrides`
- `local_model.py`：`--backend` ← `translation_backend`, `--base` ← `local_api_base`, `--model` ← `local_model`, `--api-key-env` ← `local_api_key_env`, `--target-language` ← `target_language`, `--temperature` ← `local_temperature`, `--max-tokens` ← `local_max_tokens`, `--timeout` ← `local_timeout_seconds`, `--retries` ← `local_retries`, `--batch-items` ← `local_batch_items`, `--max-input-chars` ← `local_max_input_chars`, `--max-response-bytes` ← `local_max_response_bytes`, `--json-mode` ← `local_json_mode`, `--placeholder-regex` ← `placeholder_regex`, `--allow-localized-adaptation` ← `allow_localized_adaptation`, `--context-mode` ← `local_context_mode`, `--window-before` ← `local_window_before`, `--window-after` ← `local_window_after`
- `csv_context.py` 支持 `--context-mode` ← `local_context_mode`, `--window-before` ← `local_window_before`, `--window-after` ← `local_window_after`

## 核心不变量

- 游戏原文全部提取并确认完整性前，翻译阶段保持 blocked（full-source-extraction-incomplete）。
- 翻译前按引擎语法分离正文与控制符，开始生成译文前向开发者确认 allow_localized_adaptation。
- PC-98 保留 translation_draft / translation_second / translation_final。一遍译文与校对采用文本分别存入 draft/final，second 仅保留历史或用户另行要求的额外翻译，不复制校对结果填充。
- 一次翻译完成全部四项质量要求，校对逐项验收语言差异处理、全文风格及严格退让门槛和顺序；有限退让单列，单列未决项及处理依据。
- 最终编码文本需通过术语、占位符、编码字节数与 OP 静态一致性检查。
- 模型候选写回时核对原文指纹和当前译文基线。

分片时用 [export --shards 和 merge](parallel-translation.md)。merge 与 import 共用 overrides 和 placeholder_regex。
