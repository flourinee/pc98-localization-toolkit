---
name: debug-pc98-dosbox-x
description: "在 DOSBox-X 中隔离调试 PC-98 游戏，比较字体、图像、语义事件、数值状态和正常路线的原版与修改版证据。"
---

# PC-98 DOSBox-X 调试


## 第一步：确认本次运行选项

先读[本技能选项](references/options.md)和[配置用法](../pc98-runtime/USAGE.md)，确定本次 actions、有效参数及 plan/profile 覆盖值。复用当前会话已明确的选择；其余相关选项集中询问一次，明确后再执行。默认模板不是用户确认，未启用功能的选项无需询问。

用本技能的 [config/defaults.json](config/defaults.json) 建立项目配置，以 show 核对并保存真实选择的确认记录。脚本执行传 --config 与 --confirmation；只读准备可先做。配置或计划变化时只补充受影响的未确认选择，匹配的共享技能沿用结果。原字节、控制语义等数据保真检查始终保留；由开关跳过的语义或动态检查明确记录为未完成。

用可重现的游戏执行、资源和显示证据回答问题。分别说明自然流程、直达脚本和组件测试各自证明了什么。

`allow_runtime_checks` 是动态执行总开关。false 时禁止启动游戏、原驱动或模拟器做检查，即使 actions 中有 probe/route 也不启动。`run_probe.py --check` 以及已有二进制、事件、图像和显存文件的静态比较仍可执行。复用哈希匹配的既有动态证据时说明其版本，不伪称本次运行。项目自定义动态工具先通过 `check-action --action runtime-check` 核对同一确认结果。

## 确定基线

- 按用户要求、项目清单及既有上下文确定原版、主线或实验版基线。原版用于对照，不自动成为修改目标；实验补丁不自动进入主线。
- 优先使用已校验发行包及清单构建隔离副本。本地游玩目录可能删去了 DOSBox-X 字库或配置，不能仅凭目录名认定内容完整。
- 固定 EXE、相关资源、字库、映射表、模拟器和配置的哈希。检查启动链是直接 EXE，还是负责音源初始化等工作的 COM／BAT。
- 找到项目已有解析器、反汇编证据和诊断脚本，复用有效成果。IDA 不可连接时，可用与当前字节匹配的已存反汇编和本地反汇编继续；不要声称做了实时 IDA 验证。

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

此工具不会生成游戏专用跳转补丁，也不控制已有模拟器窗口。需要正常人工输入或 GUI 操作时，使用当前可用、已授权的交互工具；不要把无人交互的超时诊断冒充正常游玩完成。

对于已确认的 640×400、16 色、四平面布局，使用 `scripts/compare_vram.py`。调色板布局需明确选择，不从 48 字节长度猜测。

```powershell
python scripts/compare_vram.py runs/original runs/modified --palette-format brg4-planar --out-dir evidence/scene-001
```

工具输出前后 PNG、像素差异范围、调色板差异、可见 RGB 差异，以及显存尾部差异。几何、图形页、文字层或滚动起点不同的模式需先适配采集／解码，不能直接套用这个解码器。

## 判定与交付

- 在相同状态下比较，再给结论。原版已有的颜色或行为不应被默认“修复”。针对场景采样和全量资源／调用验证分别写明覆盖范围。
- 每次失败增加一条可证伪的假设。输入缺失、旧文件残留、输出尺寸不符或字库来源不明时先修复实验条件，不反复重打包猜测。
- 区分“资源包含文字”“解释器选择了文字”“实际绘出文字”“自然存档触发成功”。被跳过的等待不能用于证明原时序；模拟的堆／文件／UI 服务不能算完整实机路径。
- 保存基线清单、诊断补丁及其绕过项、执行日志、原始取证文件、比较报告和可复现入口。发行时使用干净的目标基线，只纳入已确认修复；诊断入口及测试存档单独保留。
- 只重跑受新修改、失败或未解决问题影响的验证。主表写回、发行包和现有存档的处理遵循用户本次授权，不由技能额外扩大范围。

CINEMA 专用的已验证地址、堆故障和字库回退案例见 [cinema-case-study.md](references/cinema-case-study.md)，只在该项目或对照其方法时读取。其他引擎必须重新定位。

## 统一比较职责

`scripts/compare_binary_regions.py` 与 `scripts/compare_event_traces.py` 从逆向模块迁入；[事件语义](../reverse-pc98-ida/references/event-trace-schema.md) 仍由逆向定义。显存比较通过 [图像比较核心](../rebuild-pc98-images/references/comparison-contract.md) 比较索引与调色板，原有四平面解码、屏外差异及独立运行证据范围保持不变。
