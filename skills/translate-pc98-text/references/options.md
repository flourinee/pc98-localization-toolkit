# translate-pc98-text 运行选项

依据[公共执行契约](../../pc98-runtime/USAGE.md)，从任务、配置和默认值确定本次有效选项，开工先集中询问主要关键契约项，复用本会话已有确认；常规决策自主完成，只启用任务所需 actions。可复制配置见 [defaults.json](../config/defaults.json)，参数表见 [options.json](../config/options.json)。

## 分离出的参数和启用条件

| 配置键 | 默认值 | 类型或范围 | 作用与选择依据 | 消费位置 |
|---|---|---|---|---|
| `actions` | `["context", "terminology", "draft", "polish", "review", "audit", "handoff", "scan-gaps", "export-gaps", "import-gaps"]` | context / terminology / draft / polish / review / audit / handoff / scan-gaps / export-gaps / import-gaps | 本次启用的操作；未选的操作不自动执行。选择表示任务范围，不扩大外部操作授权。 | 技能工作流与工具执行条件 |
| `translation_subagents` | `true` | boolean | 允许按需使用翻译或校对子代理；false 由主执行者完成。 | 翻译执行计划 / 共享翻译交接 / audit_translation.py |
| `skip_second_pass_and_review` | `false` | boolean | 跳过二次翻译、润色及语义校对，仍执行术语、占位符、编码和容量等静态检查；不生成已审校声明。 | 翻译工作流 / audit_translation.py / 项目阶段选择 |
| `allow_runtime_checks` | `true` | boolean | 允许运行游戏、原驱动、原生消费者或模拟器进行动态验证；false 保留所有静态检查和既有证据，不启动动态检查。 | 动态验证工作流 / run_probe.py 启动条件 / check-action runtime-check / 项目阶段选择 |
| `encoding` | `"shift_jis"` | string | 基础编码；应与文本模块及目标引擎一致。 | audit_translation.py → --encoding / 共享译文预算 |
| `font_map` | `null` | string | 稳定字体映射文件。 | audit_translation.py → --map |
| `overrides` | `[]` | strings | 显式按数组顺序应用的译文覆盖层。 | 上下文、术语、审计及补译工具 → --overrides |
| `placeholder_regex` | `null` | string | 项目占位符正则；null 复用通用机械审计默认表达式。 | 审计、补译导入及本地模型 → --placeholder-regex |
| `max_total_bytes` | `null` | 0..不限 | 有效译文总体编码预算；null 只不设置总体预算，其他检查仍执行。 | audit_translation.py → --max-total-bytes |
| `handoff_mode` | `"local"` | local / external-requested | local 保存可逆交接产物；external-requested 表示用户另行要求外部发送。 | 工作流 → localize-game-text-two-pass；本工具不发送消息 |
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
| `gap_project_name` | `null` | string，可为空值 | 当前项目的交接名称；未提供时用主清单文件名与指纹标识，不猜测游戏名。 | translation_gaps.py export → --project-name / HANDOFF.md |
| `op_report` | `null` | string，可为空值 | 当前最终编码数据的 OP 静态验收报告；缺失或过期时整体验收不通过。 | audit_translation.py → --op-report |
| `enable_project_vcs` | `false` | boolean | 为汉化工程启用 Git/SVN 版本管理；总控检测并复用或初始化仓库，工程文件更新只用版本库留存，不生成旧文件备份。 | project_manifest.py / project_vcs.py / 文件更新工作流与 text_manifest.py |
| `text_csv_layout` | `"full"` | full / minimal | minimal 仅导出 id、offset、初翻、二次翻译、最终文本五列；身份/冲突指纹与补译采用决定保存在配套文件。 | text_manifest.py export/import / translation_gaps.py export / 交接说明 |

op_report 的 null 表示尚未提供报告，不是关闭检查。统一审计必须绑定当前最终消费者流的[OP 静态证据](../../build-pc98-text-toolchain/references/op-static-audit.md)才能报告通过。text_csv_layout 同时作用于主清单及补译导出，见[五列 CSV](../../build-pc98-text-toolchain/references/minimal-csv.md)。

## 可选审校方法

`require_two_pass`、`require_independent_review`、`require_full_read` 均为 boolean，默认 false。分别要求实际两遍记录、不同审阅者、全文与术语阅读记录；与 `skip_second_pass_and_review=true` 互斥。项目 `translation_options` 可统一覆盖。完整质量审校不自动要求这些方法。

## 翻译前的本地化选择

| 配置键 | 默认值 | 类型 | 作用 |
|---|---|---|---|
| `allow_localized_adaptation` | `null` | boolean 或 null | 翻译前询问开发者；false 保持来源单元对应、呈现顺序和控制语义；true 允许准确反映原意的顺序／语序调整、俚语、短注释及相应控制调整，可不逐条对应 |

null 是尚未回答，不是自动采用 false。项目 translation_options 可以统一设置，已有适用回答直接复用。先分离正文与控制符，只翻译正文，构建时合并；实际多对多与控制改写由项目适配器负责，不会关闭现有通用 CSV 身份检查或静态验收。详细[调整契约](../../translate-pc98-text/references/translation-contract.md#localized-adaptation)。

## 项目参数

可选 context.handoff_notes 绑定本项目的 UTF-8 补充交接说明，必须与 export 的 --handoff-notes 指向同一文件；导出复制为 project-notes.md。输入主清单和输出路径仍由具体命令指定。HANDOFF.md 自动随补译包生成，不增加开关；见[单项目交接](project-gap-handoff.md)。

context 路径相对本技能配置文件解析，项目明确值优先于默认值。有效配置包含上下文指纹；选择使用确认记录时，参数或上下文变化后更新记录。

## 工具与启用动作

- `prepare_context.py` → context
- `prepare_full_context.py` → context
- `translation_gaps.py:review-context` → context
- `terminology.py` → terminology
- `audit_translation.py` → audit
- `translation_gaps.py:scan` → scan-gaps
- `translation_gaps.py:export` → export-gaps
- `translation_gaps.py:import` → import-gaps
- `local_model.py` → draft，且 translation_backend 必须为 local-openai

表中标为“工作流”的设置由执行技能的代理或项目适配器消费，不宣称内置通用执行器。未选动作不自动启动；任务只完成部分阶段时如实报告完成范围。对共享技能传递已确认值及 context，不重复确认。

## 固定要求

- 最终编码文本必须通过 OP 解析与源控制符一致性检查；缺失、失败或过期的报告不算静态完成，运行／审校开关不豁免。
- 游戏原文全部提取且完整性证据有效前，所有翻译活动标记 blocked（full-source-extraction-incomplete）；任何运行开关均不豁免。
- 场景和分支分组使用已确认上下文，不以固定行数代替。
- PC-98 使用 translation_draft / translation_second / translation_final；旧项目二次译文可为空，旧列名显式映射。
- 按选项真实记录已执行的翻译与校对阶段；跳过不等于完成，同一执行者不能伪装成独立校对。
- 初翻与校对都必须忠实、可靠、准确；按交付范围结合适当上下文复核，不擅自增删事实或消除歧义。
- 本地模型仅产出待处理候选；回写保持源／当前译文身份，导入不伪造全文阅读或审校证据。

`translation_backend=agent` 不需要本地服务参数；选择 local-openai 时才确认模型、地址、密钥环境变量及预算。项目索引的 `translation_options` 统一覆盖本技能和发行总控的同名值，与布尔 `run_options` 分开。命令、补译字段约束与全文审校记录见[详细用法](gap-exchange-and-local-model.md)。

旧命令行不传 --config 时保留原有参数语义。技能执行使用 --config，可选提供 --confirmation；--show-options 只预览而不执行。显式 CLI 若与配置绑定值冲突会拒绝，先更新配置；使用选择快照时同步更新该记录。未绑定的输入／输出路径仍使用各工具 --help 中的参数。

项目索引的 `run_options` 可统一设置本表中的八项高层开关，优先于各技能的同名值；`show` 会标明 `project_overrides` 和实际 `execution_plan`。开工确认主要契约项后，复用已有选择并自主决定常规细项。参见[八项开关](../../pc98-runtime/USAGE.md#八项运行开关)。

启用 enable_project_vcs 时，沿用总控建立的工程 Git／SVN 仓库；更新工程文件前后提交明确文件，不创建旧文件备份。缺少版本库或提交失败时先解决，不伪称已留存历史。见[工程版本管理](../../build-pc98-release/references/project-version-control.md)。
