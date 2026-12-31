---
name: debug-pc98-dosbox-x
description: "在隔离的 DOSBox-X 环境中调试 PC-98 游戏，对比原版与汉化版的字库显示、显存画面、脚本事件轨迹、变量状态与实机路线。"
---

# PC-98 DOSBox-X 隔离调试与画面比对

1. 固定版本、存档、字库、模拟器配置和入口。先写[复现计划](references/runner-plan.md)，标明正常游玩、直跳还是单独测试。
2. 在新目录运行 `python scripts/run_probe.py --plan probe-plan.json --game-dir staged-game --out-dir runs/case-001 --emulator $env:PC98_DOSBOX_X --check`。
3. 只有允许动态检查时才去掉 `--check` 执行。关闭动态检查时只核对计划及已有文件，[CPU 探针](references/x86-probe.md)也不能运行。
4. 对照原版和修改版的[事件与状态](references/state-and-route-comparison.md)。在第一次差异处查变量、控制指令和[显存](references/display-evidence.md)。
5. 记录实际执行的路线、观察结果和未覆盖部分。直跳通过后仍需单独核对正常入口。

遇到黑屏、卡死或演出错位时，按[故障排查表](references/diagnosis.md)选择工具。已有两套模拟器记录时用[跨模拟器比对](references/compare-routes.md)。

沿用[已确认的项目设置](../pc98-runtime/USAGE.md#agent-首读范围)。需要改参数时查[本技能选项](references/options.md)。
