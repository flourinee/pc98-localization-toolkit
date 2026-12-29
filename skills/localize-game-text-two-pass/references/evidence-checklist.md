# Evidence and handoff

Track mechanical checks, full bilingual reading, limited review, decisions, applied edits, and runtime verification separately. Identical submitted and accepted texts are valid after actual review; two populated columns do not prove two translations or any review occurred.

校对结果由项目已有的导入脚本按稳定 ID 单向写回唯一主表，记录修改前后值、理由及依据。下批工作表从主表重新导出。静态门禁、字库增量核对和人工分层审读的判据见[翻译与校对细则](two-pass-localization-rubric.md)。

Keep per-row findings for all four requirements and terminology, context/evidence IDs, raw/plain source hashes, reviewed plain-text and restored-final hashes, structure-map identity, tradeoff reasoning, and pending actions. Bind the existing final-text ledger only after restoration; retain plain-text review and restoration reports as linked evidence. Use referenced notes for naturalness/style findings; unresolved issues belong in pending_actions. Frozen reviews describe their recorded revision; only current matching evidence counts toward current coverage. For content outside the permitted review scope, retain locators and non-graphic findings without reconstructing restricted text or relabeling partial review as complete.

For repeated-text reconciliation, review ledgers, resumed imports, and external handoffs, read [references/review-and-handoff.md](review-and-handoff.md). It includes the input contract for `scripts/audit_review_ledger.py`, a read-only consistency/coverage checker.

Use `scripts/make_context_batches.py` to propose neighboring and branch-target context; confirm group and speaker bindings before relying on it. Use `scripts/audit_localization.py` for mechanical column, terminology-candidate, placeholder, punctuation, and byte checks. Supply the game's placeholder regex, including non-ASCII substitution markers and retained controls. Its `ok` is not a semantic approval or full-game completion certificate.

For PC-98, inherit `enable_project_vcs` and `text_csv_layout` from the calling skill. Use the [three-phase/five-column exchange contract](../../build-pc98-text-toolchain/references/minimal-csv.md), retaining full source and glossary context separately. When project VCS is enabled, checkpoint explicit changed files in Git/SVN instead of making backups. Literal C0/DEL and placeholder checks here are preliminary; the PC-98 unified audit also requires the [final-byte OP report](../../build-pc98-text-toolchain/references/op-static-audit.md). Omitted review/runtime work never waives that report. These PC-98 contracts do not replace other platforms' field mappings or parser checks.
