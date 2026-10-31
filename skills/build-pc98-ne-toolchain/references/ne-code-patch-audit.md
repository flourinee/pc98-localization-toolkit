# NE 重定位与声明补丁审计

本页适用于指令、调用、导入和重定位改动。工具读取文件并输出新报告，不生成代码、不回写 EXE/DLL，不启动运行环境。原有资源重建边界见 [命令与回插](commands-and-rebuild.md)。

## 展开重定位

```sh
python scripts/ne_tool.py audit-relocations --input ORIGINAL.EXE --output work/relocations.json
```

审计遍历所有文件有载荷的普通段，不能只处理第一个代码段。支持的源类型为 low-byte、selector、16:16 pointer、offset16、16:32 pointer 和 offset32。目标支持内部段、内部入口序号、导入序号和导入名称。

- 非 additive 记录沿段内的 u16 源链接展开，以 FFFF 终止。校验链循环、源宽度、链接读取宽度及不同记录的重复/重叠位置。low-byte 目标的链接在文件中仍需两个字节。
- additive 记录只有一个源位置，保留按源类型宽度读取的原始加数；不能把该操作数当成下一条链地址。
- 内部目标解析实际段/入口；selector-only 类型不使用目标 offset 字段。导入模块与名称只在对应表边界内解析，序号必须非零。
- 迭代段、未知类型/标志、OS fixup 和物理段别名等明确报告为未支持，不能返回完整审计通过。

`sites` 的每个元素含段号、段内源位置、文件偏移、宽度、目标、additive 标志、原加数及来源记录原字节。`target` 使用原始模块/符号名称字节，而非假定某个 Win32 同名 API 或 ordinal。

`ok=true` 表示当前文件的重定位结构和符号引用在已支持范围内可解释；没有加载依赖 DLL 检查其导出，`import_exports_verified` 和 `runtime_verified` 始终为 false。

## 补丁声明

```sh
python scripts/ne_tool.py audit-patch --input ORIGINAL.EXE --patched MODIFIED.EXE --manifest work/patch.json --output work/patch-audit.json
```

清单格式为 `pc98-ne-patch-audit-v1`，固定五个顶层字段：

```json
{
  "format": "pc98-ne-patch-audit-v1",
  "source_sha256": "填入原文件的完整SHA256",
  "patched_sha256": "填入修改文件的完整SHA256",
  "byte_changes": [],
  "relocation_changes": []
}
```

两个空数组只能在两份文件完全相同且重定位可核验时通过。每个字节变化项须包含：

```json
{
  "offset": 1024,
  "before_hex": "9090",
  "after_hex": "eb00",
  "reason": "项目已核实的改动目的；此字节示例不是通用补丁"
}
```

字节项按文件偏移严格递增、不重叠、前后内容必须不同；逐项核验原字节和结果字节后，还要比较整份文件。通常为等长覆盖；只允许最后一项在 EOF 追加或移除尾部，不支持用这种清单描述中间插入/删除。重定位链链接字、表重排和 UI 槽的改动同样必须声明。

每个重定位变化项包含 `segment`、`source_offset`、`before`、`after`、`reason`。`before/after` 为新增/删除时可分别用 null，其余采用报告 `sites` 的四字段语义投影：

```json
{
  "source_type": 3,
  "additive": false,
  "target": {
    "kind": "import-ordinal",
    "module_raw_hex": "55534552",
    "ordinal": 13
  },
  "addend_hex": null
}
```

此处模块/序号仅展示格式，必须按目标依赖恢复。`target.kind` 的完整字段为：

| kind | 其他字段 |
|---|---|
| internal-segment | segment、offset |
| internal-entry | ordinal、segment、offset |
| import-ordinal | module_raw_hex、ordinal |
| import-name | module_raw_hex、name_raw_hex |

selector-only 的 `offset` 是 null。名称和 additive 的 `addend_hex` 使用无空格小写十六进制，加数长度等于源宽度；非 additive 的 `addend_hex` 是 null。

比较按“段号＋段内源位置”进行，忽略表项顺序及链链接的排列。目标或原加数变化、新增/删除源位置必须恰好匹配声明；多余、重复、错误或漏掉的声明均拒绝。因此合法的表重排可以通过，但把 API 调用换成另一个序号不能伪装为重排。

清单应来自经审查的修改设计及预期指令。事后枚举所有实际差异再全部加入清单，只能证明文件可复现，不能充当修改已获批准或实现正确的证明。工具不会自动把差异转成批准清单。

## 报告和返回码

新命令沿用 `--config`、`--confirmation`、`--show-options`；所有输入（包括修改文件和清单）受 `max_file_bytes` 限制，报告必须是区别于所有输入的新路径。运行开关为 false 时仍可离线审计。报告写入前重新检查输入未变化。

| 返回码 | 含义 |
|---|---|
| 0 | 所选候选扫描完成，或所选静态审计通过；不表示翻译、ABI 或运行通过 |
| 1 | 已写报告，但扫描受限、重定位未支持/有错误，或补丁不符合声明 |
| 2 | 输入、哈希、清单、配置或输出路径无效；不得按成功处理 |

补丁报告的 `scope` 固定为 `declared-bytes-and-relocation-semantics-only`。`abi_review.status=not-verified`、`runtime_verified=false` 不随 `ok` 改变。非零 checksum、未知尾部用途、设备驱动行为和实际代码语义也不由声明字节证明；需要相应项目证据。

## 16 位指令与 ABI 核验

在原始代码、汇编输出、最终回插文件三个层次核验指令。汇编器接受源码不代表其生成的操作数宽度符合 Win16：本次使用的 Keystone 在 16 位模式下，某些 `call`、`ret` 和立即数 `push` 写法会生成带 66 前缀的 32 位操作。

不要一律禁止 66 前缀。DWORD 参数、32 位计时计算可以合法使用它；需要检查的是每个调用点的协议：

- near/far CALL 与 RET/RETF 的返回地址宽度、栈平衡和清理字节数。
- FAR PASCAL 参数次序、16 位句柄和 DWORD 参数的实际宽度；DX:AX 返回值的组合与错误码使用。
- DS 自动数据段、BP 标记、寄存器保存以及原消费者是否允许重入。
- 移动或删除远调用后，重定位是否落在新的操作数字段；不能把旧链接字留在新指令中。

这些检查可借助匹配版本的反汇编工具，但当前审计器不内置反汇编器或 ABI 证明器，不能仅凭声明中的说明文字把 ABI 标为通过。

组合字体、UI 和运行修复时，对最终文件逐项复核。比较修补范围外的代码与导入目标；表记录数量变化不一定是错误，实际源位置/目标变化才需要解释。通用工具不直接采用项目中的“固定第一段”“下一段固定偏移”等简化编辑算法。

## 回归

```sh
python -B -m unittest discover -s tests -v
```

测试使用合成 NE 文件，覆盖区域边界、全角文字、链循环/重叠、加数、无效目标、表重排、未声明代码变化、旧四命令和配置化离线执行。真实项目文件可以另行只读回归，不能把受版权保护的游戏二进制或测试存档塞入技能测试目录。
