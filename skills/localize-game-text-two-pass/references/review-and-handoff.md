# Review provenance, repeated sentences, and handoff

## Current effective text

Resolve precedence before auditing: immutable source -> master field -> explicit locked-slot override -> later accepted revision -> encoded release bytes. Record which layer supplies each value. Do not infer a missing translation from an empty CSV cell when an approved override supplies it, or import an older candidate over a newer accepted edit.

Use stable resource IDs as keys. CSV record numbers, physical file line numbers, spreadsheet row numbers, character offsets, byte offsets, and compressed bit offsets are different coordinates. Multiline cells change physical line numbers; spreadsheet edits can coerce IDs/raw hex into numbers. Export those fields as text, retain original byte fingerprints, and reject a changed identity instead of silently repairing it from a guess.

For [structure-separated translation](text-structure-roundtrip.md), retain raw source, plain source, the structure map, reviewed plain text, and restored final text as distinct representations. Review language before reinsertion; restore at saved plain-source code-point offsets clamped to the reviewed unit length and retain insertion order. Bind the final ledger to the restored text and reference the plain-text review and restoration report. A plain-text hash must never substitute for the restored-final hash.

## Review records

Record what was read and decided, not just that a checkpoint advanced:

- source and current effective-translation SHA-256;
- optional method status for passes actually performed, with drafts when retained;
- findings for faithful wording, character identity/voice, natural Chinese, source style, and terminology; keep naturalness/style details and tradeoff evidence in referenced review notes;
- context IDs, branch/consumer evidence, and uncertainty;
- proposed action, accepted action, current application state, and pending work.

Report unique rows and action counts separately. An item may have several issues, an accepted local correction, and an unresolved runtime question. A complete locator inventory is not a complete bilingual export. Rules, candidate scans, imported historical comments, actual rereading, and emulator execution have different coverage.

The current workflow is one translation followed by proofreading against all four requirements. Review corrections do not count as a second translation. Verify any proposed relaxation against the strict inability threshold and 4→3→2→1 order in [the quality contract](../SKILL.md#翻译质量与取舍优先级). Distinguish full compliance, an evidenced limited tradeoff, and unresolved work; a mechanically complete ledger does not erase a recorded quality limitation.

For restricted-content exclusions and their reassessment, use the separate [branch-level scope ledger](restricted-content-scope-review.md). Its source/context decisions do not satisfy bilingual review fields below. A supplied `out_of_scope` flag is not evidence that the exclusion was semantically justified; the ledger checker does not adjudicate scope.

Frozen checkpoints remain historical. On resume, compare fingerprints against the current master. Review a changed value again or mark the old evidence stale. Run live checks against the latest applicable layer; do not require an old checkpoint's live inputs to equal an intentionally newer master.

## Sentence-level reconciliation

When the user asks for individual sentences, whole-row equality does not satisfy the scope. Group variants by a proved scene/adaptation family; map each source span to its Chinese span using frozen character positions and full surrounding text.

Handle quotes, parentheses, cross-line clauses, merged Chinese sentences, repetitions inside one row, and unequal source/target sentence counts. Treat automatic splits and fuzzy matches as candidates. Apply reviewed, non-overlapping replacements to the frozen value (for example in descending offset order), then verify each final span and reread the affected scene. Preserve meaningful branch, speaker, referent, and knowledge-state differences; do not select a winner by majority vote.

## Reversible exchange and application

For PC-98 gap exports, use the batch's generated HANDOFF.md and optional project-notes.md alongside its CSV, full-context snapshot and terminology. The handoff identifies one project/source/batch and records its selected review settings; it does not establish extraction completeness, reading or approval. Preserve its bound documents and return only permitted CSV edits plus actual review evidence. The PC-98 commands and configuration are described in [project gap handoff](../../translate-pc98-text/references/project-gap-handoff.md).

Before translation, separate prose from controls using the project adapter. Keep control annotations read-only and retain a lossless structural map for building. Record the developer's adaptation choice; null or an absent answer is pending. When structural adaptation is selected, hand off the source-to-target mapping, target order, additions and control-change plan to that project's adapter. The fixed-ID exchange and checker below remain the unchanged-correspondence path.

Prepare an exchange with stable IDs, source/target fingerprints, the current value, allowed edit columns, approved terminology with scope, and visible control annotations. Keep a lossless representation of raw control characters separately. Displaying U+001F as `␟` or `<0x1F>` is an exchange convention, not engine text; decode it only through the documented adapter.

Validate exact requested IDs, one result per ID and source identity for plain responses; reject models that regenerate removed structure. After linguistic review and reinsertion, validate the restored target against the exact structural items, order and engine semantics before import. Do not require removed placeholders to appear in intentionally plain candidates. For a user-authorized external provider, preserve endpoint/model choice, use bounded retries, and never accept a truncated response. A refusal/deferred result stays pending; do not silently route it elsewhere. This skill does not authorize sending project text to a service.

Generate an application plan first. Recheck master fingerprints immediately before an atomic replacement, log prior/new values, and preserve recoverability through the project's selected version policy. For PC-98 projects with enable_project_vcs=true, checkpoint explicit files in Git/SVN before and after the update and create no old-file backups; outside that mode retain the project's existing recovery policy. Already-applied edits are no-ops. Conflicts, unknown statuses, and stale source/target values stop that import; unrelated accepted edits are not rolled back. Keep the master, a compact append-only audit, and one current progress record instead of making a full master copy per batch.

## Read-only ledger checker

`scripts/audit_review_ledger.py` checks a normalized current CSV and one selected current review per ID. It never resolves project override layers or writes translations. Produce the normalized CSV from the project's effective-value adapter first.

CSV defaults: `id,original_text,translation_final,scope`; `scope` may be omitted (all rows are editable). Valid scopes: `editable`, `structural`, `resource_key`, `empty`, `out_of_scope`. Non-editable rows require a `scope_reason`; nonempty source cannot have scope `empty`.

The ledger is a JSON array, an object containing `reviews`, or JSONL. Each record has:

```json
{
  "id": "SCENE:42",
  "source_sha256": "<SHA-256 of exact original_text encoded as UTF-8>",
  "translation_sha256": "<SHA-256 of exact effective translation encoded as UTF-8>",
  "coverage": "full",
  "first_pass_reviewed": true,
  "second_pass_reviewed": false,
  "accuracy": "pass",
  "terminology": "pass",
  "voice": "not_applicable",
  "voice_note": "System label; no character voice.",
  "context_refs": ["scene-4/menu-consumer"],
  "pending_actions": []
}
```

Coverage values: `full`, `limited`, `mechanical`, `unreviewed`. Findings: `pass`, `needs_work`, `pending`; terminology/voice additionally allow `not_applicable` with a corresponding explanation. Full coverage describes the current review scope, not perfect compliance, and has context references; it can still have unresolved findings. first_pass_reviewed and second_pass_reviewed are optional factual method records. In the single-translation workflow, proofreading the submitted translation can set first_pass_reviewed=true; leave second_pass_reviewed=false or absent. The legacy --require-two-pass option requires both and is used only for an explicitly requested extra translation. `pending_actions` contains unresolved action IDs or descriptions, including naturalness/style issues, and prevents a ready result even if findings are marked pass. Link per-requirement conclusions and evidenced tradeoffs through context_refs; do not invent new required ledger fields or treat the checker as a linguistic evaluator.

Hashes use exact Unicode field values with no whitespace, punctuation, newline, or normalization changes. Missing/duplicate IDs, unknown review IDs, malformed fields, and stale fingerprints are integrity errors. Missing reviews and legitimate limited/pending reviews are coverage gaps. Non-editable rows are reported separately, never counted as fully reviewed prose.

```powershell
python scripts/audit_review_ledger.py --csv effective-text.csv --ledger reviews.jsonl --report coverage.json
python scripts/audit_review_ledger.py --csv effective-text.csv --ledger reviews.jsonl --require-complete
```

The default exit status checks integrity; `--require-complete` also fails on coverage gaps. The report explicitly separates `integrity_ok` from `coverage_complete` and only lists IDs/statuses, not source or translation text. It verifies the consistency of supplied evidence, not whether a human/model actually read correctly. Parser, encoding, and runtime reports remain separate.

## CINEMA evidence behind this method

Optional project-local references: `work/translation-audit-20260905/report.md`, `work/translation-revision-20260907/final-audit-report.md`, `work/translation-import-20260908/README.md`, `work/human-review-export-20260908/README.md`, and `work/sentence-unification-20260913/README.md`. The historical corpus had 11,675 DAT/EXE/SIM rows; its coverage totals are revision-specific, not defaults for another project. No game text or private translation table is bundled with this skill.
