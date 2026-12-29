# Windows NE 段扩展

先确认给定版本允许在 EOF 后追加，目标段按段表加载，入口处覆盖了完整指令，且程序不会依赖被改段的物理文件位置。工具只处理有文件实体的普通 Windows NE 段。重定位审计必须能展开全部原始站点。自动数据段、初始栈段、迭代段和带非零 NE 校验和的文件暂不支持。每次可扩展一个段，再次处理时需绑定上一步产物的 SHA-256。

```sh
python scripts/ne_extend.py --input original.ne --plan extension.json --out-dir work/extension
python scripts/ne_tool.py audit-patch --input original.ne --patched work/extension/extended.ne --manifest work/extension/manifest.json --output work/check.json
```

下面的合成例子表示将第一段的四个 NOP 改成调用新子程序。使用实际文件的哈希、已核对的指令和偏移代替示例值。若项目另有独立的调用入口，省略 `hook` 即可。

```json
{
  "format": "pc98-ne-extension-v1",
  "source_sha256": "替换为源文件的 SHA-256",
  "reason": "合成案例设置 AX 后返回",
  "segment": 1,
  "operations": [["mov", "ax", 42], ["ret"]],
  "hook": {"op": "call", "offset": 2, "before_hex": "90909090"}
}
```

段号、已有导入模块索引从 1 开始。段内字节偏移从 0 开始。所有数值均为 JSON 整数。段载荷先补零到已声明的最小分配量，再追加新内容。重建后最长 65,536 字节。钩子可选 `call` 或 `jmp`，占用至少三个原始字节，多余空间用 NOP 填充，不能覆盖重定位站点。

| 指令 | 参数 |
|---|---|
| `hex` | 十六进制字符串。独立数据段仅允许此项和 `ptr_far` |
| `mov` | 16 位通用寄存器小写名称和 0..65535 的常量 |
| `ret`、`retf`、`nop`、`pushf`、`popf` | 无 |
| `call`、`jmp` | 同段目标偏移 |
| `ptr_far` | 追加指向已有实体段的 16:16 远指针。参数为段号和段内偏移，自动声明非加性重定位，不生成调用指令 |
| `call_far` | 已有段号和代码偏移 |
| `call_import` | 已有模块索引和非零导出序号 |

远调用自动声明 16:16 重定位。结果写入 `extended.ne`、`manifest.json`、`audit.json`，保留原文件实体和其他段的地址。审计检查新旧字节与重定位声明。项目仍须验证目标指令边界、裸字节语义、DLL 导出、寄存器与栈平衡，并单独记录真实加载测试。
