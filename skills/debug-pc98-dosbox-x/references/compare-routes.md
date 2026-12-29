# 跨模拟器检查点核对

先在两侧使用同一构建、同一初始状态和操作序列。分别记录模拟器版本、配置、剧本与字库摘要、保存状态及检查点。DOSBox-X 可使用已有 `run_probe.py` 独立采集，NP21/W 可通过项目诊断程序导出相同的图形页、调色板和语义事件。也可从任一侧提取无边框、无缩放、完全不透明的 640×400 PNG。使用同一渲染平面和同一帧时机。若一侧显示叠加文字层，另一侧只导出绘图显存，则需要先统一采集范围。

每个清单中的 `checkpoint`、`build`、`initial_state` 都是项目提供的身份标签，建议用已验收的动作序列、构建清单和存档摘要绑定。工具要求两端标签和 `scope` 一致。正常路线使用 `natural`，诊断入口使用 `diagnostic`。工具核对每个采集文件的 SHA-256，不能独立证明标签声明。路径相对于各自清单所在目录，不越出目录，每个输入证据限 16 MiB。

```json
{
  "format": "pc98-route-capture-v1",
  "engine": "dosbox-x",
  "scope": "diagnostic",
  "checkpoint": "before-menu",
  "build": "构建清单摘要",
  "initial_state": "初始状态摘要",
  "trace": {"path":"events.json","sha256":"替换为文件摘要"},
  "vram": {"path":"CGVRAM.BIN","sha256":"替换为文件摘要"},
  "palette": {"path":"CGPAL.BIN","sha256":"替换为文件摘要"},
  "palette_format": "brg4-planar"
}
```

另一侧把 `engine` 改为 `np21w`。若使用 PNG，删除 `vram`、`palette`、`palette_format` 三项并添加 `"png":{"path":"frame.png","sha256":"替换为文件摘要"}`。VRAM 按 4 × 0x8000 字节的四平面顺序读取，48 字节调色板可选 `brg4-planar` 或 `rgb8-interleaved`。事件文件使用带 `ok: true` 和非空 `events` 数组的[语义事件记录](../../reverse-pc98-ida/references/event-trace-schema.md)，两端事件字段需一致。

```sh
python scripts/compare_routes.py dx/capture.json np/capture.json --report work/pair.json
```

比较包括全部可见 RGB 像素以及按顺序执行的事件。默认沿用事件比较器的忽略字段，可用 `--compare-text` 与 `--compare-addresses` 进行严格复核。报告保留像素差异数、闭区间包围框、首个不同事件下标及输入身份。退出码 0 表示一致，1 表示差异，2 表示输入或配置错误。若还需索引色、不可见像素或原始调色板差异，请用两份原始显存调用 `compare_vram.py`。档案比较不启动模拟器。

## 分层证据

- 可在两端各加 `"text_vram":{"path":"TEXT.BIN","sha256":"替换为文件摘要","layout":"项目已验证的页、范围与排列标识"}`。两端均须提供、标识和非零字节数一致。单独精确比较这些文本显存字节，包含项目选择保留的属性和填充，不推断最终字形。
- 两张 PNG 可显式设置 `--rgb-tolerance 2`，各通道最大差值为 2 时视为通过。`visible_rgb` 始终保留精确差异，`outside_tolerance` 报告超限像素。含图形显存的对照拒绝非零容差。事件和文本显存无颜色容差。
- `--ignore-field` 可重复，按字段名递归忽略事件字段。`--config` 对应 `ignore_fields`、`base_ignored_fields`、`rgb_tolerance`。报告列出实际忽略项。
