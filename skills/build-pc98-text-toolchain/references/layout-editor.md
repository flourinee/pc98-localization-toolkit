# 本地排版编辑器

在仓库根目录运行下列命令。安装后可将脚本路径换成所选技能目录中的路径。
GUI 使用 CPython 自带的 Tk 支持；无桌面环境使用 `--export` 可以校验和导出，不需要 Tk。

```powershell
python skills/build-pc98-text-toolchain/scripts/layout_editor.py --manifest work/text-manifest.json --profile work/windows.json --out work/edition
```

## 窗口规格

`--profile` 读取与 `pc98_toolkit.layout.audit_screen` 相同的像素单位窗口和样本。
下面的编号、尺寸和姓名仅供合成测试。真实值应来自项目解释器或绘字记录。
`record_windows` 可按稳定文本 ID 指定窗口，缺省使用 `initial`。

```json
{
  "initial": "body",
  "windows": {
    "body": {"width": 424, "height": 64, "cell": 16, "line": 16, "inset": 8},
    "caption": {"width": 224, "height": 16, "cell": 16, "line": 16}
  },
  "samples": {"name": ["甲", "甲乙丙丁"]},
  "widths": {" ": 8},
  "record_windows": {"SCENE.BIN:message:0": "caption"}
}
```

- 输入搜索词并按回车，可查找编号、文件、说话人、场景、原文、初稿和终稿。每页显示最多 200 条。
- 打开一条记录，编辑终稿，切换预览样本。终稿为空时预览原文。同一条记录会校验所有样本组合，缺失变量、超出样本预算、超框和锁定状态会阻止确认。
- `Ctrl+Enter` 确认本条并保留在内存。未确认的输入不能导出，切换记录或关闭时会提示。原有草稿、二稿和非文本记录受主清单保护。
- 占位符使用共享审计规则。可用 `placeholder_regex` 提供项目已验证的正则，仍严格保留 C0 与 DEL 控制字符和它们的先后顺序。预览仅展开 `{name}` 一类布局变量，项目确认的零宽等待标记可列入顶层 `inline_controls` 数组（如 `["<wait>"]`），其他标记按字面显示。软换行只用于预览。
- 画布按窗口字格绘制系统字体。预览从当前窗口起点检查单条记录，无法判断前序文本已占用多少空间。整屏排版、实际字库和 OP 仍分别执行轨迹检查、像素核对和重建检查。

每个窗口都可设置 `indent`，硬换行和软折行后的起点都是 `inset + indent`。重排保留原有 CR、LF 和 CRLF。`widths` 实测步进优先。若窗口指定 `encoding`（如 `cp932`），未登记字宽按单字节半格、双字节整格处理，编码失败时需要补充实测表。未指定时沿用 Unicode 东亚宽度估算。

## CSV 交换和发布

`--csv-layout minimal` 导入或导出五列 CSV，指纹随 `text.csv.identity.json` 保存。导入时必须连同配套文件一起提供。`--config` 读取 `options.text_csv_layout` 和 `context.layout_profile`，显式命令行参数优先。默认 `full`。


`--csv` 可导入与所选主清单匹配的完整、带指纹的 CSV 视图。文件和记录身份、
原文、译文指纹与锁定字段按 `text_manifest.import_view` 校验。可在导出目录的
`text.csv` 中继续改稿，再用同目录的 `text-manifest.json` 导入到另一个输出目录。

```powershell
python skills/build-pc98-text-toolchain/scripts/layout_editor.py --manifest work/edition/text-manifest.json --csv work/edition/text.csv --profile work/windows.json --out work/reviewed --export
```

按 `Ctrl+S` 或使用 `--export` 时，再次检查所有可编辑的非空终稿。输出采用独立目录，保留输入文件和已被外部修改的输出。当前窗口可重复导出未被外部修改的产物。

| 输出 | 用途 |
| --- | --- |
| `text-manifest.json` | 更新后的 v2 文本清单 |
| `text.csv`、`controls.json` | 新的带指纹 CSV 和独立控制记录 |
| `reviewed.json` | 所有可编辑、已填终稿的 ID 到译文映射，可作为 `build_targets` 的 `translations` 文件 |

锁定项、非编辑范围和未填终稿都不进入 `reviewed.json`。目标 ID 不一致时请在构建计划中显式填写 `records` 映射。输出只记录已有终稿和本次明确确认的修改，不生成独立语言审校证据。
