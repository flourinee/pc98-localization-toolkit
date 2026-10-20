#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Find missing translations, export a bound CSV, and merge accepted rows into the master."""
import argparse
from collections import Counter
import copy
import csv
import json
from pathlib import Path
import re
import sys
import tempfile

from translation_context import tm, source_projection, make_context, validate_context
import gap_handoff
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc98-runtime"))
from pc98_options import configured_args, read_json
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "localize-game-text-two-pass/scripts"))
from audit_localization import DEFAULT_PLACEHOLDERS

FORMAT = "pc98-translation-gap-batch-v1"
FIXED = ("id", "file", "scene", "speaker", "reason", "original_text", "current_draft", "current_final",
         "source_fingerprint", "baseline_fingerprint")
FIELDS = (*FIXED, "translation", "decision", "comment")
KANA = re.compile(r"[\u3041-\u3096\u30a1-\u30fa\uff66-\uff9d]")


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def layers(overrides):
    return [{"sha256": tm.digest(Path(p).read_bytes())} for p in overrides]


def scan(data, overrides=()):
    effective = {r["id"]: r for r in tm.effective_records(data, overrides)}
    missing, suspects, excluded = [], [], []
    for file, record in tm.text_records(data):
        row = effective[record["id"]]
        if row["scope"] != "editable" or not row["original_text"].strip():
            excluded.append({"id": row["id"], "reason": row["scope"]}); continue
        blocked = "locked" if row.get("locked") else "active-override" if row["effective_source"] not in ("translation_final", "original_text") else None
        common = {"id": row["id"], "file": file["file"], "scene": row.get("scene", ""),
                  "speaker": row.get("speaker", ""), "blocked": blocked}
        if not row["translation_final"].strip():
            missing.append({**common, "reason": "draft-only" if row["translation_draft"].strip() else "missing-final"})
        else:
            reasons = []
            if row["effective_text"] == row["original_text"]:
                reasons.append("same-as-source")
            if KANA.search(row["effective_text"]):
                reasons.append("remaining-kana")
            if reasons:
                suspects.append({**common, "reason": "+".join(reasons)})
    return {"format": "pc98-translation-gap-report-v1", "source_fingerprint": tm.fingerprint(source_projection(data)),
            "effective_text_fingerprint": tm.fingerprint(list(effective.values())),
            "missing": missing, "suspects": suspects,
            "excluded": excluded, "ok": not missing,
            "scope": "Empty final/fallback is missing; identical text and kana are review candidates, not proof of mistranslation."}


def write_csv(path, rows):
    with Path(path).open("x", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader(); writer.writerows(rows)


def export_batch(manifest, terminology, out_dir, *, overrides=(), include_suspects=False, target_field="translation_final",
                 project_name=None, handoff_notes=None, handoff_options=None):
    if target_field not in ("translation_draft", "translation_final"):
        raise ValueError("unsupported writeback field")
    raw_manifest = Path(manifest).read_bytes()
    data = tm.validate(json.loads(raw_manifest.decode("utf-8-sig"))); terms = read_json(terminology)
    handoff, documents = gap_handoff.prepare(project_name, handoff_notes, manifest, terminology, overrides, handoff_options, tm.digest)
    report = scan(data, overrides)
    by_id = {r["id"]: (f, r) for f, r in tm.text_records(data)}
    selected = [r for r in report["missing"] + (report["suspects"] if include_suspects else []) if not r["blocked"]]
    snapshots, rows = [], []
    for item in selected:
        file, record = by_id[item["id"]]
        view = tm.row_for(file, record)
        fixed = {"id": record["id"], "file": file["file"], "scene": str(record.get("scene", "")),
                 "speaker": str(record.get("speaker", "")), "reason": item["reason"], "original_text": record["original_text"],
                 "current_draft": record["translation_draft"], "current_final": record["translation_final"],
                 "source_fingerprint": view["source_fingerprint"], "baseline_fingerprint": view["translation_fingerprint"]}
        snapshots.append({"fixed": fixed, "baseline": {key: record[key] for key in tm.EDITABLE}})
        rows.append({**fixed, "translation": record[target_field] or record["translation_draft"], "decision": "pending", "comment": ""})
    context = make_context(data, terms, overrides)
    meta = {"format": FORMAT, "source_fingerprint": tm.fingerprint(source_projection(data)),
            "manifest_sha256_at_export": tm.digest(raw_manifest), "target_field": target_field,
            "terminology_fingerprint": tm.fingerprint(terms), "override_layers": layers(overrides),
            "full_context_sha256": tm.digest(json_bytes(context)), "records": snapshots,
            "scope": "Only accept rows are applied; exporting or generating a candidate is not review approval."}
    documents["scan.json"] = json_bytes(report)
    documents["HANDOFF.md"] = gap_handoff.render(handoff, meta, context, report)
    handoff["documents"] = {name: tm.digest(content) for name, content in documents.items()}
    meta["handoff"] = handoff
    meta["batch_id"] = tm.fingerprint(meta)
    out_dir = Path(out_dir).resolve()
    if out_dir.exists():
        raise FileExistsError("use a new gap-export directory")
    out_dir.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".pc98-gaps-", dir=out_dir.parent) as temp:
        staged = Path(temp) / "batch"; staged.mkdir()
        (staged / "batch.json").write_bytes(json_bytes(meta))
        (staged / "full-context.json").write_bytes(json_bytes(context))
        for name, content in documents.items():
            (staged / name).write_bytes(content)
        write_csv(staged / "translations.csv", rows)
        staged.rename(out_dir)
    return {"ok": True, "batch_id": meta["batch_id"], "exported": len(rows), "missing": len(report["missing"]),
            "blocked": [r for r in report["missing"] + report["suspects"] if r["blocked"]], "out_dir": str(out_dir),
            "handoff": str(out_dir / "HANDOFF.md"), "project_name": project_name}


def load_batch(folder):
    folder = Path(folder)
    meta = read_json(folder / "batch.json")
    if meta.get("format") != FORMAT or meta.get("batch_id") != tm.fingerprint({k: v for k, v in meta.items() if k != "batch_id"}):
        raise ValueError("gap batch identity differs")
    if meta.get("target_field") not in ("translation_draft", "translation_final"):
        raise ValueError("unsupported writeback field")
    if "handoff" in meta:
        gap_handoff.verify(folder, meta["handoff"], tm.digest)
    context_path = folder / "full-context.json"
    if tm.digest(context_path.read_bytes()) != meta["full_context_sha256"]:
        raise ValueError("full-text context changed after export")
    context = validate_context(read_json(context_path))
    if context["source_fingerprint"] != meta["source_fingerprint"] or context["terminology_fingerprint"] != meta["terminology_fingerprint"]:
        raise ValueError("batch and full context disagree")
    ids = [r["fixed"]["id"] for r in meta["records"]]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate batch IDs")
    return meta, context


def read_csv(path, meta):
    with Path(path).open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        fields = reader.fieldnames or []
        if len(fields) != len(set(fields)) or set(fields) != set(FIELDS):
            raise ValueError("gap CSV columns differ or are duplicated")
        rows = list(reader)
    snapshots = {r["fixed"]["id"]: r for r in meta["records"]}
    seen = set()
    for row in rows:
        if None in row or any(v is None for v in row.values()):
            raise ValueError("truncated gap CSV row")
        identifier = row["id"]
        if identifier in seen or identifier not in snapshots:
            raise ValueError("duplicate or unknown returned ID")
        seen.add(identifier)
        if any(row[key] != snapshots[identifier]["fixed"][key] for key in FIXED):
            raise ValueError("returned source/context/baseline fields changed: " + identifier)
        if row["decision"] not in ("pending", "accept", "skip"):
            raise ValueError("decision must be pending, accept or skip")
    if seen != set(snapshots):
        raise ValueError("returned ID set differs; retain pending/skip rows rather than dropping them")
    return rows


def guard_text(source, translation, placeholder_regex=None):
    if not isinstance(translation, str) or not translation.strip():
        raise ValueError("accepted translation must be nonblank")
    translation.encode("utf-8")
    pattern = re.compile(placeholder_regex or DEFAULT_PLACEHOLDERS)
    tokens = lambda value: Counter(m.group(0) for m in pattern.finditer(value))
    if tokens(source) != tokens(translation):
        raise ValueError("placeholder multiset differs")
    controls = lambda value: [c for c in value if ord(c) < 32]
    if controls(source) != controls(translation):
        raise ValueError("literal control/newline sequence differs")


def bind_current(data, meta, overrides, terminology):
    if tm.fingerprint(source_projection(data)) != meta["source_fingerprint"]:
        raise ValueError("mainline source/adapter/context identity changed; export a new batch")
    if layers(overrides) != meta["override_layers"]:
        raise ValueError("override set/order/content changed")
    if tm.fingerprint(terminology) != meta["terminology_fingerprint"]:
        raise ValueError("terminology changed; reconcile before importing")
    return {r["id"]: (f, r) for f, r in tm.text_records(data)}


def merge(data, meta, rows, *, overrides=(), terminology, placeholder_regex=None):
    result = copy.deepcopy(data)
    current = bind_current(result, meta, overrides, terminology)
    effective = {r["id"]: r for r in tm.effective_records(result, overrides)}
    snapshots = {r["fixed"]["id"]: r for r in meta["records"]}
    changed, already, conflicts = [], [], []
    field = meta["target_field"]
    history = result.get("translation_imports", [])
    if not isinstance(history, list):
        raise ValueError("translation_imports must be a list")
    for row in rows:
        if row["decision"] != "accept":
            continue
        identifier = row["id"]; file, record = current[identifier]
        snapshot = snapshots[identifier]
        view = tm.row_for(file, record)
        try:
            if record["scope"] != "editable" or record.get("locked") or effective[identifier]["effective_source"] not in ("translation_final", "original_text"):
                raise ValueError("locked, excluded or override-controlled row")
            guard_text(record["original_text"], row["translation"], placeholder_regex)
            after = {**snapshot["baseline"], field: row["translation"]}
            after_fingerprint = tm.fingerprint(after)
            if view["translation_fingerprint"] != snapshot["fixed"]["baseline_fingerprint"]:
                found = any(h.get("batch_id") == meta["batch_id"] and any(
                    item.get("id") == identifier and item.get("after_fingerprint") == after_fingerprint
                    for item in h.get("rows", [])) for h in history)
                if found and view["translation_fingerprint"] == after_fingerprint:
                    already.append(identifier); continue
                raise ValueError("mainline translation/notes changed since export")
            if record[field] == row["translation"]:
                already.append(identifier); continue
            record[field] = row["translation"]
            changed.append({"id": identifier, "before_fingerprint": snapshot["fixed"]["baseline_fingerprint"],
                            "after_fingerprint": after_fingerprint, "translation_sha256": tm.digest(row["translation"].encode("utf-8")),
                            "comment": row["comment"]})
        except ValueError as error:
            conflicts.append({"id": identifier, "error": str(error)})
    if conflicts:
        return None, {"ok": False, "conflicts": conflicts, "applied": False}
    if changed:
        result.setdefault("translation_imports", []).append({"batch_id": meta["batch_id"], "target_field": field,
                         "rows": changed, "review_status": "not-asserted", "source_fingerprint": meta["source_fingerprint"]})
    tm.validate(result)
    return result, {"ok": True, "changed_ids": [r["id"] for r in changed], "already_applied": already,
                    "pending": [r["id"] for r in rows if r["decision"] == "pending"], "target_field": field,
                    "review_status": "not-asserted"}


def import_batch(manifest, folder, csv_path, terminology, *, overrides=(), placeholder_regex=None, check=False):
    manifest = Path(manifest)
    raw = manifest.read_bytes(); data = tm.validate(json.loads(raw.decode("utf-8-sig")))
    before = tm.digest(raw)
    meta, _ = load_batch(folder); rows = read_csv(csv_path, meta)
    result, report = merge(data, meta, rows, overrides=overrides, terminology=read_json(terminology), placeholder_regex=placeholder_regex)
    if not report["ok"]:
        return report
    report.update(check_only=check, applied=False, before_sha256=before)
    if not check and report["changed_ids"]:
        tm.atomic_json(manifest, result, expected=before, backup=False)
        report.update(applied=True, after_sha256=tm.digest(manifest.read_bytes()))
    return report


def review_context(manifest, folder, csv_path, terminology, out, overrides=()):
    data = tm.load(manifest); terms = read_json(terminology)
    meta, _ = load_batch(folder); rows = read_csv(csv_path, meta)
    current = bind_current(data, meta, overrides, terms)
    candidates = {}
    for row in rows:
        if row["decision"] == "skip" or not row["translation"].strip():
            continue
        file, record = current[row["id"]]
        if tm.row_for(file, record)["translation_fingerprint"] != row["baseline_fingerprint"] and record[meta["target_field"]] != row["translation"]:
            raise ValueError("candidate baseline is stale: " + row["id"])
        candidates[row["id"]] = row["translation"]
    snapshot = make_context(data, terms, overrides, candidates)
    out = Path(out)
    if out.exists():
        raise FileExistsError("use a new review context path")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(json_bytes(snapshot))
    return {"ok": True, "full_text_rows": len(snapshot["full_text"]), "candidate_rows": len(candidates),
            "sha256": tm.digest(out.read_bytes()), "reviewed": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("scan", "export", "import", "review-context"):
        p = sub.add_parser(name); p.add_argument("--manifest", type=Path, required=True)
        p.add_argument("--overrides", type=Path, action="append", default=[])
        if name != "scan": p.add_argument("--terminology", type=Path, required=True)
        if name == "export":
            p.add_argument("--out-dir", type=Path, required=True)
            p.add_argument("--include-suspects", action=argparse.BooleanOptionalAction, default=False)
            p.add_argument("--target-field", choices=["translation_draft", "translation_final"], default="translation_final")
            p.add_argument("--project-name", help="Project label for this handoff, not a source-identity override")
            p.add_argument("--handoff-notes", type=Path, help="Optional UTF-8 project instructions copied into this batch")
        if name in ("import", "review-context"):
            p.add_argument("--batch", type=Path, required=True); p.add_argument("--csv", type=Path, required=True)
        if name == "import":
            p.add_argument("--check", action="store_true"); p.add_argument("--placeholder-regex")
        if name == "review-context": p.add_argument("--out", type=Path, required=True)
    a = configured_args(parser, "translate-pc98-text", "translation_gaps.py")
    try:
        if a.command == "scan": result = scan(tm.load(a.manifest), a.overrides)
        elif a.command == "export": result = export_batch(a.manifest, a.terminology, a.out_dir, overrides=a.overrides, include_suspects=a.include_suspects,
            target_field=a.target_field, project_name=a.project_name, handoff_notes=a.handoff_notes, handoff_options=a.pc98_options)
        elif a.command == "import": result = import_batch(a.manifest, a.batch, a.csv, a.terminology, overrides=a.overrides, placeholder_regex=a.placeholder_regex, check=a.check)
        else: result = review_context(a.manifest, a.batch, a.csv, a.terminology, a.out, a.overrides)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result["ok"] else 1
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    raise SystemExit(main())
