---
name: build-pc98-fonts
description: "为 PC-98 游戏分配无冲突的自定义码表，从多来源字体生成点阵并打包为模拟器外挂字库或游戏内置字库，验证字模像素、保留码位与姓名绘制；字体源码包整理交给发行模块。"
---

# PC-98 中文字库构建

## 使用前准备

按[协作流程说明](../pc98-runtime/USAGE.md#agent-首读范围)沿用当前会话已确认的设置，具体参数见[选项说明](references/options.md)。先查看现成码表、目标字库格式和缺字统计，遇到缺字或码位冲突时再展开对应字源详情。

字形构建基于 `assets/common` 工具库，可使用内置验证过的文泉驿（WQY）点阵预设，也可传入显式的多字源配置。字格尺寸、位序与容器结构一律以游戏实际加载代码和取字接口为准。

`font_deployment` 默认为 `emulator`（生成模拟器外挂字库）；设为 `embedded` 时改由项目适配器将点阵写进游戏自有字库资源并接入取字函数，详见[游戏内置字库说明](references/embedded-fonts.md)。字源配置、字符编码映射和排版字宽表彼此独立维护。

采用内置字库方案时，先查清游戏的取字码位范围、点阵排列方向、函数调用约定和字模缓冲区生命周期，并留意是否存在字模缓存复用、动态改字或独立绘制分支，确认游戏在不挂外部定制 ROM 时也能正常显示中文。

采用模拟器外挂字库（`font_deployment=emulator`）时，再确认 `build_both_emulator_fonts`：设为 `true` 时共用同一份码表与点阵掩码，分别用对应转换器产出 NP2 和 DOSBox-X 两套字库并各自记录哈希（对应发行清单中的 `font_np2` 与 `font_dosbox_x` 阶段）；设为 `false` 时只生成项目选定的单一模拟器格式（尚未指定目标模拟器时先向负责人确认，不要把同一张 BMP 简单改名冒充两套模拟器都已适配）。`embedded` 模式对应 `font_embedded` 阶段，不能与 `build_both_emulator_fonts=true` 同时开启；如果项目确实要同时发布内置版和外挂版，请分成两次独立构建并在对应模拟器里分别测试。

当 `allow_runtime_checks=false` 时，照常完成字形像素核对、码位冲突检查、容器重读与离线重打包校验，不启动模拟器或游戏程序，并在报告里注明尚未做实机显示验证。如果某个项目专用转换步骤本身必须拉起目标程序才能运行，直接如实报告受阻原因，不要绕过运行限制。

每次生成或更新码表后，都必须用这份码表编码最终译文并跑一遍 [OP 静态校验](../build-pc98-text-toolchain/references/op-static-audit.md)，确认新分配的中文字节不会被脚本解释器误认成控制指令，且原有控制符和跳转目标不受影响。一旦码表发生变动，旧的静态校验报告即作废，需要重新生成（关闭动态检查时这项离线校验同样不能省）。开启 `enable_project_vcs` 后，码表、字源配置和适配器脚本更新直接通过 Git 或 SVN 提交，不留 `.bak` 等旧备份文件，见[工程版本管理](../build-pc98-release/references/project-version-control.md)。

## 字库构建步骤

1. 摸清目标字库的单字宽高、位深、字节内位序、行排列顺序、平面结构、槽位编号和文件头，结合加载代码核对起始偏移与不可动用的保留区。
2. 从终稿译文、界面菜单、角色名、制作人员表、运行时动态拼接文本和替换图片文字中汇总全部需要显示的字符；仍会显示在屏幕上的日文原字一并保留，同时剔除控制指令、宏代码、结束符、表达式前缀字节和非文本区。
3. 在项目允许的编码区间内增量分配新码位，已有旧码表时保持原有字符码位稳定不变，妥善避开仍需保留的原版 Shift-JIS 字符槽位，并保证标准换行、回车和制表符原样往返。
4. 按字源配置生成二值点阵掩码。默认的 `native-mask` 直接读取原字体的原生点阵位图与字形偏移（bearing），不做缩放变形；若显式改用矢量渲染加阈值模式，需在报告中记清渲染参数。
5. 调用项目适配器把通用点阵交换文件打包成目标模拟器字库或游戏内置字库容器，逐项检查黑白极性、未用填充位、保留槽位、容器重读结果与字符覆盖率。
6. 把字源哈希、许可证文件与构建参数交给[发行模块](../build-pc98-release/SKILL.md)，将混有游戏原版外字的运行字库与可公开分发的纯开源字库构建包分开存放。

### 文泉驿字源一致性

使用文泉驿主字源时，表内的常规汉字、假名、标点和拉丁字母（包括沿用原版 Shift-JIS 码位的字符）统一取自声明的文泉驿字体，并逐字核对点阵像素。个别缺字可由带明确来源与许可记录的补充字源补齐，在配置中注明字号和选择依据，并列出仍缺的字；游戏特有的专有符号、图标块和显式保留的原版外字通过白名单单独列出码位与来源。

窄边框姓名栏和各模拟器字库格式细节见[原生姓名绘制与模拟器字库](references/native-names-and-emulator-fonts.md)。遇到超长角色名或固定短语需要紧凑排进固定字块时，先用 [`compose-native-font-canvas`](../compose-native-font-canvas/SKILL.md) 排好整幅小字画布并切成字格，再由项目适配器把显示码位与文本关联起来，逐个显示入口核对坐标与自定义改名回退逻辑。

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

`build_wqy_interchange.py` 会按码表产出 v1 通用 1bpp 点阵文件、清单与预览图集。公开分发前请按[字体源码与许可发布说明](../build-pc98-release/references/font-source-and-release.md)打包对应源码和许可证。

## 多字源构建与有效字符收集

涉及多套字体混用时请先读[多来源字体配置说明](references/multi-source-fonts.md)：用 `collect_effective_chars.py` 从文本主清单、带哈希校验的目标覆盖层以及补充的 UI／姓名／片尾文本中一次性收齐全部生效字符；仍沿用稳定码位分配算法，未翻译行里保留的原版字节会单独导出供保留槽位检查使用。

`build_font_interchange.py wqy-profile` 可生成默认文泉驿配置模板，`build` 子命令按多字源配置生成通用点阵，并逐字记录源字体哈希、字号、bearing、字宽步进（advance）与许可证信息（旧版 `build_wqy_interchange.py` 命令行保持兼容）。生成通用点阵后，仍需经过目标容器转换和实机画面核对才算完成。

## Win16 字体工具

针对 PC-98 Windows 3.x（Win16）项目，可用 `scripts/build_win16_ttf.py --manifest glyphs.json --masks glyphs.bin --family MyFont --out font.ttf` 把同一份 v2 点阵交换文件打包成同时带有 Unicode 与 Microsoft Shift-JIS 双 `cmap` 表的 TrueType 字体，发布前在目标 Windows 环境中核对 GDI 实际渲染效果与字体许可说明。
