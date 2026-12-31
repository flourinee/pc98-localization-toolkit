# 多人同时翻译，最后一次写回

先确认全游戏提取已完成、术语表和改写权限已确定。用同一份项目配置。分片工具只分配文件，不启动或授权子代理。下面的命令从工具链仓库根目录运行。

## 1. 分工

```powershell
$tool = 'skills/translate-pc98-text/scripts/translation_gaps.py'
$common = @('--manifest','work/text.json','--terminology','work/terms.json','--config','work/options/project.json')
python $tool export @common --out-dir work/team --shards 2 --owner Lin --owner Yu
```

同一文件里的同一场景会交给一个人。没有场景名时按文件分。每次把下一个场景交给当前行数最少的人，所以长场景不会在中间拆开。只想按场景分包，把 `--shards 2` 换成 `--by-scene`。场景数少于要求的份数时只出有内容的分片。可以省略所有 `--owner`，使用生成的译者编号。

选一个新输出目录。协调员保管根目录的 batch.json 和 full-context.json，后者包含全剧本、术语和控制信息。所有人共用这一份，合并时会检查是否改动。给译者的写入权限只需覆盖自己的目录。工具按记录核对分工，实际访问权限由项目管理。

## 2. 翻译和校对

- 打开自己的 `shard-001/assignment.json` 核对负责人和 ID。需要其他场景时用下方命令。其他人的台词只供参考。
- 在 translations.csv 填好候选译文。完整表只改 translation、decision、comment，写回列由导出时的 `--target-field` 决定。需要同时交初稿与终稿时，导出加 `--csv-layout minimal`，用五列表填写各阶段真实译文，再在 decisions.json 做决定。
- 回插控制符之后再填 accept。pending 和 skip 保留主线原值。纯文本候选不能直接导入。
- 每片在自己的目录提供 reviews.jsonl，每个 accept 条目一行，沿用[现有审校记录格式](translation-contract.md)。translation_agent 与负责人一致。默认为另一位审校者签名，只有明确允许自校时才可用同一人。要求全文阅读时先用该片目录和 CSV 运行 review-context，记录快照位置和哈希。相对路径从账本目录算起。
- 如果配置明确跳过校对，不需要交账本。结果会标为未审校。变更审校要求时重新导出。

```powershell
python skills/translate-pc98-text/scripts/csv_context.py --batch work/team/shard-001 --csv work/team/shard-001/translations.csv --id 目标ID --context-mode window
```

## 3. 协调员汇总

```powershell
python $tool merge @common --batch work/team --check
python $tool merge @common --batch work/team --ledger-out work/team-reviews.jsonl
```

若使用覆盖层，导出和合并都要按同一顺序传入。检查会比对所有分片的分工和 ID，按合并后的全文检查已译条目是否符合批准译名、作用域和例外，并核对本批采用文本的审校记录。发生冲突时先处理报告中的 ID，再重新检查。任意一片报错，主清单保持原样。

`--check` 只读。实际合并再次检查输入，主清单只写一次。没有审校记录时省略 `--ledger-out`。汇总文件只覆盖本次采用的条目，不能替代其他条目的既有账本。交付前仍要按最终主清单查漏、复核全部审校记录并完成字节验收。
