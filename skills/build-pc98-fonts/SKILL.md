---
name: build-pc98-fonts
description: "为 PC-98 游戏分配无冲突的自定义码表，从多来源字体生成点阵并打包为模拟器外挂字库或游戏内置字库，验证字模像素、保留码位与姓名绘制；字体源码包整理交给发行模块。"
---

# PC-98 中文字库构建

1. 确认目标是模拟器字库还是[游戏内置字库](references/embedded-fonts.md)。核实字形尺寸、位序、保留槽和游戏的取字方式。
2. 用 `scripts/collect_effective_chars.py` 从实际采用的文本收字，补齐菜单、动态姓名、图像文字和保留的原字。排除控制码。
3. 用 `assets/common/fontmap_tool.py build-map` 扩充码表。保持旧码位稳定，检查引擎保留字节与碰撞。
4. 按[字源和构建参数](references/multi-source-fonts.md)生成点阵，写入目标容器。重新读取，检查覆盖、极性和保留区。
5. 验证游戏实际取字和显示结果。向发行方交付字源哈希、许可和构建参数。混入游戏原字的本地字库单独保存。

命令示例见[构建与检查](references/build-commands.md)。长姓名和模拟器差异看[取字说明](references/native-names-and-emulator-fonts.md)。

沿用[已确认的项目设置](../pc98-runtime/USAGE.md#agent-首读范围)。需要改参数时查[本技能选项](references/options.md)。
