---
name: build-pc98-text-toolchain
description: "生成 PC-98 文本主清单与可编辑 CSV，提供无损脚本提取与项目适配器写回；可根据逆向整理的指令规格生成静态解释器，校验跳转指针、控制指令和中文编码冲突。"
---

# PC-98 文本提取、排版与写回工具链

1. 确认游戏版本、引擎和原件哈希。镜像先交给[磁盘工具](../build-pc98-disk-toolchain/SKILL.md)，Win16 程序先看 [NE 工具](../build-pc98-ne-toolchain/SKILL.md)。
2. 没有规则时先[查引擎读取代码](../reverse-pc98-ida/SKILL.md)。已有草稿就跑 `python scripts/static_interpreter.py triage --spec work/op-spec.json --input-dir work/scripts --glob "**/*.BIN" --output work/triage.json`。先查影响文件最多的组。
3. 用已核实的解析器逐字节提取。[主清单](references/manifest-v2.md)记录稳定 ID、原文、控制参数和未知区间的 raw_hex。原样重建须与原件逐字节相同。
4. 按[提取范围](references/full-extraction-gate.md)核对脚本、界面和动态文本。交给翻译者前[分离控制符](references/extractor-packer-contract.md#text-and-control-separation)，保留结构映射。
5. 写回前检查码表、保留字节和各级容量。变长时按[重定位规则](references/static-interpreter.md)核对跨页目标。未修改的控制与未知字节原样保留。
6. 从成品重新读出脚本，用 `scripts/audit_ops.py` 核验[实际字节、控制顺序和跳转目标](references/op-static-audit.md)。

查路线用[状态探索](references/state-exploration.md)。排版用[整屏预览](references/layout-editor.md)，必须使用真实文本。五列表见[导入规则](references/minimal-csv.md)，特殊封包见[最终文件读回](references/consumer-aware-rebuilding.md)。

沿用[已确认的项目设置](../pc98-runtime/USAGE.md#agent-首读范围)。需要改参数时查[本技能选项](references/options.md)。
