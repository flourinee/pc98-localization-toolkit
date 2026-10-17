# 命令与可逆回插

命令示例假定相对本技能目录运行；配置化执行需追加已确认的项目配置和确认记录。所有输出必须是新路径，原始文件始终只读。

## 识别与资源导出

`inspect --input ORIGINAL.EXE --output info.json` 输出签名、源哈希、NE 头、段、fixup 原字段、入口、导入模块、名称和 Windows 资源。非 NE 的 MZ/PE/LE/LX 只分类，不伪造资源解析。资源名称保留原字节，只有 ASCII 名称直接解码。

`extract-resources --input ORIGINAL.EXE --out-dir resources` 使用 `resource-00000.bin` 这样的稳定宿主名，不把任意资源名称当路径。manifest.json 保存资源身份、文件偏移、长度、flags 和哈希。原始资源数据未经转码；导出不是格式解码或可达性证明。

## STRINGTABLE 清单

```sh
python scripts/ne_tool.py export-strings --input ORIGINAL.EXE --encoding cp932 --output strings.json
python scripts/ne_tool.py rebuild-strings --input ORIGINAL.EXE --manifest strings.json --output ROUNDTRIP.EXE
```

JSON 的 `source_sha256`、`source_bytes`、`source_encoding` 与 `source_view_sha256` 绑定基线及解码视图。改变源编码应重新导出，不直接编辑既有视图。每条记录有稳定 `id`、`resource_key`、`slot`、数值块对应的 `string_id`、`raw_hex`、源哈希和原文。16 个槽完整导出，包括空槽。

只编辑 `translation` 和需要时的 `clear`：null、空字符串或缺失 translation 都保留原字节。清空原来的非空字符串必须明确 `clear: true`。不要把未读、未译、受限或条件字符串填成空白后当作完成。

重建必须提供完整 ID 集；重复、增删、源内容或不可变字段变化都会拒绝。未修改槽直接复制原字节，避免 CP932 多对一解码重新编码破坏原始身份。用原文件和空清单回插应逐字节相同。

```sh
python scripts/ne_tool.py rebuild-strings --input ORIGINAL.EXE --manifest strings.json --target-encoding cp936 --output TRANSLATED.EXE
```

目标编码由项目选择，示例不表示已适配 GBK 字体和 DBCS 扫描器。编码后的单串不得超过 255 字节。

## 容量、追加与验证

默认 `in-place` 仅在旧内容及连续零填充范围内改写；未解释的非零尾部保持原位置。资源不够大时会明确失败，不覆盖相邻资源或段。

只有已确认标准 NE 资源加载路径、原文件尾部无必须保持的语义、源格式支持增长后，选择 `--allocation append`。工具将不足容量的 RT_STRING 追加至原 EOF 之后，使用资源对齐，更新该条目的两个 u16 对齐单位字段。原资源字节仍保留在原处，其他资源/段不搬迁。未知 EOF 用途不能以该开关代替分析。

alias/重叠、与段或 fixup 相交、非零 checksum、迭代段和需要移动未知非零尾部的修改均拒绝。该工具不会修复这些条件，也不把已有段自动放大至更大的内存模型。

重建后再次解析，核对段/入口/模块、资源 ID/flags、每个目标负载与未改字节，输出 `OUTPUT.report.json`。这仍是静态验证；字体显示、Windows 资源加载、菜单布局和剧情路线按当前运行开关另行取证。
