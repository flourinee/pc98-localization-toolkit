---
name: build-pc98-fonts
description: "为 PC-98 构建稳定码表、多来源点阵及模拟器字库或游戏内置字库，适配资源加载与取字接口，验证原生像素、保留槽和姓名渲染；源码打包交给发行模块。"
---

# PC-98 字库构建

## 执行契约

依据[执行契约与配置](../pc98-runtime/USAGE.md)，复用用户任务、项目配置及有效上游交接。开工前集中询问主要关键契约项，当前会话已确认的项直接沿用；常规实现参数自主决定。参数说明见[本技能选项](references/options.md)，通过 `--config` 提供默认配置，命令行显式参数优先覆盖。

使用 `assets/common` 和已验证的 WQY 预设或明确的多来源配置。以游戏加载器、取字接口及实际字形为布局依据。

`font_deployment=emulator` 为默认方案，按目标模拟器生成字库。`embedded` 由项目适配器把中性点阵接入资源加载和取字接口，详见[游戏内置字库](references/embedded-fonts.md)。字体来源、码表和显示宽度分别配置。

内置方案先确认取字码域、点阵排列、调用约定和缓冲区生命周期。检查共享缓存、动态替换、资源加载、实际显示及与模拟器字体的独立性。

`font_deployment=emulator` 时再确定 `build_both_emulator_fonts`：true 同时安排 NP2 和 DOSBox-X 两个独立目标，共用稳定码表和中性字形，各自使用项目适配器输出并记录产物哈希；false 只保留项目原定目标，未指定时确认单个目标，不擅自选格式。不能把一个 BMP 改名后宣称两个模拟器均已支持。发行项目清单为双目标建立 `font_np2` 和 `font_dosbox_x` 阶段。`embedded` 使用 `font_embedded` 阶段，不能同时设置 `build_both_emulator_fonts=true`；需要两种部署成品时分别构建，运行兼容性按实际模拟器逐项验收。

`allow_runtime_checks=false` 时继续执行字形像素、码位、容器和离线往返检查，跳过启动模拟器或原生消费者的验证并标为未验证。若某个构建步骤本身必须启动目标程序，先报告该步骤受阻，不绕过已确认的运行限制。格式与转换仍由已验证的项目适配器提供。

码表候选检查之后，必须使用该码表编码最终文本并执行[OP 静态验收](../build-pc98-text-toolchain/references/op-static-audit.md)：确认文字未被解释为其他 OP，源控制符及目标保持一致。报告绑定实际码表和最终消费者流；码表变化使相关证据失效，动态检查开关不豁免。启用 `enable_project_vcs` 时，字库配置、码表、适配器等工程文件更新使用 Git／SVN 提交，不创建旧版本备份，见[工程版本管理](../build-pc98-release/references/project-version-control.md)。

## 构建流程

1. 记录尺寸、位深、位序、行序、平面、槽序、编码查找和容器头。对照实际加载器核验偏移与保留区域。
2. 从最终译文、UI、姓名、职员表、运行时替换及替代资源收集字符。保留活跃原字形，排除 OP、宏、终止符、表达式前缀和未知码域。
3. 基于项目布局增量分配码位，沿用既有码表。核对仍在使用的原文和 Shift-JIS 回退字节，处理供体槽冲突。标准换行、回车和制表符按原文往返。
4. 按来源生成掩码。`native-mask` 使用原生二值字形和实际 bearing，保留完整像素。显式选择缩放或阈值模式时记录参数。
5. 项目适配器将中性点阵转换为目标容器。检查像素极性、未使用位、保留单元、原生容器读回、字形覆盖和显示结果。
6. 将来源、许可和构建记录交给[发行模块](../build-pc98-release/SKILL.md)，分开保存混合模板和可分发的纯源组件。

### WQY 主表一致性

选择 WQY 时，主表中的普通汉字、假名、标点和拉丁字符均使用声明的 WQY 来源，包括沿用原生编码的字符。逐字比对来源像素。缺字可由有来源和许可记录的其他 WQY 字体补齐，记录字号与像素依据，列出剩余缺口。游戏专用外字、控制图块和显式保留的特殊字形按白名单单列来源、字码和像素。

受限姓名区域与模拟器格式见[原生姓名及字库](references/native-names-and-emulator-fonts.md)。整名或短语使用[原生字体画布](../compose-native-font-canvas/SKILL.md)排版、切块，再由项目适配器关联显示码和语义文本，逐入口核验坐标和回退。

## 常用命令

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

`build_wqy_interchange.py` 按映射生成 v1 中性 1bpp 组件、清单与图集。分发前按[字体源码发行说明](../build-pc98-release/references/font-source-and-release.md)整理对应源码。

## 多来源构建与有效文本

读 [多来源字体契约](references/multi-source-fonts.md)，使用 `collect_effective_chars.py` 从主清单及带指纹的覆盖层、补充 UI／姓名／片尾来源收集字符。仍使用既有稳定分配算法；未翻译的原字节单列为保留槽审计输入。

`build_font_interchange.py wqy-profile` 生成 WQY 预设；`build` 按来源配置构建中性字形，记录逐字源哈希、字号、bearing、advance 和许可。保留 `build_wqy_interchange.py` 的 WQY v1 参数及输出语义。中间字形还需原生容器适配与渲染验证。

逐项测试整名画布、自定义姓名渲染和回退路径。

## 0.4.0

Win16 可用 `scripts/build_win16_ttf.py --manifest glyphs.json --masks glyphs.bin --family MyFont --out font.ttf` 将 v2 点阵交换文件生成 Unicode 与 Microsoft Shift-JIS 双码表。发布时核对字体来源和运行时实际字形。
