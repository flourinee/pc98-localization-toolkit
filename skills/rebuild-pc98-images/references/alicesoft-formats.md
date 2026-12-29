# AliceSoft 资源的离线读写

同包多项修改可调用 `archive.rebuild_checked([(index, payload), ...], reopen)`。DRI 使用 `read_dri`，ALD 用与读取时相同的磁盘号及选项构造 `reopen`。方法拒绝重复物理索引，合并后只回读一次，核对每个条目的元数据和内容，再返回完整归档字节。由调用方保护所有输入并暂存发布。

这些 Python API 位于 `skills/pc98-runtime/pc98_toolkit/formats/`，纯 Python 路径仅用标准库。
安装后的应用可将 `<安装位置>/pc98-runtime` 加入模块搜索路径。工具直接接收
`bytes`，调用者负责确定游戏版本、文件用途和输出路径。不会按资源内部文件名写盘。

## 单条资源命令行

在技能目录执行。省略导出和替换参数时只报告摘要，归档省略索引时只报告条目数。

~~~powershell
python scripts/alicesoft_tool.py ACG.DAT --archive dri
python scripts/alicesoft_tool.py ACG.DAT --archive dri --index 1 --format vsp --export work
python scripts/alicesoft_tool.py ACG.DAT --archive dri --index 1 --format vsp --replace work --out changed.dat
~~~

物理编号从 0 开始，ALD 使用 --archive ald 和 --disk 指定逻辑映射盘号。
独立图像省略 --archive 与 --index。raw 原样导出 payload.bin，zl 导出 image.bmp，
vsp、pms、qnt 按下文 Raster 的布局导出非空的 pixels.bin、palette.bin 和 alpha.bin。
保持 info.json 与各平面的尺寸不变，编辑后使用同一源文件重建。输出必须为新路径。
支持 --config 和 --show-options。--allow-empty-table 默认关闭。

## 组合使用

```python
from pc98_toolkit.formats.archives import read_dri
from pc98_toolkit.formats.vsp import decode_vsp, encode_vsp

def rebuild_picture(archive_bytes, physical_index, edit):
    archive = read_dri(archive_bytes)
    original = archive.payload(physical_index)
    image = edit(decode_vsp(original))
    encoded = encode_vsp(image, template=original)
    rebuilt = archive.rebuild({physical_index: encoded})
    if decode_vsp(read_dri(rebuilt).payload(physical_index)) != image:
        raise ValueError("image readback differs")
    return rebuilt
```

`read_dri(data)` 解析一基 16 位扇区指针，条目按物理顺序从 0 编号，常见的第 0 项为索引。
`payload()` 返回整个扇区范围，保留尾部对齐字节。替换时不足 256 字节的部分补零。
`read_ald(data, disk=1)` 解析小端 24 位扇区表和跨盘逻辑映射。
`Entry.logical_ids` 是该物理条目在指定盘上的一基逻辑编号元组，可能含多个别名。
`Entry.name` 按 CP932 解码，`Entry.timestamp` 保留原始无符号整数。
ALD 的 `payload()` 只返回声明的有效载荷，回封会更新载荷长度，保留额外文件头、
映射表、未编辑条目及尾部数据。两种格式均用 `archive.rebuild({}) == data` 验证无编辑往返。
仅支持原位替换条目内容及其必要的扇区重排，不增删条目。引擎另行持有的引用由项目适配器校验。

DRI 内嵌 ZL 使用 `decode_zl(archive.resource(index))`。仅当识别出 ZL4/ZL8、
声明长度恰好占用当前扇区数且尾部全零时才切除填充，独立文件和 ALD 仍按原长校验。
已确认链接表由其他卷提供时可显式传 `allow_empty_table=True`。仅允许前两指针相等，
DRI 保留不可写的空第 0 项，ALD 不推测逻辑编号。物理条目仍须正序且有独立空间。
索引依据见 [DRI](https://github.com/kichikuou/system3-sdl2/blob/7c107ac24f489fd2d3e8c125a731270aec64a610/src/sys/dri.cpp)
及 [ALD](https://github.com/kichikuou/xsys35c/blob/9a1cc2f09d4afdf7616bd884e36dba8342f4fa1b/common/ald.c) 的读取逻辑。

## 图像

`Raster(width, height, depth, pixels, x=0, y=0, palette=b"", alpha=b"", bank=0)`
的坐标单位为像素，像素按从上到下、从左到右排列。可用 `dataclasses.replace`
替换字段。调色板为 RGB 三元组串，透明索引由项目确认。每幅图最多 16,777,216 个像素。

| 模块 | 函数 | 支持范围 |
| --- | --- | --- |
| `vsp` | `decode_vsp`、`encode_vsp` | 四平面、640×480 范围内的独立矩形。每像素一个 0–15 索引，16 色分量为 17 的倍数。左缘和宽度须按 8 像素对齐。按 [System 3](https://github.com/kichikuou/system3-sdl2/blob/7c107ac24f489fd2d3e8c125a731270aec64a610/src/sys/ags_vsp.cpp) 将首列前缓冲清零，未写平面依赖报错。另可读写 flag=1 的 [旧式 PMS8](https://github.com/kichikuou/system3-sdl2/blob/7c107ac24f489fd2d3e8c125a731270aec64a610/src/sys/ags_pms.cpp)，此时右下角为包含端点的像素坐标，编码须提供同类模板。 |
| `pms` | `decode_pms`、`encode_pms` | [v1/v2](https://github.com/kichikuou/xsys35c/blob/9a1cc2f09d4afdf7616bd884e36dba8342f4fa1b/tools/pms.c) 索引 8 位或小端 RGB565 原字，16 位可含独立 8 位 alpha。识别行复制、重复对、斜向引用和共享高位包。编辑时按模板保留掩码、透明索引、扩展头与尾部注释。 |
| `qnt` | `decode_qnt`、`encode_qnt` | RGB24 或纯 8 位遮罩（pixels 为空），[alpha 通道](https://github.com/nunuhara/libsys4/blob/5fdced55735778bb5d5856041930dbbc70daba2d/src/qnt.c) 按偶数宽高写入，兼容旧版连续行，读取版本 0–2 的长度及头字段，颜色按 2×2 平面排列并处理差分预测。编辑后输出 v0。 |
| `zl` | `decode_zl`、`encode_zl` | ZL4/ZL8 与未压缩索引 BMP 字节串之间转换。校验声明长度、调色板空间及解压上限，不改变 BMP 内部方向。 |

编码器传入 `template=原始字节` 时，无编辑会保留原始压缩数据及填充。修改时写出
相应格式的标准头和确定性包序列。VSP 可复制整列或已写平面，PMS 可复用前两行的相同区间，两者都支持重复对和单色游程。
压缩体积可能变化，请检查游戏缓冲区、目录和磁盘容量。QNT、ZL 解压会拒绝截断、
尾随第二个压缩流及超限数据。不能用像素相同代替实机坐标、调色板银行或图层合成验证。

## 测试

`python -B -m unittest discover -s tests -p "test_alice*.py"` 仅使用手工构造的
头、控制字节、索引、RGB565、透明度和固定随机种子生成的数据。包含逻辑别名、
目录填满、扇区溢出、畸形长度、外部状态依赖、奇数宽高及重新解码等用例。
