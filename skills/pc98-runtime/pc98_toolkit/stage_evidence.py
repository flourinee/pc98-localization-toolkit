# SPDX-License-Identifier: GPL-2.0-only
"""Recheck what each completed stage actually covers, even after a project reload."""

from __future__ import annotations

from functools import cached_property
from pathlib import Path
from typing import Any

from . import audit_review_ledger as ledger
from . import text_manifest as tm
from .contracts import EffectiveRecord, ProjectManifest, TextManifest
from .errors import require
from .gap_scan import scan
from .io import digest, read_json
from .review_context import audit_full_read
from .terminology import audit_terms

# Concrete output inspected by each project-specific check.
PRODUCTS = {
    "font": "font",
    "font_embedded": "font_embedded",
    "font_np2": "font_np2",
    "font_dosbox_x": "font_dosbox_x",
    "font_verify": "font",
    "music_rebuild": "music_rebuild",
    "audio_verify": "music_rebuild",
    "cg_extract": "cg_extract",
    "cg_verify": "cg_extract",
    "image_rebuild": "image_rebuild",
    "image_verify": "image_rebuild",
    "native_verify": "image_rebuild",
    "disk_extract": "disk_extract",
    "disk_pack": "disk_pack",
    "disk_verify": "disk_pack",
    "hdi_template": "hdi_template",
    "hdi_build": "hdi_build",
    "hdi_verify": "hdi_build",
    "playtest": "pack",
    "release": "deliverable",
}


def named(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


class StageChecks:
    def __init__(self, data: ProjectManifest, manifest: Path):
        self.artifacts = data["artifacts"]
        self.stages = data["stages"]
        self.project = data["project"]
        self.options = self.project.get("translation_options", {})
        self.base = manifest.parent

    def path(self, role: str) -> Path:
        require(role in self.artifacts, f"请先登记 {role}")
        return self.base / self.artifacts[role]["path"]

    def sha(self, role: str) -> str:
        return self.artifacts[role]["sha256"].lower()

    def report(self, role: str, fmt: str, required: set[str]) -> dict[str, Any]:
        report = read_json(self.path(role))
        require(isinstance(report, dict) and report.get("format") == fmt, f"{role} 需要 {fmt} 格式的报告")
        require(report.get("ok") is True and not report.get("problems"), f"{role} 仍有未解决的问题")
        sources = self.artifacts[role]["sources"]
        require(required.issubset(sources), f"{role} 缺少来源 {sorted(required.difference(sources))}")
        require(report.get("inputs") == {key: self.sha(key) for key in sources}, f"{role} 对应的输入版本已变化")
        return dict(report)

    @cached_property
    def frozen(self) -> TextManifest:
        return tm.load(self.path("source_text_manifest"))

    @cached_property
    def master(self) -> TextManifest:
        data = tm.load(self.path("text_manifest"))
        if "extract" in self.stages or "source_text_manifest" in self.artifacts:
            require(tm.source_projection(data) == tm.source_projection(self.frozen), "译文和提取时的原文不一致")
        return data

    @cached_property
    def layers(self) -> list[Path]:
        roles = [r for r in self.artifacts if r.startswith("override:")]
        return [self.path(f"override:{i}") for i in range(len(roles))]

    @cached_property
    def rows(self) -> list[EffectiveRecord]:
        return tm.effective_records(self.master, self.layers)

    def extraction(self) -> None:
        inventory = read_json(self.path("source_inventory"))
        require(inventory.get("format") == "pc98-source-inventory-v1", "来源清单格式不对")
        streams = inventory["streams"]
        hashes = {entry["file"]: entry["sha256"].lower() for entry in self.frozen["files"]}
        require(
            bool(hashes) and isinstance(streams, dict) and streams.keys() == hashes.keys(), "来源清单与提取范围不同"
        )
        for name, role in streams.items():
            require(
                role in self.artifacts["source_inventory"]["sources"] and self.sha(role) == hashes[name],
                f"{name} 缺少原始文件，或内容已变化",
            )
        report = self.report(
            "extraction_coverage",
            "pc98-extraction-coverage-v1",
            {"source_inventory", "source_text_manifest", "engine_spec"},
        )
        require(
            report.get("unresolved") == [] and report.get("roundtrip_sha256") == hashes,
            "还有未确认的来源，或无修改重建结果与原件不一致",
        )
        unknown = {r["id"] for f in self.frozen["files"] for r in f["records"] if r["kind"] == "unknown"}
        notes = report.get("non_text", {})
        require(
            isinstance(notes, dict) and notes.keys() == unknown and all(map(named, notes.values())),
            "请逐项说明哪些未知字节不含文字",
        )

    def translations(self, name: str) -> None:
        if "allow_localized_adaptation" in self.options:
            require(self.options["allow_localized_adaptation"] is not None, "请先确认是否允许本地化调整")
        field = "translation_second" if name == "polish" else "translation_draft"
        for row in self.rows:
            if row["scope"] == "editable" and row["original_text"].strip():
                require(named(row.get(field)), f"{row['id']} 缺少 {field}")
                if "review" not in self.stages and "translation_gaps" not in self.stages:
                    require(named(row["translation_final"]), f"{row['id']} 缺少终稿")

    def review(self) -> None:
        path = self.path("review_ledger")
        records = ledger.load_ledger(path)
        rows = [{k: str(v) for k, v in row.items()} for row in self.rows]
        result = ledger.audit(rows, records, require_two_pass=self.options.get("require_two_pass", False))
        if not result["coverage_complete"]:
            issue = next((r for r in result["row_status"] if r["status"] not in ("ready", "excluded")), None)
            raise ValueError(f"请复核当前译文的审校记录 {issue or result['problems'][:1]}")
        if self.options.get("require_independent_review", True):
            by_id = {r["id"]: r for r in records}
            for row in self.rows:
                if row["scope"] == "editable":
                    require(ledger.independent(by_id[row["id"]]), f"{row['id']} 需要另一位审校者")
        terms = read_json(self.path("terminology"))
        require(audit_terms(terms, self.rows)["ok"], "请处理术语冲突或为例外注明原因")
        if self.options.get("require_full_read"):
            require(audit_full_read(self.master, terms, records, path)["ok"], "全文阅读记录缺失或已过期")

    def gaps(self) -> None:
        report = read_json(self.path("translation_gaps"))
        current = scan(self.master, self.layers)
        require(
            current["ok"] and all(report.get(k) == v for k, v in current.items()),
            "有漏译或扫描结果过期，请重新运行 translation_gaps.py scan",
        )
        decisions = report.get("decisions", {})
        require(
            isinstance(decisions, dict)
            and decisions.keys() == {r["id"] for r in current["suspects"]}
            and all(map(named, decisions.values())),
            "请在 decisions 中逐条说明保留疑似漏译的原因",
        )

    def glyphs(self) -> None:
        report = read_json(self.path("font_report"))
        mapping = read_json(self.path("font_map"))
        raw = self.path("font").read_bytes()
        require(
            report["map_sha256"].lower() == self.sha("font_map")
            and report["interchange_sha256"].lower() == digest(raw),
            "字库、码表与报告版本不同",
        )
        expected = [(item["char"], item["code"]) for item in mapping["entries"]]
        actual = [(item["char"], item["code"]) for item in report["entries"]]
        require(
            bool(expected) and expected == actual and len({code for _, code in actual}) == len(actual),
            "字库缺字、顺序变化或字码重叠",
        )
        cursor = 0
        for item in report["entries"]:
            end = cursor + item["length"]
            require(
                item["offset"] == cursor
                and cursor < end <= len(raw)
                and digest(raw[cursor:end]) == item["sha256"].lower(),
                f"字形读回失败 {item['char']}",
            )
            cursor = end
        require(cursor == len(raw), "字库仍有未检查的字节")

    def lineage(self, role: str) -> set[str]:
        """Include the registered artifact itself and all of its transitive input versions."""
        pending = [role]
        seen = set()
        while pending:
            key = pending.pop()
            if key not in seen:
                seen.add(key)
                pending.extend(self.artifacts[key]["sources"])
        return {self.sha(key) for key in seen}

    @cached_property
    def op_report(self) -> dict[str, Any]:
        return dict(read_json(self.path("op_static_report")))

    def check_pack(self) -> None:
        report = self.op_report
        require(
            report.get("override_sha256") == [self.sha(f"override:{i}") for i in range(len(self.layers))],
            "OP 报告与项目采用的覆盖层不同",
        )
        if "engine_spec" in self.artifacts:
            specs = {item["sha256"].lower() for item in report["inputs"] if item["role"] in ("op_spec", "adapter")}
            require(self.sha("engine_spec") in specs, "OP 校验使用的规格或适配器与提取时不同")
        if "pack" in self.artifacts:
            # The final package can contain the streams or be the input to their readback.
            packed = self.lineage("pack")
            streams = {item["sha256"].lower() for item in report["inputs"] if item["role"] == "rebuilt"}
            missing = streams - packed
            if missing:
                for key in self.artifacts:
                    if self.sha(key) in missing and self.sha("pack") in self.lineage(key):
                        missing.remove(self.sha(key))
                require(not missing, "pack 与 OP 报告中的重建脚本没有对应关系，请登记实际打包或读回的来源")

    def check_delivery(self, name: str, product: str) -> None:
        if self.project.get("workflow", "localization") == "localization":
            if "op_static_report" in self.artifacts and "pack" in self.artifacts:
                self.check_pack()
            source = "pack"
        else:
            source = {"images": "image_rebuild", "font": "font", "music": "music_rebuild", "disk": "disk_pack"}[
                self.project["workflow"]
            ]
        if name == "release" and "hdi_build" in self.stages:
            source = "hdi_build"
        if source in self.stages or source in self.artifacts:
            require(self.sha(source) in self.lineage(product), f"{product} 未关联实际构建的 {source}")

    def product(self, name: str) -> None:
        product = PRODUCTS[name]
        if name == "playtest":
            if "hdi_build" in self.stages:
                product = "hdi_build"
            elif self.project.get("workflow") == "images":
                product = "image_rebuild"
        plan = name + "_plan"
        report = self.report(name + "_report", "pc98-stage-checks-v1", {product, plan})
        require(report.get("stage") == name, f"请提供 {name} 本阶段的检查结果")
        if name in ("playtest", "hdi_build", "release"):
            self.check_delivery(name, product)
        expected = read_json(self.path(plan))
        require(
            isinstance(expected, dict) and bool(expected) and all(named(k) and named(v) for k, v in expected.items()),
            f"{plan} 需要列出检查项和预期结果",
        )
        require(report.get("observed") == expected, f"{name} 的实测结果缺项或与计划不符")
        if name in ("playtest", "native_verify"):
            require(
                report.get("executed") is True
                and named(report.get("environment"))
                and type(report.get("exit_code")) is int
                and report["exit_code"] == 0,
                "请记录实际运行环境和成功退出的结果",
            )

    def problem(self, name: str, evidence: list[str]) -> str | None:
        try:
            self.check(name, set(evidence))
        except (ValueError, OSError, TypeError, KeyError, AttributeError, IndexError) as error:
            return f"{name} 验收失败，{error}"
        return None

    def check_original(self, name: str, evidence: set[str]) -> None:
        allowed = {
            "baseline": {"baseline", "original_disk", "original_executable", "source_inventory"},
            "unpack": {"unpacked_executable"},
            "engine_spec": {"engine_spec"},
        }[name]
        selected = allowed & evidence
        require(bool(selected), f"请登记 {' 或 '.join(sorted(allowed))}")
        for role in selected:
            require(self.artifacts[role]["bytes"] > 0, f"{role} 文件为空")
            if "op_static_report" in self.artifacts:
                require(self.sha(role) != self.sha("op_static_report"), f"{role} 不能拿 OP 报告充当原件或规格")

    def check(self, name: str, evidence: set[str]) -> None:
        def need(*roles: str) -> None:
            missing = set(roles) - evidence
            require(not missing, f"请为本阶段提供 {'、'.join(sorted(missing))}")

        if name in ("baseline", "unpack", "engine_spec"):
            self.check_original(name, evidence)
        elif name == "extract":
            need("source_inventory", "source_text_manifest", "extraction_coverage")
            self.extraction()
        elif name == "terminology":
            need("terminology")
            terms = audit_terms(read_json(self.path("terminology")), [])
            require(terms["integrity_ok"], "术语表有同范围的冲突译名")
        elif name in ("translate", "polish", "review", "translation_gaps"):
            need("text_manifest", *(r for r in self.artifacts if r.startswith("override:")))
            if name == "review":
                need("review_ledger", "terminology")
                self.review()
            elif name == "translation_gaps":
                need("translation_gaps")
                self.gaps()
            else:
                self.translations(name)
        elif name in ("pack", "op_verify", "parser_verify"):
            need("op_static_report")
            self.check_pack()
        elif name in PRODUCTS:
            need(name + "_report")
            if name == "font" and read_json(self.path("font_report")).get("format") == "pc98-glyph-interchange-v2":
                need("font", "font_map")
                self.glyphs()
            else:
                self.product(name)
        else:
            require(evidence != {"op_static_report"}, "自定义阶段还需要自己的证据")
