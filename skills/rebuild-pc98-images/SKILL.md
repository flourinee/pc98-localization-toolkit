---
name: rebuild-pc98-images
description: "恢复和回插 PC-98 索引图像，保留调色板、透明色、图层和坐标，比较像素并验证原生解码。"
---

# PC-98 图像重建

## 执行契约

按[首读范围](../pc98-runtime/USAGE.md#agent-首读范围)复用已确认项，按需查[选项](references/options.md)。先定位受影响的资源编号和调色板，再核对对应格式。

依据实际加载器恢复索引图片、压缩流和绘制元数据。新逆向使用 [PC-98 IDA 逆向](../reverse-pc98-ida/SKILL.md)；已验证的编解码继续由项目适配器实现。

图像内文字也是全游戏原文的一部分。按[完整提取前置条件](../build-pc98-text-toolchain/references/full-extraction-gate.md)保留原资源、文字定位、哈希及核实后的原文记录；全量提取未完成前，图片文字翻译、润色、校对和译文绘制／回插全部标记 blocked。

先确认 `extract_cg`：`true` 时安排 CG 提取与导出，`false` 时不额外导出 CG，但可按任务比较或回插已有素材。`allow_runtime_checks=false` 时保留离线解码、回插往返、索引／调色板／透明色／像素检查，跳过启动游戏或模拟器的动态验证。

## 无损编辑与回插

单条资源的导出与重建见 [AliceSoft CLI](references/alicesoft-formats.md#单条资源命令行)。

- 导出原始尺寸、像素索引、调色板及来源、透明索引、图层、坐标、条目索引和标志；共享调色板与运行时着色须单独记录。
- 拒绝不支持的几何、颜色精度或 alpha，不静默量化。保留未修改条目的压缩原字节；重建所有已确认的长度、索引和偏移。
- 回插后执行离线解码和逐像素比较，动态检查启用时再核对原生解码输出及内存边界。
- 原生解码和越界检查属于本模块；运行时叠图、调色板、显示页及自然场景交给 [调试](../debug-pc98-dosbox-x/SKILL.md)。
- 读 [原生图像方法与案例](references/native-images.md)。其中异常输入、数量和地址保持原版本限定，不能成为宽松的通用边界。

## 比较工具

`scripts/indexed_compare.py` 对两张保留调色板的 P 模式图片分别比较索引、RGB 调色板、透明索引和可见 RGBA，并生成预览及报告：

```powershell
python scripts/indexed_compare.py original.png rebuilt.png --out-dir work/image-comparison
```

退出码 0 表示一致，1 表示存在差异，2 表示参数或输入错误。共享的 `Frame` 和 `compare_frames` 也供四平面显存比较使用。几何变换与部分透明度由项目适配器处理。详见[比较接口](references/comparison-contract.md)。

保留原生验证报告、变更区域可读性、周边未改像素和实际容量结果。最终构建交给 [发行版模块](../build-pc98-release/SKILL.md)。

原始资源和驱动保持只读；重建结果写入新文件，并保留输入哈希。压缩层按需使用 [通用压缩技能](../game-compression-codecs/SKILL.md) 的真实解码语义、原生验证与容量规则。

## 相关工具

DRI、ALD、VSP、PMS、QNT 和索引 ZL 的读写接口与限制见[原生格式](references/alicesoft-formats.md)。
