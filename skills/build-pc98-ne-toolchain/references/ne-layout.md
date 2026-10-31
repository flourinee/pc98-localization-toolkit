# NE 格式与地址约定

`MZ` 只证明 DOS 头存在。先以文件偏移 `0x3C` 的 u32 `e_lfanew` 定位二级签名；普通 DOS 程序可能没有有效二级头。`NE`、`PE\0\0`、`LE`、`LX` 是不同路径，不能修改后缀或仅替换签名来转换。

NE 头为 64 字节。下列偏移相对于 NE 头，数值为小端：

| 偏移 | 字段/单位 |
|---|---|
| 04 / 06 | 入口表的相对偏移 / 字节长度 |
| 08 | 校验字段；非零时需先恢复算法，工具拒绝修改 |
| 0C / 0E | 模块 flags / 自动数据段索引 |
| 14 / 16 | 初始 IP / CS 段号 |
| 18 / 1A | 初始 SP / SS 段号 |
| 1C / 1E | 段数量 / 模块引用数量 |
| 20 | 非驻留名称表的字节长度 |
| 22 / 24 / 26 / 28 / 2A | 段表、资源表、驻留名称、模块引用、导入名称的相对偏移 |
| 2C | 非驻留名称表的**文件绝对偏移** |
| 32 | 段对齐 shift；零按 NE 的默认 9 处理 |
| 34 / 36 / 37 | 资源段数 / target OS / 其他 flags |
| 3E | 预期 Windows 版本 |

target OS=2 为 Windows，4 为 Windows/386；1 为 OS/2。未确认的 target OS 不按 Windows 资源表读写。工具不根据此字段推断 PC-98 与 IBM PC。

## 段、入口及重定位

每个段表记录 8 字节：文件位置单位数、编码长度、flags、最小分配。非零文件位置乘以段对齐单位得到文件偏移；位置零是无文件负载的段。长度或最小分配字段零表示 64 KiB，不能误认为空段。

`flags & 0x0008` 表示迭代数据；不能用展开后的概念长度直接定位压缩负载末尾或重定位表。当前工具仅报告此类段并拒绝资源写回，具体解码交给适配器。

普通段的 `flags & 0x0100` 表示段数据之后有 u16 重定位数量及 8 字节记录。记录包含源地址类型、标志、源偏移、两组目标字段。标志低两位区分内部引用、按序号导入、按名称导入和 OS fixup；additive 与链式 fixup 不可互换。解析记录不代表已经验证源位置串链或运行时加载结果。

入口表按 bundle 组织：count=0 结束，segment=0 跳过空序号；固定段每项 3 字节，movable bundle（segment=FF）每项 6 字节并带段号/偏移。模块引用是**从 1 开始**的索引；其值是相对导入名称表的 Pascal 字符串偏移。不要从另一版 KERNEL/USER/GDI 复制 ordinal 名称。

`inspect` 保留 fixup 表项原字段；需要展开链式源位置、核对 additive 加数和符号目标时使用 `audit-relocations`。源位置、表记录和调用点数量不同，不能只比较表项数量。完整约束见 [代码补丁审计](ne-code-patch-audit.md)。

运行时 selector 由保护模式加载器分配，可动/可丢弃段、自动数据段、段锁定及远指针都影响地址有效性。IDA 线性地址要通过当前加载器的段映射换算，不能沿用 DOS 实模式 `segment * 16 + offset`。

## Windows 资源

资源表开头有独立 u16 对齐 shift，**不采用段对齐字段**。类型项含 u16 type、u16 count、u32 reserved；后接 count 个 12 字节条目：offset、length、flags、id、handle、usage。type=0 终止。

资源 offset/length 是资源对齐单位数，offset 指向**文件绝对位置**。type/id 的最高位表示整数 ID；否则是相对于资源表起点的 Pascal 名称偏移，不是 RVA，也不是字符串资源 ID。

Windows NE 的 `RT_STRING`（类型 6）每块有 16 个字符串，每个用 u8 字节长度前缀，后跟 ANSI/DBCS 原字节。数值块 ID 的逻辑字符串 ID 为 `(block_id - 1) * 16 + slot`。空槽仍占一个长度字节，不能删除后让 ID 顺延；单串最多 255 **编码字节**。命名块只保留稳定资源键与 slot，不编造数值 ID。

`RT_MENU`、`RT_DIALOG`、`RT_FONTDIR`、`RT_FONT`、`RT_ACCELERATOR` 和自定义资源各有布局；当前提取器只无损保存其字节。Win16 对话框/菜单不能按 Win32 DIALOGEX/MENUEX 模板重建。FON 可能是零代码段的合法 NE 资源模块。

依据：Microsoft `IMAGE_OS2_HEADER`/Windows NE 格式定义；实现中的字段边界及后续消费者仍须对实际源文件核验。Windows SDK 的结构名称含 OS2，不代表所有采用该结构的文件都是 OS/2 程序。
