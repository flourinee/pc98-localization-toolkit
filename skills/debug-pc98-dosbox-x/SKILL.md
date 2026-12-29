---
name: debug-pc98-dosbox-x
description: "在 DOSBox-X 中隔离调试 PC-98 游戏，比较字体、图像、语义事件、数值状态和正常路线的原版与修改版证据。"
---

# PC-98 DOSBox-X 调试

## 执行契约

依据[执行契约与配置](../pc98-runtime/USAGE.md)，复用用户任务、项目配置及有效上游交接。开工前集中询问主要关键契约项，当前会话已确认的项直接沿用；常规实现参数自主决定。参数说明见[本技能选项](references/options.md)，通过 `--config` 提供默认配置，命令行显式参数优先覆盖。

按问题选择自然流程、直达脚本或组件测试，记录入口、状态、执行范围和可复现证据。

`allow_runtime_checks` 是动态执行总开关：为 `false` 时 `run_probe.py` 拒绝启动模拟器（`run_probe.py --check` 以及已有二进制、事件、图像和显存文件的静态比较仍可执行）。

如需在受控内存中验证 COM、MZ 或 NE 的函数行为，请用 [16 位 CPU 离线探针](references/x86-probe.md)。`x86_probe.py --check` 只解析计划与装载映像。实际指令执行服从 `allow_runtime_checks`。

已持有 DOSBox-X 与 NP21/W 的对应画面和事件证据时，可用[跨模拟器检查点核对](references/compare-routes.md)。

## 确定基线

- 按项目清单确定原版对照、主线和实验版，单列计划合入主线的修改。
- 从已校验发行包构建隔离副本，按清单核对本地字库和配置。
- 固定 EXE、相关资源、字库、映射表、模拟器和配置的哈希。检查启动链是直接 EXE，还是负责音源初始化等工作的 COM／BAT。
- 复用版本匹配的解析器、反汇编和诊断脚本。记录分析来自当前 IDA 会话还是已保存的证据。

## 选择能回答问题的实验

| 问题 | 优先验证 | 不足以单独下结论的证据 |
|---|---|---|
| 文本乱码／错字 | 字库文件、配置、映射和必要时实际 CG 字库端口回读 | 通用的“font loaded”日志 |
| CG 暗紫、缺层、变色 | 相同场景及角色状态下的原版／修改版像素索引、调色板和资源调用 | 一张截图或图像文件哈希 |
| 场景没出现 | 条件、调用者、解释器分支、入口事件和状态更新 | 文本在主表存在、直接调用绘图成功 |
| 对齐／换行 | 原生布局计算、实际使用的文字层、控制符与运行画面 | 字符数量或模拟器外的排版预览 |
| 补丁挂起／画面损坏 | 栈、远调用、重定位、堆边界、DOS 内存预留和原流程返回 | 单独汇编成功 |

需要跳过漫长游玩时，构建可直接启动的诊断游戏脚本，并使用原生加载、解释和绘制流程。读 [direct-probes.md](references/direct-probes.md)。不要只返回一个仍需玩家完成全部前置剧情的“测试版”。

需要核验颜色、字库或画面时，读 [display-evidence.md](references/display-evidence.md)。区分图形显存、文字显存、显示页和访问页；文字层重建图应明确标注。

项目采用游戏内置字库时，按[内置字库验收](../build-pc98-fonts/references/embedded-fonts.md#验收与交付)检查实际资源读取与字模结果，并比较普通环境字体和已证实生效的差异字体。重点覆盖缓存污染、字模指针生命周期、窗口背景、读档／场景重载及各独立显示路径；不能因生成中性点阵或一张正确截图就宣称不依赖定制 ROM。

需要判断汉化是否影响数值、事件或结局，或把定点测试推进为连贯路线时，读 [state-and-route-comparison.md](references/state-and-route-comparison.md)。固定初始状态与随机种子，比较条件、状态写入和资源调用；可见文本相同不能代替这些检查。

## 隔离运行工具

`scripts/run_probe.py` 接收显式文件清单及哈希，在全新目录复制输入、生成 PC-98 配置并启动自有 DOSBox-X 进程。它要求指定存在且哈希匹配的字库，按输出文件的精确大小等待完成，并只关闭本次启动的进程。先读 [runner-plan.md](references/runner-plan.md) 编写计划。

```powershell
python scripts/run_probe.py --plan probe-plan.json --game-dir staged-game --out-dir runs/case-001 --emulator $env:PC98_DOSBOX_X --check
python scripts/run_probe.py --plan probe-plan.json --game-dir staged-game --out-dir runs/case-001 --emulator $env:PC98_DOSBOX_X
```

程序入口使用 DOS 8.3 路径。开关参数原样传递，含空格的参数按组引用。BMP 字体从工作目录的 `PROBEFNT.BMP` 加载。需要交互的阶段使用已授权的输入工具并记录操作。

对于已确认的 640×400、16 色、四平面布局，使用 `scripts/compare_vram.py`。调色板布局需明确选择，不从 48 字节长度猜测。

```powershell
python scripts/compare_vram.py runs/original runs/modified --palette-format brg4-planar --out-dir evidence/scene-001
```

工具输出前后 PNG、像素差异范围、调色板差异、可见 RGB 差异，以及显存尾部差异。几何、图形页、文字层或滚动起点不同的模式需先适配采集／解码，不能直接套用这个解码器。

## 判定与交付

- 在相同状态下比较，再给结论。原版已有的颜色或行为不应被默认“修复”。针对场景采样和全量资源／调用验证分别写明覆盖范围。
- 每次失败增加一条可证伪的假设。输入缺失、旧文件残留、输出尺寸不符或字库来源不明时先修复实验条件，不反复重打包猜测。
- 分别记录资源内容、解释器选择、实际绘制及自然存档触发结果，标出跳过的等待和模拟的系统服务。
- 保存基线清单、诊断补丁及其绕过项、执行日志、原始取证文件、比较报告和可复现入口。发行时使用干净的目标基线，只纳入已确认修复；诊断入口及测试存档单独保留。
- 只重跑受新修改、失败或未解决问题影响的验证。主表写回、发行包和现有存档的处理遵循用户本次授权，不由技能额外扩大范围。

CINEMA 专用的已验证地址、堆故障和字库回退案例见 [cinema-case-study.md](references/cinema-case-study.md)，只在该项目或对照其方法时读取。其他引擎必须重新定位。

## 统一比较职责

`compare_binary_regions.py` 读取指定字节区间，`compare_event_traces.py` 比较语义轨迹，`compare_vram.py` 比较图形页。三个比较命令的退出码均为 0 一致、1 有差异、2 参数或输入错误。
