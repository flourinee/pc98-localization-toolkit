---
name: build-pc98-ne-toolchain
description: "分析 PC-98 Windows 3.x／Win16 的 NE EXE/DLL/FON，提取资源与原生文字候选，审计重定位和代码补丁，适配 GDI 字库并诊断运行兼容性；支持 DOS／NE 共用脚本。普通 DOS MZ、PE 和 NEC 机型名称不等于 NE 格式。"
---

# PC-98 Windows NE 工具链

这是 PC-98 汉化工具链的 Windows/Win16 分支。NE 是程序格式，PC-98 是目标平台；单凭 NE 头不能证明硬件平台。Win95 后 PE 成为主流，但仍可能通过兼容机制运行 NE，不能只按操作系统年份或 EXE 后缀分流。

## 选择执行路径

本模块遵循[全游戏原文提取前置条件](../build-pc98-text-toolchain/references/full-extraction-gate.md)：只导出 RT_STRING、只提取共用脚本或只核对一个版本均不能解除翻译阻塞。完整覆盖所有目标版本的原生 UI、固定提示、自绘文字和外部资源前，术语译名、初翻、复译、校对、补译及翻译回写一律 blocked；继续原文提取、消费者分析和原样重建验证。

先读取 [运行选项](references/options.md)，复用总控已选动作、编码、输出形式及 `allow_runtime_checks`。只读识别可先做；编码和平台以项目证据确定，不套用宿主 Windows 的代码页。

1. 输入为 HDI/FDI 时，先由 [磁盘工具链](../build-pc98-disk-toolchain/SKILL.md) 提取实际 EXE/DLL/FON，保留原镜像和文件哈希。已有已验证提取结果直接复用。
2. 用 `ne_tool.py inspect` 检查 MZ 的 `e_lfanew` 和实际二级签名。DOS MZ、PE、LE/LX、OS/2 NE、未知 target OS 分别记录，不能强制套用 Windows NE 资源布局。
   同目录存在 DOS 与 NE 入口时，先按用户范围列出各版本的启动器、EXE/DLL、共用资源和显示路径。需要同时支持时读 [双版本与共用资源](references/dual-runtime-localization.md)，不能把一个入口的检查结果当作两个版本的验证。
3. Windows NE 的段、入口、导入、重定位及资源偏移按 [格式与地址](references/ne-layout.md) 解释。地址必须注明文件偏移、NE 段号:段内偏移，或运行时 selector:offset；不能把 selector 当实模式 segment 左移四位。
4. 标准资源先用本技能导出。正文若在自定义资源、外部脚本或压缩块中，使用 [逆向](../reverse-pc98-ida/SKILL.md) 和 [文本工具链](../build-pc98-text-toolchain/SKILL.md) 建立消费者证明。覆盖清单还应包括菜单、对话框、自绘标签及 EXE/DLL 内固定提示；扫描出的字串只是候选，不能自动当作完整剧本。
   排查漏文时用 `scan-native-strings` 补充有界 NUL 字串候选，注意全角空格、全角拉丁字符和混合编码；`scan_completed` 不表示完整原文提取通过。具体边界见 [运行诊断](references/win16-runtime-diagnostics.md#原生界面漏文与编码)。
5. 翻译、两遍审校及后续内容问题记录统一交给 [PC-98 翻译](../translate-pc98-text/SKILL.md)。NE 资源条目 ID、字符串 ID、快捷键、格式参数及原始编码字节都应保留。
6. 按 [Win16 消费者与字库](references/win16-consumers.md) 定位 USER/GDI 或自绘路径，逐项指定编码、字体和显示宽度规则。同一 NE 文件的窗口菜单与游戏画布可以使用不同编码；Windows GDI 字体与裸 DOS CGROM 分开适配。
7. 按 [命令与回插](references/commands-and-rebuild.md) 重建到新文件；菜单、对话框和固定槽由有消费者证据的项目适配器处理。重新解析资源，比较段内容、重定位和未编辑区域。组合字体与 UI 补丁后，报告绑定最终 EXE/DLL 哈希；磁盘回插、安装/恢复、许可及最终验收交给 [构建发行版](../build-pc98-release/SKILL.md)。
8. 涉及指令、调用或 fixup 改动时，读 [代码补丁审计](references/ne-code-patch-audit.md)，用 `audit-relocations` 展开各段源位置，再以 `audit-patch` 核验独立声明的字节及目标变化。两者不修改程序，也不自动证明 ABI、导入 DLL 导出或运行行为正确。
9. 用户报告卡死、音画漂移或兼容层问题时，先读 [运行诊断](references/win16-runtime-diagnostics.md)，锁定实际游玩副本、启动链和证据环境；定时、消息泵及 MCI 的运行检查沿用已有授权。Only You 的已验证参数与保护性绕过见 [案例](references/only-you-win16-case-study.md)，不作为其他游戏的默认补丁。

## 可直接使用的工具

Python 3.11+，仅用标准库；工具本身不启动目标程序或模拟器。

```sh
python scripts/ne_tool.py inspect --input ORIGINAL.EXE --output work/ne-info.json
python scripts/ne_tool.py extract-resources --input ORIGINAL.EXE --out-dir work/ne-resources
python scripts/ne_tool.py export-strings --input ORIGINAL.EXE --encoding cp932 --output work/strings.json
python scripts/ne_tool.py rebuild-strings --input ORIGINAL.EXE --manifest work/strings.json --output work/ROUNDTRIP.EXE
python scripts/ne_tool.py scan-native-strings --input ORIGINAL.EXE --encoding cp932 --output work/native-candidates.json
python scripts/ne_tool.py audit-relocations --input ORIGINAL.EXE --output work/relocations.json
python scripts/ne_tool.py audit-patch --input ORIGINAL.EXE --patched MODIFIED.EXE --manifest work/patch.json --output work/patch-audit.json
```

技能执行追加 `--config` 和 `--confirmation`。以上只是路径用法；选项继承与完整示例见 [命令与回插](references/commands-and-rebuild.md)。无修改回插必须与原文件逐字节一致。

当前构建器仅修改已证实的 Windows NE `RT_STRING`。默认利用原资源槽及已验证零填充；增长超限就拒绝。`append` 仅在确认标准资源加载器、文件末尾用途及分配限制后选择，保留原段位置，只追加资源并修改对应资源目录的偏移/长度。它不是通用 NE 链接器，不会扩大代码/数据段、修复未知 checksum 或改写菜单/对话框模板。

三个新增命令仅生成离线报告。候选扫描不解码菜单/对话框模板；重定位审计不生成修补指令；补丁审计只核对声明及符号目标。返回码、清单格式及测试入口见 [代码补丁审计](references/ne-code-patch-audit.md)。

非标准资源、迭代段、资源别名/重叠、未知 trailer 或需改段重定位的修改，转为项目适配器并明确缺口，不能默默绕过。

## 验证边界

- 原始文件只读；新输出不得覆盖源或已有结果。空译文保留原字节，清空非空资源需显式逐条声明。
- 资源对齐和段对齐分别计算；长度前缀按**编码后字节数**检查，不能照搬 PE 的 UTF-16 STRINGTABLE。
- 分别检查存储字节、DBCS/转换表消费、字格推进和字体覆盖；不能把单字节编码一律当半字格，也不能用字体离线预览代替 GDI16 显示验证。
- 静态回读与空回插只能证明格式及保留性。按目标环境记录 Windows 版本、语言/代码页、字库、模拟器或兼容层及最终文件哈希。目标为 PC-98 Windows 时须有匹配客体证据；用户选择现代宿主兼容层时，其运行结果只覆盖该环境。
- 沿用 `allow_runtime_checks=false` 时，只做离线检查，不启动 Windows 客体、原生消费者或模拟器；把加载、排版、分支和存读档检查列为未完成。
