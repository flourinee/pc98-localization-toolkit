---
name: rebuild-pc98-images
description: "解码、核查并写回 PC-98 索引色图像，完整保留调色板、透明色索引、图层关系与屏幕坐标，提供逐像素比对与引擎解码校验。"
---

# PC-98 索引图像解码与写回

## 使用前准备

按[协作流程说明](../pc98-runtime/USAGE.md#agent-首读范围)沿用已确认的项目配置，具体参数见[选项说明](references/options.md)。动手前先定位要修改的图片资源编号和配套调色板来源，再核对具体封装格式。

所有索引色图片、压缩数据流和贴图坐标都必须按照游戏实际加载代码的行为来解析与写回；遇到未知格式先转交 [`reverse-pc98-ida`](../reverse-pc98-ida/SKILL.md) 查清解码逻辑，已确认无误的私有格式由项目适配器读写。

注意**画在图片里的标题、按钮和演出文字同样属于全游戏原文的一部分**：需按[全游戏提取核查说明](../build-pc98-text-toolchain/references/full-extraction-gate.md)登记原图哈希、文字所在图号／坐标和核实后的原文抄录；在全游戏原文清点收口之前，不要抢先开始改图嵌字。

开工时先确认 `extract_cg` 开关：设为 `true` 时将整套 CG 批量导出纳入任务；设为 `false` 时不做全量 CG 导出，但仍可按汉化需要对目标 UI 图或标题图做解码、比对与写回。当 `allow_runtime_checks=false` 时，执行离线解码、无修改重打包校验以及像素索引／调色板／透明色核对，跳过启动模拟器抓屏的动态测试。

## 无损改图与写回原则

常见 AliceSoft 格式单张资源的导出与重打包命令见 [AliceSoft 格式命令行说明](references/alicesoft-formats.md#单条资源命令行)：

- 导出时完整保留原图宽高、像素调色板索引、调色板数值与来源、透明色槽位、图层顺序、屏幕起始坐标、封包条目编号与标志位；跨多张图共用的外部调色板或运行时动态变色逻辑要单独记清楚。
- 遇到尺寸不符、位深超限、多出预期外的半透明 Alpha 通道或颜色数超出调色板时直接报错拒绝，**绝不偷偷做自动减色抖动（quantization）**。封包里未修改的图片条目直接原样保留原始压缩字节，只重压改动过的条目并同步更新全部长度、目录索引和偏移表。
- 写回封包后再离线完整解码一遍，与目标改图逐像素比对；允许动态测试时，进模拟器或离线探针进一步核对原引擎解码结果和显存／缓冲区边界（运行时多层叠图、动态调色板渐变与实机场景抓屏交由 [`debug-pc98-dosbox-x`](../debug-pc98-dosbox-x/SKILL.md) 配合验证）。
- 《CINEMA》等项目的实机图像排查经验见[原生图像方法与案例](references/native-images.md)（文档中记录的特殊畸形帧、条目数和内存地址仅对应原游戏特定版本，不要当成所有游戏的通用放行标准）。

## 索引色图片比对工具

`scripts/indexed_compare.py` 针对两张保留了调色板的 `P` 模式（索引色）PNG，分别对比像素索引值、RGB 调色板表、透明色索引以及最终合成出的可见 RGBA 画面，并输出差异预览图与 JSON 报告：

```powershell
python scripts/indexed_compare.py original.png rebuilt.png --out-dir work/image-comparison
```

退出码约定：`0` 表示完全一致，`1` 表示存在差异，`2` 表示参数或输入图片格式错误。底层共用的 `Frame` 与 `compare_frames` 也被四平面显存比对工具直接调用；详细报告字段见[图像比对报告说明](references/comparison-contract.md)。

阶段交接时保留好比对报告、改字区域清晰度检查、周边未改区域零误伤证明以及重打包后的体积变化，交由 [`build-pc98-release`](../build-pc98-release/SKILL.md) 纳入整包构建。原始图片封包始终保持只读，新文件写入独立路径；涉及底层压缩流重压时配合 [`game-compression-codecs`](../game-compression-codecs/SKILL.md) 核查解码兼容性与容量。

## 内置支持的常见格式

`DRI`、`ALD`、`VSP`、`PMS`、`QNT` 及索引色 `ZL` 的读写命令与格式限制见 [AliceSoft 图像与封包格式说明](references/alicesoft-formats.md)。
