---
name: rebuild-pc98-images
description: "解码、核查并写回 PC-98 索引色图像，完整保留调色板、透明色索引、图层关系与屏幕坐标，提供逐像素比对与引擎解码校验。"
---

# PC-98 索引图像解码与写回

1. 确认素材在游戏里的尺寸、调色板、透明色、平面顺序和封包位置。原件只读。
2. 先做无修改往返，核对像素索引、调色板和显示结果。格式不明时按[实际绘制路径](references/native-images.md)追查。
3. 在目标区域改字。保留原格式、索引和透明规则，输出到新路径。
4. 索引色 PNG 用 `python scripts/indexed_compare.py original.png rebuilt.png --out-dir work/image-comparison`。退出码 1 表示有差异，2 表示输入有误。
5. 看[差异报告](references/comparison-contract.md)，确认修改区域外没有误伤，再从成品重读并复核封包容量。

格式不明或想交叉核对 ALD 时，可选用 [GARbro 只读工具](references/garbro.md) 列目录、按编号导出或生成 PNG。仅此命令需要 pythonnet 和本地 GARbro。

处理 DRI、ALD、VSP、PMS、QNT、ZL 时看 [AliceSoft 格式](references/alicesoft-formats.md)。涉及重压时看[压缩工具](../game-compression-codecs/SKILL.md)。

沿用[已确认的项目设置](../pc98-runtime/USAGE.md#agent-首读范围)。需要改参数时查[本技能选项](references/options.md)。
