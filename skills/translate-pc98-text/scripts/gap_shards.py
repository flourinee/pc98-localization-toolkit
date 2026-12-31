# SPDX-License-Identifier: GPL-2.0-only
"""Scene-preserving assignments for a single, atomic gap import."""

from __future__ import annotations

import heapq
import json
from collections import Counter
from pathlib import Path

from pc98_toolkit import audit_review_ledger as ledger
from pc98_toolkit import text_manifest as tm
from pc98_toolkit.io import atomic_write, json_bytes, read_json, sha256_file
from pc98_toolkit.review_context import audit_full_read
from pc98_toolkit.stage_evidence import named
from pc98_toolkit.terminology import audit_terms


def plan(rows, context, limit, owners):
    if limit is not None and (type(limit) is not int or limit < 1):
        raise ValueError("--shards 需要正整数")
    selected = {r["id"] for r in rows}
    scenes: dict[tuple[str, str], list[str]] = {}
    for row in context["full_text"]:
        if row["id"] in selected:
            scenes.setdefault((row["file"], row["scene"]), []).append(row["id"])
    count = min(limit or len(scenes), len(scenes))
    labels = list(owners or (f"translator-{i + 1:03}" for i in range(count)))
    if len(labels) != count or not all(named(v) and v == v.strip() and "\n" not in v and "\r" not in v for v in labels):
        raise ValueError(f"本批可以分成 {count} 份，请为每份指定一位译者，或省略 --owner")
    if len(set(v.casefold() for v in labels)) != count:
        raise ValueError("不同分片不能使用同一个负责人名称")
    groups = [{"folder": f"shard-{i + 1:03}", "owner": label, "ids": []} for i, label in enumerate(labels)]
    loads = [(0, i) for i in range(count)]
    # Assign whole scenes, balancing target lines rather than splitting long conversations.
    for ids in scenes.values():
        load, index = heapq.heappop(loads)
        groups[index]["ids"].extend(ids)
        heapq.heappush(loads, (load + len(ids), index))
    return groups


def assignment(meta, group):
    return {"format": "pc98-gap-assignment-v1", "batch_id": meta["batch_id"], **group}


def parts(meta):
    groups = meta.get("shards")
    if not isinstance(groups, list):
        raise ValueError("请传入分片批次的根目录")
    by_id = {r["fixed"]["id"]: r for r in meta["records"]}
    counts = Counter(identifier for group in groups for identifier in group["ids"])
    if counts != Counter(by_id.keys()):
        raise ValueError("分片有重复或缺少的 ID，请重新核对分工")
    owners = set()
    for index, group in enumerate(groups):
        if group["folder"] != f"shard-{index + 1:03}" or not group["ids"] or not named(group["owner"]):
            raise ValueError("分片目录或负责人无效")
        owner = group["owner"].strip().casefold()
        if owner in owners:
            raise ValueError("负责人重复")
        owners.add(owner)
        yield (
            group,
            {
                **meta,
                "batch_id": tm.fingerprint(assignment(meta, group)),
                "records": [by_id[key] for key in group["ids"]],
                "assignment": group,
            },
        )


def validate_folder(folder, meta, group):
    if folder.resolve() != folder.parent.resolve() / group["folder"]:
        raise ValueError("分片目录不能指向别处")
    if read_json(folder / "assignment.json") != assignment(meta, group):
        raise ValueError(f"{folder.name} 的负责人、任务或批次已变化")


def load_part(folder, meta):
    for group, part in parts(meta):
        if group["folder"] == folder.name:
            validate_folder(folder, meta, group)
            return part
    raise ValueError("该目录不属于当前批次")


def publish(root, meta, rows, write_csv):
    by_id = {r["id"]: r for r in rows}
    for group, part in parts(meta):
        folder = root / group["folder"]
        folder.mkdir()
        (folder / "assignment.json").write_bytes(json_bytes(assignment(meta, group)))
        write_csv(folder / "translations.csv", [by_id[key] for key in group["ids"]], part)


def handoff(meta, settings, quality):
    instructions = [
        "# 分片翻译",
        "",
        "每人只改自己目录的 translations.csv。五列模式还要在 decisions.json 填写决定。"
        "保留原有 ID 和行数。accept 表示采用，pending 和 skip 都不会写入主清单。",
        "assignment.json 记录分工。全组共用只读的 full-context.json，内含术语和原文。"
        "可用 csv_context.py 的 --batch 指向自己的分片目录，按 ID 查看其他场景。",
        "改写许可仍未确认时先做准备，等作者明确答复后再开始翻译。项目设置见 batch.json 的 handoff.settings。",
        "",
        "## 分工",
        "",
    ]
    instructions.extend(f"- {g['folder']} · {g['owner']} · {len(g['ids'])} 条" for g in meta["shards"])
    if settings.get("skip_second_pass_and_review"):
        instructions.append("本批明确跳过语义校对，合并结果仍属未审校。")
    else:
        mode = "另请一位审校者" if settings.get("require_independent_review", True) else "允许译者自校"
        instructions.extend(
            [
                "",
                "## 校对",
                "",
                mode + "。在每个分片目录放 reviews.jsonl，每个采用的 ID 写一条现有格式的审校记录。",
                "translation_agent 必须与分工一致，review_agent 填实际审校者。原文和译文指纹使用回插后的文本。",
                "要求全文阅读时，先用 review-context --batch 分片目录 --csv 该片的CSV --out 快照路径 生成快照。",
            ]
        )
    instructions.extend(
        [
            "",
            "## 汇总",
            "",
            "在根目录运行 translation_gaps.py merge --batch . --manifest 主清单 --terminology 术语表 --check。"
            "传入原有配置和同序覆盖层。检查通过后去掉 --check，按需加 --ledger-out 新账本路径。",
            "",
            quality,
            "",
        ]
    )
    return "\n".join(instructions).encode("utf-8")


def collect(root, meta, read_csv):
    rows = []
    records = []
    skip = meta["handoff"]["settings"].get("skip_second_pass_and_review", False)
    for group, part in parts(meta):
        folder = root / group["folder"]
        validate_folder(folder, meta, group)
        if (folder / "structures.json").exists():
            raise ValueError(f"{folder.name} 的控制符还没有回插")
        try:
            batch = read_csv(folder / "translations.csv", part)
            rows.extend(batch)
            accepted = {r["id"] for r in batch if r["decision"] == "accept"}
            if accepted and not skip:
                records.extend(_reviews(folder, group, accepted))
        except (ValueError, OSError, KeyError, TypeError) as error:
            raise ValueError(f"{folder.name} 请检查译文和审校记录，{error}") from error
    return rows, records


def _reviews(folder, group, accepted):
    log = folder / "reviews.jsonl"
    reviews = ledger.load_ledger(log)
    if Counter(r["id"] for r in reviews) != Counter(accepted):
        raise ValueError("审校记录须逐条覆盖本片采用的 ID，不能漏写、重复或越界")
    for record in reviews:
        if record.get("translation_agent") != group["owner"] or not named(record.get("review_agent")):
            raise ValueError(f"{record['id']} 请核对本片译者和审校者")
        ref = record.get("full_read_context")
        if isinstance(ref, dict) and isinstance(ref.get("path"), str):
            ref["path"] = str((folder / ref["path"]).resolve())
    return reviews


def check_result(result, meta, rows, reviews, terms, overrides):
    settings = meta["handoff"]["settings"]
    field = meta["target_field"]
    accepted = {row["id"] for row in rows if row["decision"] == "accept"}
    current = tm.effective_records(result, overrides)
    targets = []
    for item in current:
        if item["id"] in accepted:
            row = {key: str(value) for key, value in item.items()}
            item["effective_text"] = row[field]
            targets.append(row)
    terminology = audit_terms(terms, [item for item in current if item["id"] in accepted or item["translation_final"]])
    report = {"terminology": terminology, "review_complete": False, "accepted": len(accepted)}
    if not terminology["ok"]:
        return {**report, "ok": False, "error": "请先核对各分片中的术语和已批准的例外"}
    if settings.get("skip_second_pass_and_review") or not targets:
        return {**report, "ok": True, "completion_scope": "unreviewed" if targets else "no-changes"}
    if settings.get("require_independent_review", True):
        for record in reviews:
            if not ledger.independent(record):
                raise ValueError(f"{record['id']} 需要另一位审校者")
    coverage = ledger.audit(
        targets, reviews, translation_field=field, require_two_pass=settings.get("require_two_pass", False)
    )
    if not coverage["coverage_complete"]:
        return {**report, "ok": False, "error": "译文已变化或审校尚未完成", "review_evidence": coverage}
    if settings.get("require_full_read"):
        selected = {r["id"] for r in reviews}
        evidence = audit_full_read(result, terms, reviews, Path("."), selected_ids=selected)
        if not evidence["ok"]:
            return {**report, "ok": False, "error": "全文阅读记录不完整", "full_read_evidence": evidence}
    return {**report, "ok": True, "review_complete": True, "completion_scope": "accepted-rows"}


def inputs(root, meta, terminology, overrides):
    """Detect a worker saving a new version while the coordinator checks the batch."""
    paths = [root / "batch.json", root / "full-context.json", Path(terminology), *map(Path, overrides)]
    for group in meta.get("shards", []):
        directory = root / group["folder"]
        if not directory.resolve().is_relative_to(root):
            raise ValueError("分片路径越界")
        paths.extend(
            directory / name
            for name in ("translations.csv", "decisions.json", "assignment.json", "reviews.jsonl", "structures.json")
        )
    result = {path: sha256_file(path) if path.is_file() else None for path in paths}
    if result[root / "full-context.json"] != meta["full_context_sha256"] or read_json(root / "batch.json") != meta:
        raise ValueError("批次或上下文已经变化")
    return result


def write_ledger(path, reviews):
    if not reviews:
        raise ValueError("没有已审校且被采用的条目，请省略 --ledger-out")
    payload = (
        b"".join((json.dumps(item, ensure_ascii=False) + "\n").encode("utf-8") for item in reviews)
        if path.suffix.lower() == ".jsonl"
        else json_bytes(reviews)
    )
    if path.exists():
        if path.read_bytes() != payload:
            raise ValueError("请为汇总账本指定新路径，避免覆盖已有记录")
        return
    atomic_write(path, payload, overwrite=False)
