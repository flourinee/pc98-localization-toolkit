# 漏译检查、补译回写与本地模型

翻译前完成正文与控制分离，并向开发者询问 allow_localized_adaptation。配置默认 null，生成新译文前选择 true 或 false；直接本地模型调用可从批次继承明确选择，或用 --allow-localized-adaptation / --no-allow-localized-adaptation 记录实际回答。与批次既有选择冲突时重新导出。本地请求和 run.json 携带有效 translation_contract；该后端只生成固定 ID 的逐条正文候选，跨条目重排和控制修改交项目适配器。源控制语义只读提供，结构合并发生在构建阶段。

## 范围与判定

先满足[全游戏原文完整提取](../../build-pc98-text-toolchain/references/full-extraction-gate.md)这一固定条件。缺少、过期或不完整时，全部翻译、补译交接、模型请求和译文回写标记 blocked（full-source-extraction-incomplete）；即使导出批次有效、本地服务可用或只有少量缺项，也不能先处理。只读扫描可记录当前已知范围，但不得把“当前主清单无漏译”当成“全游戏原文已提取”。

主线是命令中明确传入的 pc98-text-manifest-v2 主清单，不从最新目录名推断。工具尊重 scope、locked 与按顺序提供的覆盖层；覆盖层控制的行不会被直接写进主清单。缺少有效终稿属于待处理项；只有初稿的行标为 draft-only。同原文或含假名仅是疑似项，姓名、引用、拟声词和批准术语可能需要保留，不能自动重写。

下列命令在技能目录执行；从仓库根运行时补 `skills/translate-pc98-text/` 前缀。配置化运行可追加 `--config` 提供默认参数。

```sh
python scripts/translation_gaps.py scan --manifest work/text-manifest.json
python scripts/translation_gaps.py export --manifest work/text-manifest.json --terminology work/terms.json --out-dir work/gaps
```

`scan` 的退出码 1 表示仍有缺少终稿的条目；疑似项单列。`export` 默认只导出可编辑的确定缺项，`--include-suspects` 才加入疑似项。锁定／覆盖层控制的缺项在报告中说明阻塞原因。

导出内容包括：

- batch.json：源、适配器、上下文、完整术语表、覆盖层及每行当前值的身份快照。
- translations.csv：只编辑 translation、decision、comment 三列；decision 为 pending/accept/skip，默认 pending。
- full-context.json：主清单全文、现有译文、完整术语表和控制／分支上下文，不只是漏译行。
- scan.json：全部缺项、疑似项和范围排除。
- HANDOFF.md：按当前项目和批次生成的交接说明，包含身份、范围、操作与回写要求。
- project-notes.md：仅在提供 --handoff-notes 时复制的项目补充说明。

项目名称使用 --project-name 或配置 gap_project_name；总控可以通过 translation_options.gap_project_name 统一传入。项目备注通过翻译配置的 context.handoff_notes 绑定。交接说明、扫描报告和备注均绑定批次指纹，修改要求时重新导出。完整示例见[单项目交接](project-gap-handoff.md)。

`--target-field` 默认选择 `translation_final`，也可选择 `translation_draft` 或 `translation_second`。保留全部 ID、源字段和基线。接受时目标列须包含有效译文，其他阶段仅校验确有修改的值。未处理行保持 `pending`，放弃的行标记为 `skip`。

## 回写主线

翻译并完成当前选择的校对流程后，把采用的行设为 accept：

```sh
python scripts/translation_gaps.py import --manifest work/text-manifest.json --batch work/gaps --csv work/gaps/translations.csv --terminology work/terms.json --check
python scripts/translation_gaps.py import --manifest work/text-manifest.json --batch work/gaps --csv work/gaps/translations.csv --terminology work/terms.json
```

导入验证全部返回 ID、固定列、源与术语版本、覆盖层顺序和当前待写行的基线，保留主线未选行的新修改。任何接受行冲突，整批不写；文件在准备写入期间变化也拒绝。占位符数量和字面控制／换行序列必须保留。重复应用已经成功的同一批次、同一结果保持幂等；主线之后又修改了该行则不能用旧结果覆盖。

正文校对后运行 `restore_text_structure.py`，使用恢复目录中的 CSV。主清单以原子替换写入，`translation_imports` 保存批次、行指纹和评论。回写后登记主清单新版本，重验受影响的审校、字库、编码和容量。

## 本地模型配置

项目索引的 translation_options 统一覆盖翻译和构建总控的同名设置；也可在两个技能的 options 中分别配置。默认 translation_backend=agent，保留原执行方式。选择 local-openai 时明确模型 ID，不自动安装、下载、挑选模型或切换到云端。

```json
"translation_options": {
  "translation_backend": "local-openai",
  "target_language": "简体中文",
  "local_api_base": "http://127.0.0.1:1234/v1",
  "local_model": "填写本地服务实际提供的模型 ID",
  "local_api_key_env": null,
  "local_temperature": 0.0,
  "local_max_tokens": 4096,
  "local_timeout_seconds": 120,
  "local_retries": 1,
  "local_batch_items": 16,
  "local_context_mode": "full",
  "local_window_before": 8,
  "local_window_after": 8,
  "local_max_input_chars": 120000,
  "local_max_response_bytes": 4194304,
  "local_json_mode": true,
  "gap_include_suspects": false,
  "gap_target_field": "translation_final"
}
```

LM Studio 常见基址为 `http://127.0.0.1:1234/v1`，Ollama 兼容接口可用 `http://127.0.0.1:11434/v1`，vLLM 或局域网／容器推理服务按实际监听地址填写。API 密钥从明确指定的环境变量读取，未配置时不发送 `Authorization`。`local_api_base` 是 API 基址，不包含 `/chat/completions` 后缀。

```sh
python scripts/local_model.py --batch work/gaps --csv work/gaps/translations.csv --out-dir work/local-draft --config work/options/project.json
```

默认 full 模式每次请求提供全文与当前译文的纯文本视图、完整术语表及场景／分支上下文，只限制本次目标 ID 数量，不截断正文或术语。需要按场景或 CSV 滑动窗口提供上下文时，查看[窗口读取、预算预检及缓存规则](csv-window.md)。调用前按 --placeholder-regex（默认复用既有规则）及可重复的 --structural-symbol 分离内联结构；先核对项目规则覆盖，普通标点保留。原始全文、独立控制记录与源身份仍在原批次，结构项另存 structures.json。默认模式下输入超过 local_max_input_chars 时停止，需选择能承载全文的模型／服务配置。该参数是字符门限，不是 tokenizer；服务端也必须配置足够上下文并关闭自动截断。服务拒绝、输出截断、ID 缺失／重复、占位符丢失或错误响应都会失败，不回写主线。

成功后发布 `translations.csv`、`structures.json`、`plain-review.json`，新候选保持 `pending`。纯结构条目由回插工具恢复。每批保存请求和响应哈希。用原命令重跑时，按目标组及生效依赖指纹识别可复用的已完成项。失败原因见 `run.json`。重复导出可替换同名派生文件，人工修改先保存在项目版本库或单独的工作目录。

Bearer 密钥通过指定环境变量读取。远端使用 HTTPS，明文 HTTP 携带密钥仅限 `127.0.0.1`、`::1` 和 `localhost`。网络中断、响应不完整或可重试的 HTTP 状态按 `local_retries` 重试。错误摘要截取响应前 512 字节。

translation_subagents 允许执行者按需安排子代理，false 由主执行者工作；独立校对仅由 require_independent_review 明确要求。模型候选沿用同一质量契约。allow_runtime_checks 控制游戏／模拟器验证，不控制已选择的本地翻译请求。

## 正文校对后恢复结构

按[结构分离与回插契约](../../localize-game-text-two-pass/references/text-structure-roundtrip.md)完成纯文本校对后执行：

```sh
python scripts/restore_text_structure.py --batch work/gaps --reviewed-csv work/local-draft/translations.csv --structure work/local-draft/structures.json --out-dir work/restored
```

脚本按[结构回插契约](../../localize-game-text-two-pass/references/text-structure-roundtrip.md)核对批次和源身份，输出恢复后的 CSV 和 `restoration.json`，保留逐条采用决定。将 `work/restored/translations.csv` 交给 `import --check`，再执行回写、OP、字库与编码验收。

纯文本修改后应重新核验对应校对结论并重新回插。最终审校账本绑定回插后的文本指纹，同时引用纯文本校对及结构恢复证据，不能把二者的哈希混用。主清单字段保留结构化最终文本，结构分离只存在于专门的翻译／校对视图。

## 全文阅读与校对证据

翻译与校对交付忠实、准确且上下文一致的文本，保留原文事实、关系、否定、数量、语气和歧义。执行者自主组织阅读与复核，覆盖交付行及受影响上下文。显式选择全文阅读时使用以下快照和方法记录。

普通任务准备全文快照：

```sh
python scripts/prepare_full_context.py --manifest work/text-manifest.json --terminology work/terms.json --out work/full-review-context.json
```

本地纯文本候选先结合 plain-review.json、最新候选 CSV 和完整术语进行语言校对。校对后回插结构，再对回插后的完整文本准备最终指纹快照：

```sh
python scripts/translation_gaps.py review-context --manifest work/text-manifest.json --batch work/gaps --csv work/restored/translations.csv --terminology work/terms.json --out work/candidate-review-context.json
```

快照包含未被导出的其他文本和全部术语，可用于跨场景理解及显式全文阅读。实际完成全文与术语阅读后，可在审校记录中加入：

```json
{
  "full_text_read": true,
  "terminology_read": true,
  "full_read_context": {"path": "candidate-review-context.json", "sha256": "实际文件 SHA-256"}
}
```

路径相对账本文件所在目录。保留原文／最终译文指纹、实际 translation_agent/review_agent、逐句结论和未解决事项。主执行者处理意见后若改动了候选，须重新核对并重绑最终文本；不靠复制这几个字段伪造阅读或校对。

audit_translation.py 的配置调用和直接调用均默认不要求全文阅读证明。require_full_read=true 时核验快照的源身份、术语和审校候选；其他情况下单独报告方法信息，质量覆盖按当前文本和结论计算。跳过审校时保持 mechanical-only。

## 五列交接与固定静态验收

项目索引 translation_options.text_csv_layout=minimal（默认 full）作用于文本视图与补译导出。minimal 仅含 id、offset、translation_draft、translation_second、translation_final；补译的 decision/comment 放在返回 CSV 同目录的 decisions.json。源信息和指纹保存在 batch.json，完整原文与术语仍随 full-context.json 提供。accept 才回写三个阶段，pending/skip 保留主线。本地模型一次生成须完成全部四项质量目标的候选，只写 gap_target_field 指定字段并保持 pending，由校对逐项验收；现行流程不新增 translation_second 值，校对修正进入最终采用文本。详见[完整导出与回导命令](../../build-pc98-text-toolchain/references/minimal-csv.md)。

启用 enable_project_vcs 后，所有工程文件更新前后提交到 Git／SVN，不生成旧文件备份。重建后还须提供 --op-report，检查最终编码不会被解释为 OP，且源控制符、参数、顺序与目标一致；缺少或过期时统一审计不通过。关闭动态检查、跳过校对和最小 CSV 都不关闭此要求。见[OP 验收](../../build-pc98-text-toolchain/references/op-static-audit.md)。
