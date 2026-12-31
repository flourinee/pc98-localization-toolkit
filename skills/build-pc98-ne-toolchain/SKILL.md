---
name: build-pc98-ne-toolchain
description: "分析 PC-98 Windows 3.x（Win16）的 NE 格式 EXE/DLL/FON，提取资源与内嵌字符串候选，核查段重定位与二进制补丁，适配 GDI 字库并排查运行兼容问题，支持 DOS／Win16 双版本共用剧本。"
---

# PC-98 Windows 3.x（NE）工具链

本模块根据可执行文件 MZ 头指向的二级签名、段表和资源表识别并处理 16 位 Windows NE 文件；目标机器硬件架构、Windows 版本、加载方式与宿主兼容层仍需结合具体游戏文件确认。

## 工作流程

本技能负责提取与写回当前目标版本的 Win16 NE 原生文本，并把文件哈希与文本覆盖情况汇总到整个工程；全游戏的提取完整性核查统一参照[全游戏提取核查说明](../build-pc98-text-toolchain/references/full-extraction-gate.md)（注意标准 `RT_STRING` 资源往往只是文本来源之一）。

日常配置与协作规则见[协作流程与配置说明](../pc98-runtime/USAGE.md)和[选项说明](references/options.md)，字符编码以游戏实际代码为准，不要直接套用宿主机当前的 Windows 默认代码页。

1. 如果原始输入是 HDI/FDI 磁盘镜像，先用 [`build-pc98-disk-toolchain`](../build-pc98-disk-toolchain/SKILL.md) 提取出盘内的 `EXE`、`DLL` 和 `FON` 文件并记录原始哈希（已有校验过的提取目录可直接复用）。
2. 运行 `ne_tool.py inspect` 查看 MZ 头中的 `e_lfanew` 及二级头部签名：遇到纯 DOS MZ、Win32 PE、LE/LX、OS/2 NE 或未知目标系统的文件时如实分类记录，不要强行按 Windows NE 资源表解析。
   如果同一张盘里既有 DOS 启动程序又有 Windows NE 程序，先按任务范围梳理两套版本的启动入口、共用剧本资源和各自显示路径。需要双版本同时汉化时请看[双版本与共用资源说明](references/dual-runtime-localization.md)，不要测完其中一个入口就当作两套版本都已验证通过。
3. Windows NE 的段表、入口表、导入模块、段重定位项和资源偏移按[NE 格式与寻址说明](references/ne-layout.md)解读。记录地址时务必标清是“文件字节偏移”、“NE 段号:段内偏移”还是运行时保护模式 `selector:offset`——绝不能把保护模式 selector 当成实模式段基址左移 4 位来算线性地址。
4. 标准 Windows 资源先用本模块命令导出；如果游戏对白放在自定义资源块、外部脚本文件或压缩包里，配合 [`reverse-pc98-ida`](../reverse-pc98-ida/SKILL.md) 和 [`build-pc98-text-toolchain`](../build-pc98-text-toolchain/SKILL.md) 追踪实际的读取代码。排查界面文本时别漏掉菜单、对话框模板、自绘按钮标签以及写死在代码／数据段里的提示语。
   排查漏翻界面词条时，可用 `scan-native-strings` 扫描以 `\0` 结尾的字符串候选（留意全角空格、全角英数和半角假名混排）；但扫描完成只代表拿到了候选列表，不代表全游戏原文提取已经完整收口，详见[Win16 运行诊断](references/win16-runtime-diagnostics.md#原生界面漏文与编码)。
5. 将整理好的 NE 文本交给 [`translate-pc98-text`](../translate-pc98-text/SKILL.md) 翻译校对，同时完整保留资源块 ID、字符串编号、菜单快捷键（如 `(&F)`）、格式化占位符和原始字节。
6. 参照 [Win16 绘制路径与字库说明](references/win16-consumers.md) 区分标准 `USER`/`GDI` 绘制与游戏自绘画布，分别确认编码、字体名称和半角／全角字宽规则（同一个 NE 程序里，顶部系统菜单与主游戏窗口可能采用不同编码；Windows GDI 字体与裸 DOS CGROM 字库也需要分开准备）。
7. 按[命令与写回说明](references/commands-and-rebuild.md)将译文生成到新的可执行文件；菜单、对话框和代码段定长字符串槽位由具备逆向依据的项目适配器写回。生成后重新解析资源表，核对各段内容、重定位表和未修改区域是否完好，再把最终 EXE/DLL 哈希交给 [`build-pc98-release`](../build-pc98-release/SKILL.md) 完成镜像打包、补丁制作与总体验收。
8. 需要给普通 Win16 代码段或数据段扩容时，先确认所有调用点、调用约定以及文件尾部没有挂载附加数据，再用[段扩展工具](references/extend.md)生成新文件与审计报告。凡是改动了机器指令、调用目标或重定位项的二进制补丁，先看[代码补丁检查说明](references/ne-code-patch-audit.md)：用 `audit-relocations` 列出各段重定位位置，再用 `audit-patch` 核对实际修改的字节区间与重定位变化是否与补丁清单一致（这两个检查命令只做离线核对，既不会修改 EXE，也不能代替运行时 ABI 和 DLL 导入验证）。
9. 遇到游戏卡死、音画不同步或现代兼容层（如 winevdm / OTVDM）运行异常时，先读 [Win16 运行诊断](references/win16-runtime-diagnostics.md)，确认当前测试的到底是哪份可执行文件、由哪条启动链拉起；时钟中断、消息循环和 MCI 音频测试在已有运行许可范围内进行。《Only You》Win16 版的实测参数与兼容绕过方案记录在[专项案例](references/only-you-win16-case-study.md)中，仅供同类排查参考，不要当作通用默认补丁照搬到其他游戏。

## 命令行工具

脚本基于 Python 3.11+ 标准库运行，不会在后台启动被测 EXE 或模拟器：

```sh
python scripts/ne_tool.py inspect --input ORIGINAL.EXE --output work/ne-info.json
python scripts/ne_tool.py extract-resources --input ORIGINAL.EXE --out-dir work/ne-resources
python scripts/ne_tool.py export-strings --input ORIGINAL.EXE --encoding cp932 --output work/strings.json
python scripts/ne_tool.py rebuild-strings --input ORIGINAL.EXE --manifest work/strings.json --output work/ROUNDTRIP.EXE
python scripts/ne_tool.py scan-native-strings --input ORIGINAL.EXE --encoding cp932 --output work/native-candidates.json
python scripts/ne_tool.py audit-relocations --input ORIGINAL.EXE --output work/relocations.json
python scripts/ne_tool.py audit-patch --input ORIGINAL.EXE --patched MODIFIED.EXE --manifest work/patch.json --output work/patch-audit.json
```

所有命令都支持通过 `--config` 读取默认配置，命令行显式参数优先级更高；详细参数见[命令与写回说明](references/commands-and-rebuild.md)。不改任何译文直接运行 `rebuild-strings` 时，输出文件必须与原始输入逐字节完全一致。

目前内置的 `rebuild-strings` 仅改写标准 Windows NE `RT_STRING` 字符串表：默认在原资源块及已确认的对齐零填充空间内原地更新，超出原槽容量即报错拒绝；只有在确认程序使用标准资源加载器且文件末尾没有依赖固定偏移的附加数据后，才可显式选用 `append` 模式把增大的资源块追加到文件末尾并更新资源目录偏移（它不是通用 NE 链接器，不会自动移动代码／数据段或改写菜单与对话框模板）。

非标准自定义资源、压缩／迭代段（iterated segments）、多个资源目录项共用同一段数据的别名情况、未知文件尾附加块或需要改动段内重定位表的场景，请编写项目专用适配器处理并标明限制，不要硬套默认写回逻辑。

## 注意事项与验证边界

- 原始 EXE/DLL/FON 保持只读，输出路径不能覆盖原文件；译文留空时默认保留原文原字节，确实需要把非空条目改成空串时须显式标记 `clear: true`。
- NE 的资源对齐移位（resource shift）与段对齐移位（segment shift）可能不同，必须分开计算；Win16 `RT_STRING` 的长度前缀记录的是**编码后的字节数**，不要套用 Win32 PE 的 UTF-16 字符数规则。
- 写回后需分别核查磁盘存储字节、DBCS 双字节前导码识别、屏幕字宽推进与实际字体字形——不要把单字节字符一概当成半角宽度，也不要用离线字体预览代替 GDI16 实机窗口渲染。
- 离线重读和不改文本的往返测试只能证明文件结构没写坏；实机验证需记录具体的 Windows 版本、系统代码页、所挂字库、模拟器或兼容层环境以及最终 EXE/DLL 哈希（在现代宿主兼容层上跑通的结果只代表该兼容层，不自动代表原版 PC-98 Windows 3.1 环境）。
- 当 `allow_runtime_checks=false` 时，只执行上述离线结构与字节核对，不启动 Windows 虚拟机、兼容层或模拟器，并在交付说明中将窗口显示、剧情分支与存读档实测列为待验证。
