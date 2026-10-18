---
name: rebuild-pc98-images
description: "恢复和回插 PC-98 索引图像，保留调色板、透明色、图层和坐标，比较像素并验证原生解码。"
---

# PC-98 图像重建


## 第一步：确认本次运行选项

先读[本技能选项](references/options.md)和[配置用法](../pc98-runtime/USAGE.md)，确定本次 actions、有效参数及 plan/profile 覆盖值。复用当前会话已明确的选择；其余相关选项集中询问一次，明确后再执行。默认模板不是用户确认，未启用功能的选项无需询问。

用本技能的 [config/defaults.json](config/defaults.json) 建立项目配置，以 show 核对并保存真实选择的确认记录。脚本执行传 --config 与 --confirmation；只读准备可先做。配置或计划变化时只补充受影响的未确认选择，匹配的共享技能沿用结果。原字节、控制语义等数据保真检查始终保留；由开关跳过的语义或动态检查明确记录为未完成。

依据实际加载器恢复索引图片、压缩流和绘制元数据。新逆向使用 [PC-98 IDA 逆向](../reverse-pc98-ida/SKILL.md)；已验证的编解码继续由项目适配器实现。

图像内文字也是全游戏原文的一部分。按[完整提取前置条件](../build-pc98-text-toolchain/references/full-extraction-gate.md)保留原资源、文字定位、哈希及核实后的原文记录；全量提取未完成前，图片文字翻译、润色、校对和译文绘制／回插全部标记 blocked。原图提取、解码、文字盘点和无编辑验证可以继续，不能以“只改图片”为由先翻译。

先确认 `extract_cg`。true 才安排 CG 提取与导出，调用项目提取器前用配置工具 `check-action --action export` 核对条件；false 时不额外导出 CG，但可按任务比较或回插已有素材。`allow_runtime_checks=false` 保留离线解码、回插往返、索引／调色板／透明色／像素检查，跳过实际启动游戏或原生消费者的验证并如实标记未验证。

## 无损编辑与回插

- 导出原始尺寸、像素索引、调色板及来源、透明索引、图层、坐标、条目索引和标志；共享调色板与运行时着色须单独记录。
- 拒绝不支持的几何、颜色精度或 alpha，不静默量化。保留未修改条目的压缩原字节；重建所有已确认的长度、索引和偏移。
- 回插后立即进行离线解码；允许动态检查时再比较实际原生解码器输出及内存边界。关闭动态检查时保留这一证据缺口；同源 Python 编解码相互通过不足以证明原生兼容。
- 原生解码和越界检查属于本模块；运行时叠图、调色板、显示页及自然场景交给 [调试](../debug-pc98-dosbox-x/SKILL.md)。
- 读 [原生图像方法与案例](references/native-images.md)。其中异常输入、数量和地址保持原版本限定，不能成为宽松的通用边界。

## 比较工具

`scripts/indexed_compare.py` 对两张保留调色板的 P 模式图片分别比较索引、RGB 调色板、透明索引和可见 RGBA，并生成预览及报告：

```powershell
python scripts/indexed_compare.py original.png rebuilt.png --out-dir work/image-comparison
```

相同为退出码 0，存在差异为 2，无效输入为错误。共享核心 `Frame / compare_frames` 也供调试模块的已验证四平面解码器使用。不同几何、部分 alpha 和未经声明的对齐不自动转换。读 [比较接口](references/comparison-contract.md)。

保留原生验证报告、变更区域可读性、周边未改像素和实际容量结果。最终构建交给 [发行版模块](../build-pc98-release/SKILL.md)。

原始资源和驱动保持只读；重建结果写入新文件，并保留输入哈希。压缩层按需使用 [通用压缩技能](../game-compression-codecs/SKILL.md) 的真实解码语义、原生验证与容量规则。
