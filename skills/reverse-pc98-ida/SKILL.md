---
name: reverse-pc98-ida
description: "对 PC-98 游戏引擎进行 IDA 逆向分析、脱壳、脚本解释器与绘制路径梳理，产出带具体地址和原文件哈希依据的操作码规格；实机对照配合调试模块完成。"
---

# PC-98 游戏引擎逆向分析

1. 核对原件哈希和 [IDA 数据库](../ida-mcp-reverse/SKILL.md)。镜像先[提取文件](../build-pc98-disk-toolchain/SKILL.md)，Windows 3.x 程序先[确认 NE 类型](../build-pc98-ne-toolchain/SKILL.md)。
2. 从实际读入脚本的位置跟到指令分发循环。记录判断顺序、参数宽度、字节序、分支基址和函数地址。
3. 写入[指令规格](../build-pc98-text-toolchain/references/static-interpreter.md)。未识别的字节标为 unknown，知道长度但不懂效果的指令标为 unresolved。
4. 用文本工具的 `static_interpreter.py triage` 按文件找首次失步。回到 IDA 核对高频样本，补规则后再扫一遍。
5. 验证无修改往返和变长跳转。分开记录[代码依据、实际执行结果](references/consumers-and-native-evidence.md)和仍待证实的推断。

查画面与计时异常时对比[事件轨迹](references/event-trace-schema.md)，加载器、字库与封包问题看[引擎分析步骤](references/pc98-engine-method.md)。

沿用[已确认的项目设置](../pc98-runtime/USAGE.md#agent-首读范围)。需要改参数时查[本技能选项](references/options.md)。
