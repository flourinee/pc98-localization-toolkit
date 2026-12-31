# 最终包检查清单

- 原始输入文件保持只读；核对脚本解析覆盖率、未知字节区间以及不改译文重打包时的字节一致性，按稳定记录 ID 对比控制指令与事件序列。
- 在项目清单中登记 `text_manifest`、`op_static_report` 以及报告所覆盖的每一份重建脚本流（自定义阶段依赖图同样不能省去 [OP 静态校验](../../build-pc98-text-toolchain/references/op-static-audit.md)）。
- 针对即将发布的实际候选文件核查术语一致性、标点与占位符、字节容量上限、码位冲突、字库缺字和第三方字体许可证；按选定的审校范围核对角色语气与前后文衔接。
- 允许动态测试（`allow_runtime_checks=true`）时，在模拟器或目标环境中实测计时演出、剧情分支跳转、存读档和代表性长句排版，记清所用模拟器版本、启动入口与跑通的路线。
- 记录最终发布包哈希，在干净的原版和受支持的旧版基线上实测补丁安装、升级、重复执行幂等性以及还原卸载；只把确认拥有合法分发权的文件打进发布包（例如不擅自打包受版权保护的原盘商业文件或 DOS 系统引导文件）。

## 中途续做与阶段依赖管理

注意区分原始游戏文件、当前文本主清单、按目标生效的覆盖译文、临时实验构建、主线构建和已对外发布的版本。做局部修补时尽量沿用已发布的稳定字库码表，列清字节增减与重定位影响，详见[续做与更新说明](resume-and-release.md)、[阶段交接说明](handoff-contract.md)及[项目清单 Schema](../assets/project-manifest.schema.json)。

阶段依赖图的管理见 [项目清单 v2 说明](project-v2.md)：`project_manifest.py init --workflow localization|music|images|font|disk` 可按任务类型初始化标准阶段（自定义阶段可传 `--stages-file`）。任一上游输入或报告哈希变化都会自动把下游阶段标为过期（`stale`）；`verify` 只做只读检查，发版前可加 `--require-complete` 确认所选阶段全部完成。注意 `ready` 仅代表当前启用范围内的阶段已完成，因配置开关跳过的步骤会记在 `omitted_checks` 中，不会被伪造为“已通过”。

`translation_options.text_csv_layout` 支持 `full`（完整列）或 `minimal`（五列精简视图，搭配旁路指纹文件与 `decisions.json`，见[五列精简 CSV](../../build-pc98-text-toolchain/references/minimal-csv.md)）。目录级总容量对比使用 `scripts/audit_capacity.py`；音乐、图像与 FAT 磁盘镜像分别调用 [`rebuild-pc98-music`](../../rebuild-pc98-music/SKILL.md)、[`rebuild-pc98-images`](../../rebuild-pc98-images/SKILL.md) 和 [`build-pc98-disk-toolchain`](../../build-pc98-disk-toolchain/SKILL.md)。开源字体源码包整理见[字体来源与许可](font-source-and-release.md)及[多来源打包说明](source-packaging.md)，使用 `scripts/package_gpl_release.py` 生成。工具自身回归检查见 [verification.md](verification.md)。

## 可选 HDI 镜像构建

开启 `build_hdi_image=true` 后，项目清单会依次走 `hdi_template`、`hdi_build` 和 `hdi_verify` 三个阶段：先在未改动的模板镜像上验证无修改重打包一致，再把重建好的游戏文件写入目标 FAT 分区。缺少合法 HDI 模板或文件映射表时先向负责人索取，不要自行格式化空白盘并塞入 DOS 系统文件。`hdi_verify` 会固定检查 FAT 结构、剩余容量、逐文件读回哈希和无关扇区保持不变；若允许动态测试，`playtest` 阶段需基于 `hdi_verify` 通过后的最终 HDI 镜像实测启动。需要动态扩簇和自动扩大末尾 FAT 分区时，配合磁盘模块的 `allocation_policy=resize-chain`、`capacity_policy=grow-hdi` 与 `max_image_bytes`（详见[动态扩容说明](../../build-pc98-disk-toolchain/references/hdi-growth.md)）。

## 多目标生产工具

跨平台多目标脚本构建、玩家存档迁移、光盘镜像检查、二进制差分补丁、语音核对与路线攻略生成统一通过 `scripts/production.py TASK --plan PLAN --out OUTPUT` 调用，参数格式见[多目标构建说明](production.md)。[批量产物登记](batch-registration.md)和[改稿影响预览](build-impact.md)能加快日常迭代，但发布前仍必须以独立重跑的最终静态校验报告为准。
