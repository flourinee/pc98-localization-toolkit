---
name: build-pc98-fonts
description: "为 PC-98 构建稳定码表、多来源点阵及模拟器字库或游戏内置字库，适配资源加载与取字接口，验证原生像素、保留槽和姓名渲染；源码打包交给发行模块。"
---

# PC-98 字库构建


## 第一步：确认本次运行选项

先读[本技能选项](references/options.md)和[配置用法](../pc98-runtime/USAGE.md)，确定本次 actions、有效参数及 plan/profile 覆盖值。复用当前会话已明确的选择；其余相关选项集中询问一次，明确后再执行。默认模板不是用户确认，未启用功能的选项无需询问。

用本技能的 [config/defaults.json](config/defaults.json) 建立项目配置，以 show 核对并保存真实选择的确认记录。脚本执行传 --config 与 --confirmation；只读准备可先做。配置或计划变化时只补充受影响的未确认选择，匹配的共享技能沿用结果。原字节、控制语义等数据保真检查始终保留；由开关跳过的语义或动态检查明确记录为未完成。

Use the bundled `assets/common` library with the verified WQY preset or an explicit multi-source profile. Discover each game's native font layout and container before rendering; never assume a fixed character set, glyph count, cell size, bit layout, or target component format.

先确定 `font_deployment`，复用用户或项目已明确的选择。`emulator` 为兼容旧配置的默认方式，生成项目选择的模拟器字体；`embedded` 生成游戏自带点阵资源，并由项目适配器接入资源加载及取字接口。部署方式与字形来源分别选择，不自动改变码表、字体来源或全角／半角宽度。选择内置方式时读[游戏内置字库](references/embedded-fonts.md)；中性 `glyphs.bin` 本身不代表游戏已能读取它。

内置适配先证明实际取字码域、字模排列、调用约定与缓冲生命周期；绘制效果不得改坏共享缓存。字符覆盖从最终消费者及动态替换核对，不能只覆盖新捐赠槽。运行验收区分资源／补丁静态正确、实际显示正确和不依赖定制 ROM，并用已证实生效的差异字体检验最后一项；相关边界与回归场景见上述参考。

`font_deployment=emulator` 时再确定 `build_both_emulator_fonts`：true 同时安排 NP2 和 DOSBox-X 两个独立目标，共用稳定码表和中性字形，各自使用项目适配器输出并记录产物哈希；false 只保留项目原定目标，未指定时确认单个目标，不擅自选格式。不能把一个 BMP 改名后宣称两个模拟器均已支持。发行项目清单为双目标建立 `font_np2` 和 `font_dosbox_x` 阶段。`embedded` 使用 `font_embedded` 阶段，不能同时设置 `build_both_emulator_fonts=true`；需要两种部署成品时分别构建，运行兼容性按实际模拟器逐项验收。

`allow_runtime_checks=false` 时继续执行字形像素、码位、容器和离线往返检查，跳过启动模拟器或原生消费者的验证并标为未验证。若某个构建步骤本身必须启动目标程序，先报告该步骤受阻，不绕过已确认的运行限制。格式与转换仍由已验证的项目适配器提供。

码表候选检查之后，必须使用该码表编码最终文本并执行[OP 静态验收](../build-pc98-text-toolchain/references/op-static-audit.md)：确认文字未被解释为其他 OP，源控制符及目标保持一致。报告绑定实际码表和最终消费者流；码表变化使相关证据失效，动态检查开关不豁免。启用 `enable_project_vcs` 时，字库配置、码表、适配器等工程文件更新使用 Git／SVN 提交，不创建旧版本备份，见[工程版本管理](../build-pc98-release/references/project-version-control.md)。

## Workflow

### WQY 字形风格一致性

采用 WQY 方案时，主表覆盖的全部普通文字字位统一从 WQY 生成，包括已有原生 Shift-JIS 编码的汉字、假名、标点和拉丁字符；不能只替换新增捐赠槽而沿用模板中的日文字形。稳定字码、原文语义保护与字形来源是不同约束：保留编码和字符含义不等于保留旧像素。除非用户明确选择其他来源方案，不混入原生日文字形。

构建前逐字核验 WQY 覆盖；普通文字缺字不得静默回退到日文字库、自制字形或空框。特殊字符允许使用游戏原生字形，须以明确的字符／字码白名单记录来源和像素；此例外不能扩展到普通汉字、假名或拉丁文字。可使用有来源和许可记录的其他 WQY 字体补齐，并记录字号及像素证据；仍无法覆盖时报告具体缺字。游戏专用外字、控制图块及未纳入主表的区域单列审计，不擅自猜测语义或宣称全 ROM 已统一。验收必须比较每个普通主表字位与声明的 WQY 来源像素，原生码位也须覆盖；特殊字符按白名单比对原生来源。仅验证新槽或模板未变不足以通过。

1. Reverse the target font system: dimensions, bpp, bit/row/plane order, glyph ordering, code lookup, headers, compression, checksums, and protected native glyphs.
2. Collect required characters from that game's final translations, UI, names, credits, and alternate branches. Do not reuse another project's character list.
3. Build or stably extend the Unicode-to-engine map with a game-specific layout profile. Preserve previous assignments within that project.
4. Reserve active native glyphs and exclude opcodes, macros, terminators, expression prefixes, and unsafe byte sequences.
5. Audit active original text against the proposed map. A reused Japanese code cannot remain active with its old meaning.
6. Render masks from each declared source with parameters proven for the target. Use `native-mask` only when the source strike and recovered geometry match.
7. Convert neutral masks with a game-specific adapter: in `emulator` mode, implement the selected emulator container; in `embedded` mode, implement the game's resource/index format and necessary loader/provider integration. Reuse `scripts/font_container_adapter.py` where its interface fits. A user-supplied mixed template is for local use.
8. Verify map coverage, adapter round trips, rendering, protected cells, native container integrity, and parser-safe text.
9. Hand source profiles and evidence to [the release module](../build-pc98-release/SKILL.md). Keep local mixed fonts separate from pure-source artifacts.

For constrained portrait/name canvases, native bitmap strikes, or DOSBox-X/NP2 interchange, read [references/native-names-and-emulator-fonts.md](references/native-names-and-emulator-fonts.md). Keep display-only name blocks separate from semantic text codes, verify actual caller geometry, and test the target loader rather than assuming a valid BMP/ROM is accepted.

Use [compose-native-font-canvas](../compose-native-font-canvas/SKILL.md) when composing full names/phrases on a fixed pixel canvas, inspecting native-size spacing, and slicing the result into neutral glyph blocks. Its output still needs this skill's project map, native container, and renderer validation.

## Commands

```powershell
python assets/common/fontmap_tool.py collect --csv work/text.csv `
  --field translation_final --out work/required_chars.json

python assets/common/fontmap_tool.py build-map --chars work/required_chars.json `
  --existing work/font_map.json --profile work/game-font-layout.json `
  --reserve 889F --out work/font_map.next.json

python scripts/build_wqy_interchange.py --map work/font_map.next.json `
  --out-dir work/wqy-interchange

python scripts/font_container_adapter.py self-test
python ../build-pc98-release/scripts/package_gpl_release.py package --out work/pc98-wqy-common-gpl.zip
```

`build_wqy_interchange.py` emits a documented neutral 1bpp interchange driven by the supplied map and render options. It is not the target game's native font. Implement and verify the native adapter after reversing that game.

Read [font source release guide](../build-pc98-release/references/font-source-and-release.md) before distributing anything. This skill provides a practical compliance workflow, not legal advice.

## 多来源构建与有效文本

读 [多来源字体契约](references/multi-source-fonts.md)，使用 `collect_effective_chars.py` 从主清单及带指纹的覆盖层、补充 UI／姓名／片尾来源收集字符。仍使用既有稳定分配算法；未翻译的原字节单列为保留槽审计输入。

`build_font_interchange.py wqy-profile` 生成 WQY 预设；`build` 按来源配置构建中性字形，记录逐字源哈希、字号、bearing、advance 和许可。保留 `build_wqy_interchange.py` 的 WQY v1 参数及输出语义。中间字形还需原生容器适配与渲染验证。

整名画布和自定义姓名原有渲染／回退继续验证；新增拼音或候选字输入器的扩展流程已退役。
