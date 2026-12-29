# FontCanvas 配方与字块输出

## v2 像素画与图文混排

在技能目录下试用 [13×11 像素的机器人](../assets/pixel-art.json)，无需字体文件。

```powershell
python scripts/font_canvas.py build --recipe assets/pixel-art.json --out work/robot
python scripts/font_canvas.py verify --component work/robot/component.json
```

打开 `work/robot/board.html` 可以编辑构建结果。也可直接打开[离线画板](../assets/canvas-board.html)，选择新建或导入。建议使用支持 `ImageDecoder` 和 `CompressionStream` 的 Chrome 或 Edge。图片解码不受支持时，用命令行构建后打开生成的画板。

下例把一张不超过 23×15 的图片放在左上角，右下区域再叠放一个半透明图标。路径相对于配方所在目录。只有文字图层需要顶层 `fonts`。

```json
{
  "format": "native-font-canvas-recipe-v2",
  "entries": [{
    "id": "badge",
    "width": 23, "height": 15,
    "tile_width": 8, "tile_height": 8,
    "layers": [
      {"image": "badge.png"},
      {"x": 18, "y": 10, "rows": [".*.", "***", ".*."],
       "palette": {".": "#00000000", "*": "#FFE080CC"}}
    ]
  }]
}
```

画布宽和高各为 1..4096，所有条目合计最多 16,777,216 像素。切片宽和高各为 1..64。标识符规则同 v1。画布从透明背景开始，`layers` 至少一个，按数组顺序由底向上做标准 Alpha 合成。图层保持原始大小，不自动缩放、裁剪或重采样。第一层原样复制，包括完全透明像素的 RGB 值。

每个图层选择以下一种来源。前三种使用整数 `x`、`y` 指定左上角，默认均为 0，整层必须放得下。

| 来源 | 规则 |
|---|---|
| `image` | 静态 PNG、BMP、GIF、WebP 的文件路径。可填 `sha256` 锁定原件，构建自动在副本中记录绝对路径和哈希。动画与 16 位通道 PNG 会报错。保留解码后的 RGBA8，不保留原调色板索引。 |
| `rows` | 每行一个等长字符串，`palette` 将单字符映射到 `#RRGGBB` 或 `#RRGGBBAA`。省略调色板时，`0` 透明，`1` 黑色。 |
| `rgba_base64` | 另给图层 `width`、`height`。从上到下逐行、行内从左到右，每像素依次 R、G、B、A 四字节，未预乘，整体编码为 Base64。 |
| `text` | 同时给出 `font`，使用下文 v1 字体定义及排版字段。可用 `color` 指定颜色，默认黑色。以整幅画布排版，用 `align`、`valign` 和 `offset_x`、`offset_y` 定位。 |

例如在 `layers` 末尾添加 `{"text":"开始","font":"small12","color":"#FFCC44","advance":12,"align":"left","offset_x":4}`，并按下文配置 `small12` 和足够宽的画布。图层之间允许覆盖，单层内部仍检查字形碰撞。

### v2 输出

- `canvases/<id>.png` 保持画布尺寸与 RGBA8 像素。`tiles/<id>.bin` 为 RGBA8 字块，块顺序从左到右、从上到下，块内逐行存放 RGBA 四字节。右侧、底部不满一块时按透明黑补齐，例如 13×11 切 8×8 得到四块，共 1024 字节。
- 在条目内**显式添加** `"mono": {}` 才同时生成 `tiles/<id>.1bpp.bin`。默认 `min_alpha=1`、`threshold=127`、`invert=false`。当 A ≥ `min_alpha` 且 `299R + 587G + 114B ≤ 1000 × threshold` 时取墨。`invert=true` 将亮度判定改为大于，透明和补齐像素仍为空白。最低 Alpha 范围为 1..255，亮度阈值为 0..255。打包位序与 v1 相同。
- `component.json` 记录图层、原件数据、字形掩码、合成位置和各项哈希。`verify` 只用组件内的来源重放合成，比较 PNG、彩色切片及可选单色切片，包括补齐内容。发布组件前检查内含原件的许可。`recipe.json` 保留可编辑的分层配方，再次构建时仍需原件。
- 画板导出 PNG 与字块只使用画布像素，不包含背景和网格。“保存配方”只保存当前条目的合成像素、切片尺寸和已启用的单色参数。可重新导入这份单层配方，也可以导入上面的单幅机器人矩阵示例。多条目、多图层、外部文件或文字排版配方由命令行构建。切换条目会保留编辑，关闭页面会丢弃未保存的修改。

## v1 原生文字配方

路径相对 recipe 所在目录解析，或使用绝对路径。先计算实际字体哈希，再填写 recipe；禁止填写通配哈希。

```json
{
  "format": "native-font-canvas-recipe-v1",
  "fonts": {
    "small12": {
      "path": "fonts/Cubic_11.woff2",
      "sha256": "填写该源文件的64位SHA256",
      "size_px": 12,
      "raster_mode": "mono",
      "native_size_evidence": "项目已验证的12px点阵；来源与验证记录路径",
      "license": "OFL-1.1"
    }
  },
  "entries": [{
    "id": "title",
    "text": "欢迎来到电影之家",
    "font": "small12",
    "width": 96,
    "height": 16,
    "tile_width": 16,
    "tile_height": 16,
    "advance": 12,
    "line_height": 12,
    "align": "center",
    "valign": "center"
  }]
}
```

`raster_mode=mono` 使用 Pillow/FreeType 的 `getmask2(mode="1", anchor="la")`，对应 CINEMA 小字的原生单色渲染，需附原生字号依据。`strict` 使用 `mode="L"` 并拒绝任何非 0/255 像素，适合已验证的二值 strike。两者均不进行后续缩放、阈值化或裁墨点。

| 字段 | 规则 |
|---|---|
| `id` | 唯一 ASCII 名，字母开头，后续字母／数字／下划线／连字符，最多64字符；大小写不重复 |
| `text` | 完整绘制文字；显式 `\n` 分行，无自动折行；空格保留字距；其它控制字符拒绝 |
| `width` / `height` | 1..2048／1..512；能被对应 tile 尺寸整除 |
| `tile_width` / `tile_height` | 1..64；来自目标引擎，不能依据字体文件名猜测 |
| `advance` | 可选正整数；省略时使用源字形的整数 advance，逐字符记录 |
| `line_height` | 正整数，默认源字号；行高不足导致墨点重叠时会报错 |
| `align` | `left` / `center` / `right`，默认 `center`，按各行 advance 总宽对齐 |
| `valign` | `top` / `center` / `bottom`，默认 `center`，按行数×行高对齐 |
| `offset_x` / `offset_y` | 在整行／整块起点上添加整数偏移，默认0；墨点不能越界 |
| `glyph_offset_x` / `glyph_offset_y` | 显式的字格内放置偏移，默认0；不改写字体返回的 bearing |
| `allow_ink_overlap` | 默认 false；仅在已核实的有意叠字时开启，仍记录碰撞像素数 |

累计画布面积上限为 16,777,216 像素。另按游戏容器计算实际容量。

`center` 起点取 `(目标宽 - advance总宽)//2`；奇数剩余像素多留在右／下侧。最终墨点位置为画布起点＋逐字 advance＋原 bearing＋显式字格偏移。不把墨点包围盒当作新的原点。

### v1 输出与验证

- `canvases/<id>.png`：原始像素尺寸的单色 PNG，黑色为墨点、白色为空白，无插值。
- `tiles/<id>.bin`：按字块从左到右、从上到下；每块内部逐行，从左到右 MSB-first，1为墨点。每行独立补足整字节，行尾空位为0。**PC-98 左半16行再右半16行等布局需另外转换。**
- `component.json`：字体来源、字号、Pillow版本、文字、排版参数、每个源掩码与 bearing、逐字位置、墨点包围盒、字块偏移和哈希、完整画布哈希。字符掩码以01行串保存，便于不依赖字体文件核对切片。
- `recipe.json`：原 recipe 的重建副本，字体路径改为绝对路径以保留可复现入口。
- `board.html`：离线编辑合成结果，查看原尺寸与放大图、字块边界、原始行起点、格宽与墨点留白。可勾选 1bpp 导出单色字块，画板保存的配方采用 v2。

`verify` 在标准输出返回结果。它验证源字形掩码哈希、bearing 和 advance，按 recipe 重排字形，核对各字位置和画布，再拼接字块逐像素比较。源字体 strike 和引擎加载分别核验。

码值分配、去重、连续六块分配、保留槽和脚本控制指令属于上层适配器。未经适配不能直接把 `.bin` 覆盖 ROM 或把字块索引当游戏字符编码。
