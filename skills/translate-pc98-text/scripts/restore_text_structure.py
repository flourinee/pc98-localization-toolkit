#!/usr/bin/env python3
"""Restore inline structure to reviewed plain CSV candidates without changing the master."""

import argparse
import copy
import json
from pathlib import Path
import tempfile

from translation_gaps import load_batch, read_csv, write_csv, guard_text, json_bytes, tm
from text_structure import restore_text, ensure_plain
from pc98_toolkit.io import CLI_ERRORS, publish_directory


def restore_batch(batch, reviewed_csv, structure_path, out_dir):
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
    output, report_rows = copy.deepcopy(rows), []
    for row in output:
        if row["id"] not in structures or row["decision"] == "skip":
            continue
        structure = structures[row["id"]]
        if structure.get("record_id") != row["id"] or structure.get("source_text") != row["original_text"]:
            raise ValueError("structure source does not match the bound CSV row")
        plain = row["translation"]
        ensure_plain(plain, pack["placeholder_regex"], pack["structural_symbols"])
        if structure["plain_text"].strip() and not plain.strip():
            raise ValueError("nonempty source prose lacks a reviewed translation")
        restored = restore_text(structure, plain)
        guard_text(row["original_text"], restored["text"], pack["placeholder_regex"])
        row["translation"] = restored["text"]
        if "_phases" in row:
            row["_phases"][meta["target_field"]] = restored["text"]
        report_rows.append(restored)
    out_dir = Path(out_dir).resolve()
    if out_dir.exists():
        raise FileExistsError("use a new restored-output directory")
    out_dir.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".pc98-restore-", dir=out_dir.parent) as temp:
        staged = Path(temp) / "restored"
        staged.mkdir()
        write_csv(staged / "translations.csv", output, meta)
        report = {"format": "pc98-text-structure-restoration-v1", "batch_id": meta["batch_id"],
                  "structure_map_sha256": tm.digest(pack_bytes), "reviewed_csv_sha256": tm.digest(Path(reviewed_csv).read_bytes()),
                  "restored_csv_sha256": tm.digest((staged / "translations.csv").read_bytes()),
                  "rows": report_rows, "mainline_modified": False,
                  "scope": "Deterministic restoration only; semantic review and final OP validation are separate evidence."}
        (staged / "restoration.json").write_bytes(json_bytes(report))
        publish_directory(staged, out_dir)
    return {"ok": True, "restored": len(report_rows), "out_dir": str(out_dir), "mainline_modified": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch", type=Path, required=True)
    parser.add_argument("--reviewed-csv", type=Path, required=True)
    parser.add_argument("--structure", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = restore_batch(args.batch, args.reviewed_csv, args.structure, args.out_dir)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except CLI_ERRORS as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
