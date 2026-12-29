# 分类日志与 Agent 查看方式

只需判断任务是否通过时，先看摘要。需要追查问题时再按记录 ID、文件、页和路线定位。原始报告是验收依据，摘要、比较结果和部分轨迹不能代签。

在工具链仓库根目录运行。安装后将 `skills/` 换成安装根目录。使用新的日志目录，避免在同一路径混合两次运行。命令输出路径与原始输入和日志目录分开。

```sh
python skills/build-pc98-text-toolchain/scripts/static_interpreter.py explore --spec examples/static-interpreter/op-spec.json --input examples/static-interpreter/SCENE.BIN --plan examples/production/routes.json --text-mode address --output work/routes.json --log-dir work/log-a
python skills/pc98-runtime/report_view.py --log-dir work/log-a
python skills/pc98-runtime/report_view.py --log-dir work/log-a --view issues --limit 5
python skills/pc98-runtime/report_view.py --log-dir work/log-a --view detail --channel events --route 0 --kind text
python skills/pc98-runtime/report_view.py --log-dir work/log-a --view detail --channel events --id SCENE.BIN:message:0
python skills/pc98-runtime/report_view.py --log-dir work/log-a --view full --report work/routes.json
```

已有报告无需重跑。使用 `--capture` 为文件生成分类日志，再与前一份比较。以下命令以相同数据演示零差异。

```sh
python skills/pc98-runtime/report_view.py --capture work/routes.json --log-dir work/log-b
python skills/pc98-runtime/report_view.py --log-dir work/log-b --view diff --previous work/log-a --channel events
```

| 文件 | 用途 |
|---|---|
| run.json | 运行状态、各类数量、前几项问题、原报告和各类日志摘要 |
| issues.jsonl | 报错、溢出、术语冲突、缺失审核证据及失效阶段 |
| events.jsonl | 执行事件与播放动作。可能含台词和变量，默认不要整份回显 |
| changes.jsonl | 位置表、目标影响和变更条目 |
| evidence.jsonl | 输入文件、来源角色与指纹 |
| review.jsonl | 逐条复核状态、录音窗口与待判候选 |

- `--view summary` 是查看器默认值。首次展示不超过五条问题。问题条数是日志项数，同一记录可能触发多个问题。没有问题条目也要检查 `ok`、`ready` 和命令退出码。
- `--view detail` 和 `--view diff` 通过 `--channel` 只读指定的 JSONL。可组合 `--id`、`--file`、`--kind`、`--page`、`--section`、`--route`。路线从 0 开始。页号取自报告，不推算游戏内部页码。diff 按条目内容和重复次数显示 added、removed。
- `--limit` 每页 1–500 条，默认 20 条。原样带回 `--cursor` 和筛选条件继续读取。切换报告、比较对象或条件后需重新开始。查看器会核验所选文件的指纹。
- `--view full` 明确读取原始报告并校验哈希。没有独立报告的操作会在日志目录保存 report.json。旧报告中没有提供的分类字段不会自动补齐。
- OP 和翻译审计、项目 verify、静态解释器的解码及运行、生产计划支持 `--log-dir`。只需短输出时加 `--summary`，项目 verify 此时要同时提供 `--report` 或 `--log-dir`。未指定新选项时沿用原 CLI 输出。参数错误与未能生成报告的失败仍由 stderr 和退出码报告。

日志仅写入项目指定位置。原句模式和详细日志可能包含私有文本。仅定位时使用地址或占位符。核听工作单单独交给人工，不向模型发送录音及核听笔记。
