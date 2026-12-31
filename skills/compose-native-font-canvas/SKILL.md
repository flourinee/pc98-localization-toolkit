---
name: compose-native-font-canvas
description: 用 FontCanvas 离线绘制、修改和导出像素画，导入静态图片或像素矩阵，与原生点阵文字分层合成，保留 RGBA 或显式转成 1bpp 字块。支持长姓名、菜单标签、图标、像素网格、字距与切片验证。游戏码表、原生容器和渲染补丁交给对应字体工具链。
---

# FontCanvas 字体与像素画板

1. 确认游戏里的实际像素尺寸、字块排列和透明规则。打开离线[画板](assets/canvas-board.html)，新建透明画布或导入图片、像素矩阵、配方。
2. 画笔用 B，橡皮用 E，填充用 G，吸色用 I。按原尺寸检查笔画、边界和透明度。默认保留 RGBA，只有明确需要单色时才选 1bpp 并确认阈值。
3. 关闭页面前保存配方。画板会将手绘内容合成一个 RGBA 图层，需要可编辑文字时保留独立的文字配方。
4. 用 `python scripts/font_canvas.py build --recipe work/font-canvas.json --out work/font-canvas-build` 生成字块。
5. 用 `python scripts/font_canvas.py verify --component work/font-canvas-build/component.json` 检查切片拼回后的像素和透明度。写入游戏时再按目标平台验证码表、容器与真实画面。

参数看[配方格式](references/recipe-and-output.md)和[像素画示例](assets/pixel-art.json)。涉及长姓名和自定义姓名回退时查[排版与交付](references/lettering.md)。

PC-98 项目沿用[已确认的范围和运行设置](../pc98-runtime/USAGE.md)。关闭动态验证时只做离线文件检查。
