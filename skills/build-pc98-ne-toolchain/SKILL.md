---
name: build-pc98-ne-toolchain
description: "分析 PC-98 Windows 3.x（Win16）的 NE 格式 EXE/DLL/FON，提取资源与内嵌字符串候选，核查段重定位与二进制补丁，适配 GDI 字库并排查运行兼容问题，支持 DOS／Win16 双版本共用剧本。"
---

# PC-98 Windows 3.x（NE）工具链

1. 先运行 `python scripts/ne_tool.py inspect --input ORIGINAL.EXE --output work/ne-info.json`。只对确认的 Windows NE 继续。磁盘镜像先提取文件。
2. 用 `extract-resources`、`export-strings` 导出标准资源。再查程序内嵌字符串、自定义资源和外部脚本，记录每条来源。
3. 按[段表与寻址规则](references/ne-layout.md)核对段、重定位和资源对齐。保护模式 selector 不能按实模式段地址换算。
4. 确认[绘制路径与字库](references/win16-consumers.md)，按[资源命令](references/commands-and-rebuild.md)测试无修改往返，再写回真实译文。
5. 输出到新文件，用 `audit-relocations`、`audit-patch` 和[补丁核查说明](references/ne-code-patch-audit.md)核对修改范围。

需要扩段时看[扩展工具](references/extend.md)，双版本看[对应关系](references/dual-runtime-localization.md)，启动或音画异常看[运行诊断](references/win16-runtime-diagnostics.md)。

沿用[已确认的项目设置](../pc98-runtime/USAGE.md#agent-首读范围)。需要改参数时查[本技能选项](references/options.md)。
