---
name: build-pc98-release
description: "统筹 PC-98 汉化或资源重建工程，管理阶段依赖清单、文件容量、多目标构建、最终包检查及开源字体源码包整理；支持新建项目与中途续做。"
---

# PC-98 工程统筹与发行打包

1. 接手已有工程，先运行 `python scripts/project_manifest.py verify --manifest work/build.json`。看哪些阶段过期，再决定从哪一步接着做。原件只读。
2. 新工程先确认原件、交付物和验收环境。在[四档预设](../pc98-runtime/USAGE.md#一句话选工作方式)中选择。已确认过的选项直接沿用。
3. 用 `python scripts/project_manifest.py init --name GAME --manifest work/build.json --config work/options/project.json` 建立项目。后续工具沿用同一配置。
4. [全游戏提取核查](../build-pc98-text-toolchain/references/full-extraction-gate.md)通过后，确认作者是否允许改写，交给[翻译模块](../translate-pc98-text/SKILL.md)译校、回插控制符并查漏。
5. 核对字库和容量，重建候选文件。从成品解出脚本，逐个通过 [OP 校验](../build-pc98-text-toolchain/references/op-static-audit.md)。按许可范围跑游戏。
6. 按[各步证据要求](references/stage-checks.md)登记产物，再执行 `verify --require-complete`。交付前核对[安装、还原和分发权限](references/delivery.md)。

默认 strict 逐项验收。trust-ai 只跳过新增的阶段检查。看结果时一并查看 `omitted_checks` 和 `stage_checks_skipped`。

续做查[改稿影响](references/build-impact.md)和[批量登记](references/batch-registration.md)。自定义流程、旧版迁移看[项目清单](references/project-v2.md)。启用版本管理后按[工程提交规则](references/project-version-control.md)操作。

仅重建资源时选择对应流程。制作 HDI 先确认模板和目标分区。Windows 3.x 程序先走 [NE 工具](../build-pc98-ne-toolchain/SKILL.md)。

沿用[已确认的项目设置](../pc98-runtime/USAGE.md#agent-首读范围)。需要改参数时查[本技能选项](references/options.md)。
