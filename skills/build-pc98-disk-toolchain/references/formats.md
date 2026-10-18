# 支持的格式与证据边界

## 线性容器

本实现处理 Anex86/NP2 风格的 HDI/FDI；不处理同名的轨道记录 FDI、D88、NFD、NHD、Flux、压缩镜像或物理设备。扩展名只选择解析器，不代替内容验证。

头部前 32 字节为 8 个小端 uint32：保留值、介质类型、header_bytes、declared_size、physical_sector_bytes、sectors_per_track、heads、cylinders。物理扇区支持 256/512/1024 字节；头长度必须覆盖字段并按物理扇区对齐。几何决定 payload 长度，镜像不能截断。declared_size 仅接受与 payload 或 header+payload 相符的两种明确约定；其他值不猜测修正。原保留区与不透明尾部参与往返。

## IPL1 与卷

payload 偏移 4 的 IPL1 标识选择 PC-98 分区表。表位于第二个物理扇区，最多 min(16, sector_bytes/32) 项，每项 32 字节。mid/sid、IPL 地址、原始标签与字段原样保留。起始 CHS 在项内 +8，结束 CHS 在 +12，均为 sector:uint8、head:uint8、cylinder:uint16LE；扇区编号从 **0** 开始。

起点字节为 `((C * heads + H) * sectors_per_track + S) * physical_sector_bytes`。物理扇区不能代替 FAT BPB 的逻辑扇区；存在 512 字节物理扇区、1024 字节 FAT 扇区的镜像。

工具不把结束 CHS 的零 head/sector 自动解释成唯一约定。支持 chs-inclusive、cylinder-inclusive、cylinder-exclusive；柱面模式只适用于结束 H/S 为零的记录。auto 取所有有效候选和下一个分区起点给出的保守边界，只有 BPB 的整个卷都能放入才继续。否则先确认约定。超出几何的候选被拒绝，任何模式都不会越过下一分区起点。

无 IPL1 时仅尝试 payload 开头的有效 FAT BPB，或用户提供的明确 offset/size。不会扫描字符串推测文件边界，不自动解释 IBM MBR/扩展分区或强行挂载其他文件系统。

## FAT12 / FAT16

按 BPB 数据簇数量判定 FAT12（<4085）或 FAT16（<65525），不用卷标签里的 FAT 字样决定格式。校验 BPB、分区边界、FAT 容量、镜像副本、保留项、目录、dot/parent、LFN 序列关联、文件长度及完整簇链。循环、交叉、空闲／坏／保留簇引用或越界拒绝。

文件名采用显式 OEM 编码；默认 CP932。CP932 双字节字符中的 0x5C 是编码字节，不能预先当作路径分隔符或逐字节转大写。文件内容完全按二进制处理。LFN 仅验证与保存其序号／校验关联，不用它生成宿主路径；实际工作使用短名别名。宿主保留名和结尾空格／点使用 ids 布局，不能偷偷改名。

未经目录引用的分配、坏簇、删除项、未改元数据及未改空间保留。未引用分配会单独报告；这不是 ScanDisk、数据恢复或对所有孤立链的修复器。FAT32、无 BPB DOS、CP/M 或游戏私有目录需要项目适配器。

## HDI 增长

文件级 pack 的 grow-hdi 模式可扩大末尾 FAT12/16 卷，按需调整 FAT 表、根目录和数据起点，保留原 FAT 类型、簇大小和簇号。它同时更新容器与分区容量，并用搬移记录保留原数据。固定大小仍是默认，纯容器 join 不扩容。支持边界和字段变更见[动态扩容](hdi-growth.md)。

## 实现依据

实现为本项目原创 Python 代码，未复制外部解析器。字段与地址语义核对自以下固定 DOSBox-X 源码版本：

- [bios_disk.cpp：HDIHDR/FDIHDR、镜像加载及 IPL1 表](https://github.com/joncampbell123/dosbox-x/blob/5c7ff2be461973e7d5fefed78f5b47e5658366dd/src/ints/bios_disk.cpp)
- [bios_disk.h：PC98RawPartition](https://github.com/joncampbell123/dosbox-x/blob/5c7ff2be461973e7d5fefed78f5b47e5658366dd/include/bios_disk.h)
- [drive_fat.cpp：IPL1 起点与物理／逻辑扇区区别](https://github.com/joncampbell123/dosbox-x/blob/5c7ff2be461973e7d5fefed78f5b47e5658366dd/src/dos/drive_fat.cpp)

该阅读证明字段来源，不证明任意游戏、启动代码或每一种模拟器变体已通过原生运行。
