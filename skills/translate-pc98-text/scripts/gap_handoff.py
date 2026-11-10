# SPDX-License-Identifier: GPL-2.0-only
"""Build a project-specific, portable handoff document for one gap batch."""
from collections import Counter
import json
from pathlib import Path
import re
from pc98_toolkit.options import translation_contract

HANDOFF_FORMAT = "pc98-project-gap-handoff-v1"
SETTING_KEYS = ("target_language", "translation_backend", "translation_subagents", "skip_second_pass_and_review",
                "require_two_pass", "require_independent_review", "require_full_read", "allow_localized_adaptation", "allow_runtime_checks", "encoding", "placeholder_regex", "max_total_bytes", "text_csv_layout", "enable_project_vcs")


def code(value):
    text = str(value).replace("\r", "\\r").replace("\n", "\\n")
    fence = "`" * (max((len(v) for v in re.findall(r"`+", text)), default=0) + 1)
    return fence + " " + text + " " + fence


def prepare(project_name, notes, manifest, terminology, overrides, options, digest):
    if project_name is not None and (not isinstance(project_name, str) or not project_name.strip() or
                                     any(c in project_name for c in "\r\n\0")):
        raise ValueError("project name must be a nonempty single-line string")
    if options is not None and not isinstance(options, dict):
        raise ValueError("handoff options must be an object")
    settings = {key: value for key, value in (options or {}).items() if key in SETTING_KEYS}
    for key in ("translation_subagents", "skip_second_pass_and_review", "allow_runtime_checks"):
        if key in settings and type(settings[key]) is not bool:
            raise ValueError("handoff run switches must be booleans")
    choice = settings.get("allow_localized_adaptation")
    if choice is not None and type(choice) is not bool:
        raise ValueError("allow_localized_adaptation must be boolean or null")
    info = {"format": HANDOFF_FORMAT, "project_name": project_name,
            "manifest_name": Path(manifest).name, "terminology_name": Path(terminology).name,
            "override_names": [Path(path).name for path in overrides], "settings": settings,
            "translation_contract": translation_contract(settings), "documents": {}}
    documents = {}
    if notes is not None:
        raw = Path(notes).read_bytes()
        text = raw.decode("utf-8-sig")
        if "\0" in text or not text.strip():
            raise ValueError("handoff notes must contain nonempty UTF-8 text, not binary data")
        documents["project-notes.md"] = raw
        info["notes_source"] = {"name": Path(notes).name, "sha256": digest(raw)}
    return info, documents


def render(info, meta, context, report):
    settings = info["settings"]
    contract = translation_contract(settings)
    minimal = meta.get("csv_layout", "full") == "minimal"
    name = code(info["project_name"]) if info["project_name"] else "未指定项目名（以以下主清单身份为准）"
    rows = meta["records"]
    reasons = Counter(row["fixed"]["reason"] for row in rows)
    scenes = len({(row["fixed"]["file"], row["fixed"]["scene"]) for row in rows})
    blocked = [r for r in report["missing"] + report["suspects"] if r["blocked"]]
    lines = ["# 本项目未翻译项交接说明", "", f"项目：{name}", "",
             "本说明只对应本目录内的 batch.json 及其 CSV。精确批次 ID 见 batch.json 的 batch_id；不可拼接其他项目或旧批次的行。", "",
             "## 来源与本批范围", "",
             f"- 原主清单文件名：{code(info['manifest_name'])}；适配器：{code(context['source_manifest']['adapter_id'])}。",
             f"- 主清单导出时 SHA-256：{code(meta['manifest_sha256_at_export'])}。",
             f"- 原文身份指纹：{code(meta['source_fingerprint'])}。",
             f"- 术语表：{code(info['terminology_name'])}；版本：{code(context['terminology']['version'])}；指纹：{code(meta['terminology_fingerprint'])}。",
             f"- 全文快照包含 {len(context['full_text'])} 条原文记录；本批导出 {len(rows)} 条，涉及 {scenes} 个文件／场景组合。",
             f"- 当前主清单扫描：缺少终稿 {len(report['missing'])} 条，疑似项 {len(report['suspects'])} 条，范围排除 {len(report['excluded'])} 条。",
             f"- 锁定或覆盖层控制的缺项／疑似项共 {len(blocked)} 条，未纳入可直接回写行；详见 scan.json。",
             ("- 本批为五列最小 CSV：id、offset、translation_draft、translation_second、translation_final；采用行会回写三个翻译阶段。" if minimal else
              f"- 本批回写字段：{code(meta['target_field'])}。") + "终稿列表示采用的构建文本，不代表已校对。"]
    if reasons:
        lines.append("- 导出原因：" + "；".join(f"{code(reason)} {count} 条" for reason, count in sorted(reasons.items())) + "。")
    else:
        lines.append("- 本批没有可导出的待处理行；请核对扫描报告中的阻塞或排除项，不能据此宣称全游戏完成。")
    if meta["override_layers"]:
        lines += ["", "按以下顺序使用原覆盖层；回写由主执行者提供匹配文件，不能漏掉或换序：", ""]
        lines += [f"{index}. {code(name)}：{code(layer['sha256'])}" for index, (name, layer) in
                  enumerate(zip(info["override_names"], meta["override_layers"]), 1)]
    else:
        lines.append("- 本批未应用译文覆盖层。")
    lines += ["", "## 文本、控制符与开发者选择", "",
              "翻译前由项目适配器依据真实引擎语法分离正文与控制符，只将分离后的正文交给翻译。控制符原字节、参数、位置与作用保留在结构数据中，显示效果可作为只读上下文；构建时依据映射重新合并。分离不等于删除控制符，也不靠字符串替换猜测控制语法。",
              "向开发者询问：" + contract["developer_question"]]
    if contract["developer_choice_required"]:
        lines += ["", "本批 allow_localized_adaptation 尚为 null／未提供。先取得开发者明确选择，再开始生成或润色译文；准备、分离和只读检查可继续。模板默认值不表示已回答。"]
    elif contract["allow_localized_adaptation"]:
        lines += ["", "开发者已选择允许本地化调整。可以重排呈现／语序、拆分合并文本，使用符合语境的俚语或标明来源的短注释，并为呈现需要调整控制符；原文与译文可采用明确的多对多映射。交付原文单元到目标单元的映射、目标顺序、增补说明和控制变更计划，由项目适配器合并与验收。"]
    else:
        lines += ["", "开发者已选择不允许扩展调整。保持来源单元对应、文本呈现顺序和控制语义，完成准确自然表达所需的语言转换，不主动重组条目或增补俚语／注释。"]
    lines += ["", "本批通用 CSV 仍是固定 ID 的逐条候选视图。实际跨条目重排或控制改写使用项目适配器的独立交付与构建入口，不改动本 CSV 的固定列和源指纹。适配器提供对应语义覆盖、控制计划回放及最终字节静态报告；允许调整不等于已有工具具备该能力，严格的一对一 OP 报告不能冒充结构调整后的验收。",
              "", "## 开始前核对", "",
              "开工前向用户集中询问主要关键契约项；当前会话已有确认直接沿用。常规实现由执行者自主安排。翻译忠实可靠，正式打包前通过当前产物的静态校验。",
              "输入契约是上游已完成全游戏原文提取。复用绑定当前源版本的有效交接；缺失、变更或矛盾交由提取责任方补齐，相关翻译保持 blocked / full-source-extraction-incomplete。该批次覆盖范围以下列主清单与 ID 为准。",
              "已存在范围分类时复核其当前版本，不能按整页或角色标签扩大排除，也不能把未决项自动恢复。存在不能复制进全文快照的记录时，停止使用普通全量快照包，改由项目适配器提供仅允许原文及定位型交接；不能把引用型索引冒充完整全文。", "",
              "## 文件与编辑规则", "",
              ("- [translations.csv](translations.csv)：只编辑 translation_draft、translation_second、translation_final；保留全部行，id 和原始 offset 不可改。源身份及基线保存在 batch.json。" if minimal else
               "- [translations.csv](translations.csv)：只编辑 translation、decision、comment。保留全部行和固定列，尤其 ID、原文、场景、原值与指纹。"),
              "- [full-context.json](full-context.json)：全部已提供原文、现有译文、完整术语表和分支／控制上下文。执行者按任务需要使用；显式全文阅读要求另行记录。",
              "- [batch.json](batch.json)：批次身份、基线和回写目标；不要修改。",
              "- [scan.json](scan.json)：缺项、疑似项、锁定／覆盖层阻塞及排除清单；不要修改。",
              "- HANDOFF.md 及项目补充说明均有指纹绑定；需要修改交接要求时重新导出新批次。"]
    if minimal:
        lines.append("- [decisions.json](decisions.json)：仅编辑各 ID 的 decision、comment；保留 batch_id、全部 ID 和记录集合。返回时与最小 CSV 放在同一目录；采用决定不放进五列 CSV。")
    if "notes_source" in info:
        lines.append("- [project-notes.md](project-notes.md)：本项目提供的背景、用语和待核对事项。它不替代提取、范围或审校证据。")
    else:
        lines.append("- 未提供额外项目说明；不要从文件名猜测角色设定、剧情或已有审核结论。")
    lines += ["", "decision 使用 pending（待处理）、accept（采用）或 skip（本次不采用）。新导出行默认 pending。未处理行不能删除；同原文或残留假名仅是疑似项，姓名、引用和批准术语可能合法保留。", "",
              "## 翻译与校对", "",
              "自主安排阅读与复核，结合场景、分支、说话人、术语和控制效果覆盖本次交付。初翻与校对均以忠实、可靠、准确为首要标准，不改变事实、否定、数量或人物关系，不擅自消除歧义。允许的注释明确标为译者增补，不冒充源文事实；不确定项写入 comment 并保持 pending。控制符与变量绑定由结构层和已选映射处理。"]
    if settings:
        lines += ["", "导出时运行设置（仍需遵守当前会话的实际选择）：", ""]
        lines += [f"- {code(key)} = {code(json.dumps(value, ensure_ascii=False))}" for key, value in settings.items()]
    else:
        lines += ["", "本批未附运行配置快照。复用项目已经明确的目标语言、编码和代理／校对选择，不能从本说明推断已经选择跳过校对或启用代理。"]
    if settings.get("skip_second_pass_and_review") is True:
        lines += ["", "所选流程跳过复译和语义校对，仍执行静态检查。采用初稿时标注 draft-only/unreviewed，不填写虚假的已读或审校完成记录。"]
    else:
        lines += ["", "审校依据当前原文／终稿指纹、覆盖范围、质量结论与未决事项。执行者自主选择方法；子代理许可不等于独立审校要求。实际方法与执行者如实记录，修改后的文本重新绑定结论。"]
        for key, description in (("require_two_pass", "执行并记录两遍翻译／复核"),
                                 ("require_independent_review", "由不同于翻译者的审阅者完成复核"),
                                 ("require_full_read", "阅读全文与完整术语，记录 full_read_context 路径、哈希和真实阅读状态")):
            if settings.get(key):
                lines.append("- 本批明确要求：" + description + "。")
    review_step = ("2. 按所选跳过校对流程完成静态检查，采用的初稿保留 draft-only/unreviewed；不补造语义校对记录。" if settings.get("skip_second_pass_and_review") is True else
                   "2. 按项目选择执行校对时，按需用 review-context 准备上下文，记录当前文本的审校范围与结论；只将明确采用的行设为 accept。")
    lines += ["", "## 返回与回写", "",
              ("1. 返回同批次的五列 translations.csv 和 decisions.json，保留全部行；有审校时一并返回真实账本及其引用的上下文证据。" if minimal else
               "1. 在同一批次的 translations.csv 中填写候选和逐条决定，保留未处理行；有审校时一并返回真实账本及其引用的上下文证据。"),
              review_step,
              "3. 使用当前主清单、当前术语表和原顺序覆盖层运行 import --check。源、术语、覆盖层或待写行基线变化时停止并协调，不手工改指纹。",
              "4. 预检通过后执行 import。只应用 accept；pending/skip 保持主线，其他行的新修改保留。同批同结果可幂等重入。",
              "5. 回写后重新扫描漏译、核对当前审校指纹、字库、编码和容量，并更新总控产物与受影响的下游证据。", "",
              "以下在本批次目录执行，先把占位路径替换为本项目的实际路径。配置执行追加 --config，可选提供 --confirmation；有覆盖层时逐个追加同序 --overrides：", "", "```sh"]
    if settings.get("require_full_read") is True:
        lines.append('python "<技能目录>/translate-pc98-text/scripts/translation_gaps.py" review-context --manifest "<当前主清单>" --terminology "<当前术语表>" --batch . --csv translations.csv --out candidate-review-context.json')
    lines += [
              'python "<技能目录>/translate-pc98-text/scripts/translation_gaps.py" import --manifest "<当前主清单>" --terminology "<当前术语表>" --batch . --csv translations.csv --check',
              'python "<技能目录>/translate-pc98-text/scripts/translation_gaps.py" import --manifest "<当前主清单>" --terminology "<当前术语表>" --batch . --csv translations.csv', "```", "",
              "生成交接文件不执行翻译、不发送给外部服务，也不修改主线。未经实际执行的审校和原生运行验证保持未验证状态。", ""]
    return "\n".join(lines).encode("utf-8")


def verify(folder, info, digest):
    if not isinstance(info, dict) or info.get("format") != HANDOFF_FORMAT:
        raise ValueError("unsupported project handoff metadata")
    documents = info.get("documents")
    if not isinstance(documents, dict) or not {"HANDOFF.md", "scan.json"} <= documents.keys() or set(documents) - {"HANDOFF.md", "scan.json", "project-notes.md"}:
        raise ValueError("project handoff document set differs")
    for name, expected in documents.items():
        if digest((Path(folder) / name).read_bytes()) != expected:
            raise ValueError("project handoff document changed: " + name)
