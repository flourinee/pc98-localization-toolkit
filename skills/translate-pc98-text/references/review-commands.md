# 综合翻译审计命令

```powershell
python scripts/prepare_context.py --manifest work/text-manifest.json --out work/context.json
python scripts/terminology.py --terminology work/terminology.json --manifest work/text-manifest.json --report work/terms-report.json
python scripts/audit_translation.py --manifest work/text-manifest.json --terminology work/terminology.json --ledger work/reviews.jsonl --map work/font-map.json --op-report work/op-audit.json --report work/translation-audit.json
```

可按需附加 `--overrides`、项目占位符正则 `--placeholder-regex` 与 `--max-total-bytes`。`audit_translation.py` 会统一汇总术语命中候选、占位符／标点／编码检查、审校账本覆盖率以及独立校对情况，并强制核对重建脚本的 [OP 静态校验报告](../../build-pc98-text-toolchain/references/op-static-audit.md)（`op_report=null` 视为缺少打包校验依据）。当用户显式开启跳过校对时，可不传 `--ledger`，报告会标记 `completion_scope=mechanical-only` 与 `review_complete=false`。

开启 `enable_project_vcs` 后，主清单、术语表与账本更新一律按[工程版本管理](../../build-pc98-release/references/project-version-control.md)提交到 Git 或 SVN，不留零散旧备份文件（五列 CSV 配套的身份指纹文件与审校快照属于正常校验数据，不是冗余备份）。
