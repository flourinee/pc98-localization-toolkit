# Recipe 与中性字块输出

## Recipe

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

`raster_mode=mono` 使用 Pillow/FreeType 的 `getmask2(mode="1", anchor="la")`，对应 CINEMA 小字的原生单色渲染；它本身不能证明任意轮廓字体的任意字号都是原生点阵，故必须提供字号依据。`strict` 使用 `mode="L"` 并拒绝任何非 0/255 像素，适合已验证的二值 strike。两者均不进行后续缩放、阈值化或裁墨点。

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

最大累计画布面积为 16,777,216 像素。安全边界属于这个工具的资源限制，可按实际需要修改工具；不代表游戏容量。

`center` 起点取 `(目标宽 - advance总宽)//2`；奇数剩余像素多留在右／下侧。最终墨点位置为画布起点＋逐字 advance＋原 bearing＋显式字格偏移。不把墨点包围盒当作新的原点。

## 输出与验证

- `canvases/<id>.png`：原始像素尺寸的单色 PNG，黑色为墨点、白色为空白，无插值。
- `tiles/<id>.bin`：按字块从左到右、从上到下；每块内部逐行，从左到右 MSB-first，1为墨点。每行独立补足整字节，行尾空位为0。**PC-98 左半16行再右半16行等布局需另外转换。**
- `component.json`：字体来源、字号、Pillow版本、文字、排版参数、每个源掩码与 bearing、逐字位置、墨点包围盒、字块偏移和哈希、完整画布哈希。字符掩码以01行串保存，便于不依赖字体文件核对切片。
- `recipe.json`：原 recipe 的重建副本，字体路径改为绝对路径以保留可复现入口。
- `board.html`：离线查看原尺寸与放大图、字块边界、每行起点、格宽与墨点留白。只显示画布结果，不模拟游戏描边、显存层和调用者坐标。
- `verification.json`：重新从字块解码并核对完整画布及逐字原掩码的结果。

`verify` 不只是比较哈希：按 recipe 重新放置保存的源字形，核对每字位置与全画布；再重新拼接字块并逐像素比较。它不重新打开字体验证源 strike，也不证明引擎识别这些字块；原字体和原生引擎验证是另外的证据层。

码值分配、去重、连续六块分配、保留槽和脚本控制指令属于上层适配器。未经适配不能直接把 `.bin` 覆盖 ROM 或把字块索引当游戏字符编码。
