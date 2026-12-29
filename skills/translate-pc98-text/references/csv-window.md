# 读取现有 CSV 与生成场景候选

从 `translate-pc98-text` 目录运行下面的命令。读取视图与生成候选是两个独立步骤。两者都沿用已有的 CSV，保留原行 ID、偏移、决定与上下文，不向主清单写入译文。当前实现会读取整张 CSV 和适用的完整快照并在内存建索引。窗口只限制输出和模型请求的内容，不会减少首次文件读取量。

### 只读查看

```sh
python scripts/csv_context.py --batch work/gaps --csv work/gaps/translations.csv --id scene-1:quote --context-mode window --window-before 8 --window-after 8
python scripts/csv_context.py --manifest work/text-manifest.json --csv work/text.csv --id scene-1:quote --context-mode scene --out work/scene.json
python scripts/csv_context.py --csv work/context.csv --id scene-1:quote --context-mode window
```

将示例 ID 替换为当前表的目标 ID。可重复传 `--id`，局部选取时必须属于同一连续路径。无 `--config` 的查看命令默认使用 `window`。提供 `--config` 时继承其中解析出的 `local_context_mode`，其项目默认值为 `full`。只需局部内容时显式指定 `--context-mode window`。省略 `--out` 会打印所选记录，指定时生成新的 JSON 文件并只打印记录数和路径。

- 补译 CSV 使用 `--batch`，先验证 CSV 与批次身份，按完整快照的来源顺序取邻句。被跳过和已译好的相邻行仍可作证据，CSV 调序不改变窗口。五列补译 CSV 需要保留 `decisions.json`。
- 完整或五列主表视图使用 `--manifest`，按现行 CSV 导入规则只在内存中验证并读取，五列视图仍需身份侧车文件。
- 单独读取通用 CSV 时需要 `original_text` 与 `id`，或使用 `file` 加 `offset` 组成 `file:offset`。按 CSV 行序读取，保留 `context_before`、`context_after`、`branch_context`、`voice_notes` 和已有译校字段。使用 `page` 列的旧表按页分开。缺少来源绑定时输出 `binding=null`，仅供定位。
- 读取器不会执行控制码，也不向模型转发数据。所有查看结果的 `full_read_evidence` 均为 false。仅用窗口浏览不能证明读完了所有原文和术语。

### 生成策略

| `local_context_mode` | 本批带入的证据 |
|---|---|
| `full` | 默认。保持完整原文、译文投影、术语、控制及项目上下文，沿用旧请求序列化方式。 |
| `scene` | 同文件、场景及路径的连续记录，加已确认分支两端和匹配术语。超限时只能拆分目标批次，场景本身不裁剪。 |
| `window` | 在每个目标的同路径前后分别取 `local_window_before` 和 `local_window_after` 条，默认各 8 条，可设为 0。重叠区域只保留一次。 |

`scene` 和 `window` 需要显式选择。两种模式都不凭文件相邻关系认定分支。按 `scene`、`file`、已知 `branch_id` 和关联边分界，`semantic_group` 标记的连续语义组保持完整。项目可将这些标记与 `addressee` 放在记录或 metadata 中。一个语义组横跨路径或单组目标数超过 `local_batch_items` 时须检查规格或提高批量上限。

`context_rows` 是已选的邻近话轮。已确认跳转或调用的直接关联证据单列为 `linked_rows`，不能当作相邻台词。未确认边只展示其原始关联说明。输入保留当前角色与交谈对象、已知的 `character_bible` 对应项、命中的术语及例外、相邻控制语义、已提供的其他项目约束。发生人物身份、先行词或分支冲突时，人工扩展到完整场景或全文再复核；出现未知角色不会自动猜测。

### 预算预检

```sh
python scripts/local_model.py --batch work/gaps --csv work/gaps/translations.csv --out-dir work/local-draft --config work/options/project.json --context-mode window --window-before 8 --window-after 8 --preflight
```

将 `translation_backend` 设为 `local-openai` 并确认本次本地化调整选择后执行。此命令不读取认证密钥，不请求服务，不生成目标目录。返回批次数、总输入字符、单批峰值和最小剩余额度。预算为系统提示和序列化用户消息的 Unicode 字符数，不能替代服务端 tokenizer 的输入输出预算。移除 `--preflight` 才会生成候选，需提供明确的模型 ID。

实际生成也会先检查所有批次。一旦超限，`full` 直接停止。`window` 先对半减少可选邻句，再按完整语义组拆分目标；关联证据、必需术语和组内记录均保留。仍放不下时报告首个相关 ID、字符上限和各部分大小。预检全部通过后才逐批组装实际请求，避免多个请求体同时驻留。

### 恢复与复核

每个有效结果对应同槽号的 `request-NNNN.json`、`response-NNNN.json` 和 `cache-NNNN.json`。槽号用于定位文件。缓存会重新核对有序目标 ID、项目目录、脚本适配器、服务地址、模型、生成参数、结构规则、上下文策略、请求内容和响应摘要。旧版回执仅在全文模式、默认结构规则、相同端点和批次下使用，并检查已保存请求与响应。调序后按内容恢复，损坏或相关语境改变的项目重新请求。若服务更换模型权重却保留相同 ID，请改用新输出目录。

`run.json` 的每个已完成项记录输入字符、预算余量、复用标志和上下文范围。局部策略还保留关联记录、未确认边和发言人缺口。进程中断后可用同一配置续跑，已通过验证的槽位可以独立复用。全量原文快照和最终审校契约保持不变，所有新候选依然为 `pending`。不得用缓存命中、窗口浏览或生成日志替代审校批准。

自动化验收使用六类各 20 组自建文本和本地模拟响应，验证 ID、结构、分支隔离、请求预算和重试。该测试不评价模型真实翻译质量。
