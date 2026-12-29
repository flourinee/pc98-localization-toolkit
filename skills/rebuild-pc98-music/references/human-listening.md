# 人工核听与断点续跑

**默认由人核听。** Agent 负责按 ID 检查来源、索引、录音顺序和预算，生成本地工作单，汇总人工已经提交的结果。不要调用模型试听、自动播放、上传音频、猜测听验结果或代填人工签名。无人核听时保留待办。项目不需要配音时无需启动队列。工具只打开本机文件，校验 WAV 和计算指纹，不提供模型或音频发送接口。

## 准备

以下命令从技能目录执行。计划路径相对计划文件。沿用 production.py voices 的 lines、clips、root 及 bindings 行结构。proposals 中每项另有唯一 id；不需要提前填入批准证据。

```json
{
  "edition": "script-revision-1",
  "lines": "lines.json",
  "clips": "clips.json",
  "root": "audio",
  "proposals": "proposals.json",
  "limits": {"clips": 12, "bytes": 5242880, "session_bytes": 33554432}
}
```

- lines 每行有字符串 id、speaker、scene、text。保留分支及发言对象等项目字段以便在变更时识别。
- clips 每行有字符串 id、speaker、scene、text、相对 file 和 WAV 文件的 sha256。
- proposals 每行包含 id、line、page、start、stop、clips（一或两个有序片号）和 whole 布尔值。窗口区间为左闭右开。
- limits 可省略。默认采用每次 12 段、5 MiB、每会话 32 MiB 的本地分批设置，按完整组合预留。它们只控制本工具的工作单大小。实际文件量与 PCM 量取较大值，不代表宿主上下文上限。

## 生成工作单

```sh
python scripts/voice_review.py init --plan review.json --ledger ledger.json
python scripts/voice_review.py claim --plan review.json --ledger ledger.json --session review-01 --out order.json
python scripts/voice_review.py status --plan review.json --ledger ledger.json
```

单次仅保留一份有效工作单。工作单提供相对路径和片号顺序，交给核听者在本地播放器逐段核对。若工作单丢失，同一 session 指向一个新的输出文件可重新取得，预算不重复扣除。需要放弃时使用 `abandon --batch 批号`，已预留的字节不退回。

## 人工登记和导出

由核听者提供以下格式的决定，ID 与领取的项目完全一致。示例只表示填写方式。

```json
{
  "reviewer_type": "human",
  "reviewer": "核听者标识",
  "batch": "工作单中的批号",
  "decisions": [
    {"id": "候选ID", "decision": "uncertain", "listened": false, "note": "待核对实际发言者"}
  ]
}
```

```sh
python scripts/voice_review.py record --plan review.json --ledger ledger.json --human-decisions decisions.json
python scripts/voice_review.py export --plan review.json --ledger ledger.json --out bindings.json
```

每项决定为 approve、reject 或 uncertain。批准必须有本次实际听验，或明确声明复用同一有序 PCM 的先前记录（listened 为 false 且 reuse 为工作单中对应的 audio_key）。后者仍须人工重新确认本场语境。声明字段记录责任归属，无法证明人确实听过。状态统计按结论分类，pending 包含所有尚未提交决定的项，active 表示已领取未提交的批号。可用 `reopen --id 候选ID` 重新排队。

同一批决定可重复提交，冲突内容拒绝覆盖。源变化时新建台账，使用 `init --previous 旧台账` 复用仍有效的证据；先完成或放弃旧工作单。录音指纹、场景、发言人、版本或顺序改变后必须重新判断相关项。导出前复核录音、角色、场景和窗口冲突。只导出通过的项目，作为 voices 的 bindings 输入，后续仍需播放回归。
