---
name: build-pc98-disk-toolchain
description: "提取和重新打包 PC-98 HDI/FDI 磁盘镜像，支持 IPL1 分区表、FAT12/16 文件系统和动态簇分配；HDI 空间不足时可按需扩容并读回校验，私有文件系统与加密保护盘交给项目适配器处理。"
---

# PC-98 HDI/FDI 镜像提取与打包

1. 原盘只读。运行 `python scripts/pc98_disk.py inspect --image original.hdi`，记录哈希、几何参数和分区表。
2. 按[卷边界和文件系统](references/formats.md)确认目标卷。用 `list` 核对文件，用 `extract` 提取。多分区时不要猜第一项。
3. 先用 `pack --no-edit` 重建，逐字节对照原件。通过后才按[命令示例](references/commands.md)修改工作区中的文件。
4. 打包到新路径。重新读取 FAT、目录项和实际文件，检查空间和未改区域。游戏若按物理扇区寻址，还要核对 LBA。
5. 把镜像哈希、容量与读回报告交给[发行模块](../build-pc98-release/SKILL.md)。

只有容量不足且允许扩容时才看 [HDI 扩容](references/hdi-growth.md)。私有格式看[适配器与验证](references/adapters-and-verification.md)。

沿用[已确认的项目设置](../pc98-runtime/USAGE.md#agent-首读范围)。需要改参数时查[本技能选项](references/options.md)。
