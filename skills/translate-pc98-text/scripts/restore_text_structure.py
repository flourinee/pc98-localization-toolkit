#!/usr/bin/env python3
"""Restore inline structure to reviewed plain CSV candidates without changing the master."""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc98-runtime"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import tempfile

from pc98_toolkit.io import CLI_ERRORS, protect_inputs, publish_directory
from pc98_toolkit.options import ConfiguredParser, configured_args
from pc98_toolkit.text_structure import ensure_plain, restore_text
from translation_gaps import guard_text, json_bytes, load_batch, read_csv, tm, write_csv


def restore_batch(batch, reviewed_csv, structure_path, out_dir, anchors_path=None, *, strict_anchors=False):
    meta, _ = load_batch(batch)
    rows = read_csv(reviewed_csv, meta)
    pack_bytes = Path(structure_path).read_bytes()
    pack = json.loads(pack_bytes.decode("utf-8-sig"))
    if not isinstance(pack, dict) or pack.get("format") != "pc98-plain-translation-structure-v1":
        raise ValueError("unsupported plain-text structure pack")
    if pack.get("fingerprint") != tm.fingerprint({key: value for key, value in pack.items() if key != "fingerprint"}):
        raise ValueError("structure pack fingerprint differs")
    if any(pack.get(key) != meta[key] for key in ("batch_id", "full_context_sha256", "target_field")):
        raise ValueError("structure pack belongs to another batch or source revision")
    structures = pack.get("structures")
    if not isinstance(structures, dict) or set(structures) - {row["id"] for row in rows}:
        raise ValueError("structure pack has invalid or unknown IDs")
    rules = json.loads(Path(anchors_path).read_bytes()) if anchors_path else {}
    if not isinstance(rules, dict) or rules.keys() - structures.keys():
        raise ValueError("unknown record in anchors")
    output, report_rows = rows, []
    for row in output:
        if row["id"] not in structures or row["decision"] == "skip":
            continue
        structure = structures[row["id"]]
        if structure.get("record_id") != row["id"] or structure.get("source_text") != row["original_text"]:
            raise ValueError("structure source does not match the bound CSV row")
        plain = row["translation"]
        if row["decision"] == "pending" and not plain.strip() and structure["plain_text"].strip():
            continue
        ensure_plain(plain, pack["placeholder_regex"], pack["structural_symbols"])
        if structure["plain_text"].strip() and not plain.strip():
            raise ValueError("nonempty source prose lacks a reviewed translation")
        restored = restore_text(structure, plain, anchors=rules.get(row["id"]), strict_anchors=strict_anchors)
        guard_text(row["original_text"], restored["text"], pack["placeholder_regex"])
        row["translation"] = restored["text"]
        if "_phases" in row:
            row["_phases"][meta["target_field"]] = restored["text"]
        report_rows.append(restored)
    out_dir = Path(out_dir).resolve()
    protect_inputs(out_dir, [batch, reviewed_csv, structure_path] + ([anchors_path] if anchors_path else []))
    out_dir.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".pc98-restore-", dir=out_dir.parent) as temp:
        staged = Path(temp) / "restored"
        staged.mkdir()
        write_csv(staged / "translations.csv", output, meta)
        report = {
            "format": "pc98-text-structure-restoration-v1",
            "batch_id": meta["batch_id"],
            "structure_map_sha256": tm.digest(pack_bytes),
            "reviewed_csv_sha256": tm.digest(Path(reviewed_csv).read_bytes()),
            "restored_csv_sha256": tm.digest((staged / "translations.csv").read_bytes()),
            "rows": report_rows,
        }
        (staged / "restoration.json").write_bytes(json_bytes(report))
        publish_directory(staged, out_dir, replace=True)
    return {"ok": True, "restored": len(report_rows), "out_dir": str(out_dir)}


def main():
    parser = ConfiguredParser(description=__doc__)
    parser.add_argument("--batch", type=Path, required=True)
    parser.add_argument("--reviewed-csv", type=Path, required=True)
    parser.add_argument("--structure", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--anchors", type=Path, help="Per-record inline placement rules")
    parser.add_argument("--strict-anchors", action=argparse.BooleanOptionalAction, default=False)
    args = configured_args(parser, "translate-pc98-text", "restore_text_structure.py")
    try:
        result = restore_batch(
            args.batch,
            args.reviewed_csv,
            args.structure,
            args.out_dir,
            args.anchors,
            strict_anchors=args.strict_anchors,
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except CLI_ERRORS as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
