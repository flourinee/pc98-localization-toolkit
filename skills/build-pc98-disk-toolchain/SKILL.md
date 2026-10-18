---
name: build-pc98-disk-toolchain
description: "提取和重打包 PC-98 HDI/FDI 镜像，支持 IPL1、FAT12/16 文件和动态簇分配；HDI 容量不足时可按需扩容并验证读回，未知文件系统与保护格式交给项目适配器。"
---

# PC-98 HDI/FDI 提取与打包

## 第一步：确认本次运行选项

先读[选项说明](references/options.md)及[共享配置用法](../pc98-runtime/USAGE.md)。读取镜像头和目录用于确认事实，再集中确认本次操作、分区、文件名编码、导出布局、簇分配与容量策略、大小上限及是否允许目录变更；当前会话已明确的选择直接复用。用户已选择自动分配并按需扩容时使用 allocation_policy=resize-chain、capacity_policy=grow-hdi，不再重复询问。模板位于 [config/defaults.json](config/defaults.json)。业务执行使用 --config 与 --confirmation，公共运行库随本技能安装。

`allow_runtime_checks=false` 不影响离线结构检查、文件读回和无编辑往返；此时不启动游戏、原驱动或模拟器。源码与规则用 Git 管理，不创建代码备份。原游戏镜像保持只读，构建结果写入新目录。

## 按用户需要的层级完成任务

- **容器层**：`scripts/pc98_disk.py inspect/split/join` 处理 Anex86/NP2 线性 HDI/FDI 头、磁盘 payload 和不透明尾部。头长度不固定为 4096；保留原几何、保留字段和尾部。split 得到的是原始磁盘数据，不能称为已提取游戏文件。
- **文件层**：`list/extract/pack/verify` 解析已确认卷的 FAT12/16、子目录和簇链。默认按 CP932 短文件名导出目录树，不能把资源文件内容一同转码。长文件名记录保留，但工具按其 8.3 别名工作。宿主保留名使用稳定 ID 导出。
- **重建层**：基于原镜像与提取清单替换文件。默认保留既有簇链；明确选择 resize-chain 后才使用 FAT 空闲簇增长或回收缩短后的簇。新增、删除与 mkdir 使用源哈希绑定的 changes.json，并确认 allow_structure_changes。保留未改文件、引导区、分区表、无关分配及空闲数据，绝不以重新格式化整盘代替回插。

常用命令、分区边界及数据契约见[工具用法](references/commands.md)和[格式边界](references/formats.md)。

**HDI 容量层**：capacity_policy=grow-hdi 配合 resize-chain，先复用释放／空闲簇；不足时扩大已确认的末尾 FAT 卷和 HDI。按需扩大 FAT 表与根目录、搬移原数据区，保持 FAT 类型、簇大小、原簇号、文件内容和元数据；更新 BPB、HDI 容量／柱面和所选 IPL1 结束 CHS。其他分区不移动，容量足够或无编辑时不扩容。配置、支持边界及独立读回验证见[动态扩容](references/hdi-growth.md)。

## 文件系统与原生消费者

物理扇区、FAT 逻辑扇区、镜像文件偏移与分区内偏移必须分开。IPL1 的 CHS 扇区编号从 0 开始，不套用 IBM PC 的从 1 开始规则。多个分区须明确原始表槽；结束 CHS 的约定不明确时停止文件写回，依据加载器／项目证据选择或提供显式卷边界。

FAT 镜像副本不一致、循环链、交叉链、越界、损坏目录或错误源哈希都要先解决，工具不自动修复。孤立／坏簇保留并报告，不擅自当作可用空间。游戏若按绝对扇区或固定簇加载，FAT 自洽不足以证明变长移动安全；继续恢复相应消费者和引用修正。

非 FAT、无 BPB、其他同名 FDI 格式或保护盘使用[项目适配契约](references/adapters-and-verification.md)。需要新证据时路由到 [reverse-pc98-ida](../reverse-pc98-ida/SKILL.md)。未知格式不能猜测字段，用户要求文件级结果时也不能以一次扇区 dump 代替完成。

## 验证与总流程交接

先在未编辑工作区执行 pack/join --no-edit，证明整镜像逐字节一致。编辑后重新解析 FAT、逐文件读回并核验目标清单；扩容时核验声明的布局搬移、原数据哈希和未声明写入范围。使用独立 FAT 读取器复核文件。静态通过不表示可启动：允许动态检查时，对最终镜像使用项目支持的 NP2/DOSBox-X 启动与正常路线验证，并绑定实际输出哈希。

[build-pc98-release](../build-pc98-release/SKILL.md) 仍是总控。它通过 `build_hdi_image` 决定发行阶段是否另行生成 HDI；启用时需要用户提供或项目已有的目标 HDI 模板、卷选择和文件映射，安排模板核验、构建与静态验收。不能把 FDI 改后缀冒充 HDI，也不内置来源不明的 DOS 启动文件。磁盘专用项目使用 `--workflow disk`，可独立处理 HDI 或 FDI。

交付提取工作区、源身份、变更计划、重建镜像和报告；将它们注册为总流程的 original_disk、disk_workspace、disk_changes、rebuilt_disk、disk_report 等产物。实际容量以 FAT 卷、空闲簇及目录容量为准。
