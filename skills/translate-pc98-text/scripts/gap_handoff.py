# SPDX-License-Identifier: GPL-2.0-only
"""Build a project-specific, portable handoff document for one gap batch."""

import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc98-runtime"))

from pc98_toolkit.options import translation_contract

QUALITY_CONTRACT = (
    (Path(__file__).resolve().parents[2] / "localize-game-text-two-pass" / "references" / "translation-quality.md")
    .read_text(encoding="utf-8")
    .partition("\n")[2]
    .strip()
)

HANDOFF_FORMAT = "pc98-project-gap-handoff-v1"
SETTING_KEYS = (
    "target_language",
    "translation_backend",
    "local_context_mode",
    "local_batch_items",
    "local_max_input_chars",
    "local_window_before",
    "local_window_after",
    "translation_subagents",
    "skip_second_pass_and_review",
    "require_two_pass",
    "require_independent_review",
    "require_full_read",
    "allow_localized_adaptation",
    "allow_runtime_checks",
    "encoding",
    "placeholder_regex",
    "max_total_bytes",
    "text_csv_layout",
    "enable_project_vcs",
)


def code(value):
    text = str(value).replace("\r", "\\r").replace("\n", "\\n")
    fence = "`" * (max((len(v) for v in re.findall(r"`+", text)), default=0) + 1)
    return fence + " " + text + " " + fence


def prepare(project_name, notes, manifest, terminology, overrides, options, digest):
    if project_name is not None and (
        not isinstance(project_name, str) or not project_name.strip() or any(c in project_name for c in "\r\n\0")
    ):
        raise ValueError("project name must be a nonempty single-line string")
    settings = {key: value for key, value in (options or {}).items() if key in SETTING_KEYS}
    info = {
        "format": HANDOFF_FORMAT,
        "project_name": project_name,
        "manifest_name": Path(manifest).name,
        "terminology_name": Path(terminology).name,
        "override_names": [Path(path).name for path in overrides],
        "settings": settings,
        "translation_contract": translation_contract(settings),
        "documents": {},
    }
    documents = {}
    if notes is not None:
        raw = Path(notes).read_bytes()
        text = raw.decode("utf-8-sig")
        if "\0" in text or not text.strip():
            raise ValueError("handoff notes must contain nonempty UTF-8 text")
        documents["project-notes.md"] = raw
        info["notes_source"] = {"name": Path(notes).name, "sha256": digest(raw)}
    return info, documents


def render(info, meta, context, report):
    settings = info["settings"]
    contract = translation_contract(settings)
    minimal = meta.get("csv_layout", "full") == "minimal"
    name = code(info["project_name"]) if info["project_name"] else "未指定项目名（以主清单身份为准）"
    rows = meta["records"]
    reasons = Counter(row["fixed"]["reason"] for row in rows)
    scenes = len({(row["fixed"]["file"], row["fixed"]["scene"]) for row in rows})
    blocked = [r for r in report["missing"] + report["suspects"] if r["blocked"]]
    mode = settings.get("local_context_mode", "full")
    before = settings.get("local_window_before", 8)
    after = settings.get("local_window_after", 8)
    lines = [
        "# 本项目未翻译项交接说明",
        "",
        f"项目：{name}",
        "",
        f"本批 {len(rows)} 个目标，分布在 {scenes} 个文件／场景组合。"
        "先查 [translations.csv](translations.csv) 和 [scan.json](scan.json)。",
        f"生成上下文采用 {code(mode)}。滑动窗口前后各自上限为 {before} 和 {after} 条。"
        "按 ID 查看可用 csv_context.py。运行本地模型前先用同一配置加 --preflight 检查全部请求。",
        "完整证据见 [full-context.json](full-context.json)。局部读取和预算预检均不能代替指定的全文审阅。",
        "",
        "## 来源与本批范围",
        "",
        f"- 原主清单文件名：{code(info['manifest_name'])}；适配器：{code(context['source_manifest']['adapter_id'])}。",
        f"- 主清单导出时 SHA-256：{code(meta['manifest_sha256_at_export'])}。",
        f"- 原文身份指纹：{code(meta['source_fingerprint'])}。",
        f"- 术语表：{code(info['terminology_name'])}；"
        f"版本：{code(context['terminology']['version'])}；"
        f"指纹：{code(meta['terminology_fingerprint'])}。",
        f"- 全文快照包含 {len(context['full_text'])} 条原文记录；"
        f"本批导出 {len(rows)} 条，涉及 {scenes} 个文件／场景组合。",
        f"- 当前主清单扫描：缺少终稿 {len(report['missing'])} 条，"
        f"疑似项 {len(report['suspects'])} 条，范围排除 {len(report['excluded'])} 条。",
        f"- 锁定或覆盖层控制的缺项／疑似项共 {len(blocked)} 条；详见 scan.json。",
        (
            "- 本批为五列最小 CSV：id、offset、translation_draft、translation_second、translation_final。"
            "second 保留历史兼容，另行复译时才写入新值。"
            if minimal
            else f"- 本批回写字段：{code(meta['target_field'])}。"
        ),
    ]
    if reasons:
        lines.append(
            "- 导出原因：" + "；".join(f"{code(reason)} {count} 条" for reason, count in sorted(reasons.items())) + "。"
        )
    else:
        lines.append("- 本批没有可导出的待处理行；请核对 scan.json 中的阻塞或排除项。")
    if meta["override_layers"]:
        lines += ["", "覆盖层顺序：", ""]
        lines += [
            f"{index}. {code(name)}：{code(layer['sha256'])}"
            for index, (name, layer) in enumerate(zip(info["override_names"], meta["override_layers"], strict=True), 1)
        ]
    lines += [
        "",
        "## 正文、控制符与本地化策略",
        "",
        "项目适配器在提取时已分离正文与控制符，仅将正文纳入本批翻译；构建时依据映射合并控制符。"
        "上游提取未覆盖全游戏原文时保持 blocked / full-source-extraction-incomplete。",
    ]
    if contract["developer_choice_required"]:
        lines += [
            "",
            contract["developer_question"],
            "当前 allow_localized_adaptation 为 null／未提供，开始生成或润色译文前需先确认该选项。",
        ]
    elif contract["allow_localized_adaptation"]:
        lines += [
            "",
            "当前策略：允许本地化调整"
            "（可按语境调整语序、拆分合并文本或附注说明，跨条目与控制变更通过项目适配器交付）。",
        ]
    else:
        lines += ["", "当前策略：保持来源单元对应、呈现顺序与控制语义。"]
    lines += [
        "",
        "## 批次文件",
        "",
        (
            "- [translations.csv](translations.csv)：编辑 translation_draft、translation_second、translation_final；"
            "保留全部行，id 与 offset 不可改。"
            if minimal
            else "- [translations.csv](translations.csv)：编辑 translation、decision（pending / accept / skip）、"
            "comment，保留全部行与固定列。"
        ),
        "- [full-context.json](full-context.json)：原文全文、现有译文、术语表与分支／控制上下文。",
        "- [batch.json](batch.json)：批次身份、源／术语指纹与行基线。",
        "- [scan.json](scan.json)：缺项、疑似项与阻塞记录。",
    ]
    if minimal:
        lines.append("- [decisions.json](decisions.json)：编辑各 ID 的 decision（pending / accept / skip）与 comment。")
    if "notes_source" in info:
        lines.append("- [project-notes.md](project-notes.md)：项目补充说明。")
    lines += [
        "",
        "## 翻译与校对",
        "",
        QUALITY_CONTRACT,
        "",
        "按场景校对正文和普通标点，保留结构映射。",
        "候选 CSV 与 structures.json 配套。用 restore_text_structure.py 回插，"
        "再执行 review-context 或 import --check。核对占位符、OP 和编码，将审校记录绑定到最终文本。",
    ]
    if settings:
        lines += ["", "## 运行配置快照", ""]
        lines += [f"- {code(key)} = {code(json.dumps(value, ensure_ascii=False))}" for key, value in settings.items()]
    if settings.get("skip_second_pass_and_review") is True:
        lines += [
            "",
            "当前配置跳过语义校对（draft-only/unreviewed）。"
            "一次翻译仍需达到四项质量要求，采用前回插结构并执行静态检查。",
        ]
    else:
        for key, description in (
            ("require_two_pass", "另行完成第二次翻译并记录结果"),
            ("require_independent_review", "由独立审阅者完成复核"),
            ("require_full_read", "基于全文与完整术语完成审阅"),
        ):
            if settings.get(key):
                lines.append(f"- 审校要求：{description}。")
    lines += ["", "## 回写命令", "", "在本批次目录执行（按需追加 `--config` 或同序 `--overrides`）：", "", "```sh"]
    if settings.get("require_full_read") is True:
        lines.append(
            'python "<技能目录>/translate-pc98-text/scripts/translation_gaps.py" review-context '
            '--manifest "<当前主清单>" --terminology "<当前术语表>" --batch . --csv translations.csv '
            "--out candidate-review-context.json"
        )
    lines += [
        'python "<技能目录>/translate-pc98-text/scripts/translation_gaps.py" import '
        '--manifest "<当前主清单>" --terminology "<当前术语表>" --batch . --csv translations.csv --check',
        'python "<技能目录>/translate-pc98-text/scripts/translation_gaps.py" import '
        '--manifest "<当前主清单>" --terminology "<当前术语表>" --batch . --csv translations.csv',
        "```",
        "",
    ]
    return "\n".join(lines).encode("utf-8")
