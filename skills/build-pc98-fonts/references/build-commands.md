# 常用命令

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

`build_wqy_interchange.py` 会按码表产出 v1 通用 1bpp 点阵文件、清单与预览图集。公开分发前请按[字体源码与许可发布说明](../../build-pc98-release/references/font-source-and-release.md)打包对应源码和许可证。

## 多字源构建与有效字符收集

涉及多套字体混用时请先读[多来源字体配置说明](multi-source-fonts.md)：用 `collect_effective_chars.py` 从文本主清单、带哈希校验的目标覆盖层以及补充的 UI／姓名／片尾文本中一次性收齐全部生效字符；仍沿用稳定码位分配算法，未翻译行里保留的原版字节会单独导出供保留槽位检查使用。

`build_font_interchange.py wqy-profile` 可生成默认文泉驿配置模板，`build` 子命令按多字源配置生成通用点阵，并逐字记录源字体哈希、字号、bearing、字宽步进（advance）与许可证信息（旧版 `build_wqy_interchange.py` 命令行保持兼容）。生成通用点阵后，仍需经过目标容器转换和实机画面核对才算完成。

## Win16 字体工具

针对 PC-98 Windows 3.x（Win16）项目，可用 `scripts/build_win16_ttf.py --manifest glyphs.json --masks glyphs.bin --family MyFont --out font.ttf` 把同一份 v2 点阵交换文件打包成同时带有 Unicode 与 Microsoft Shift-JIS 双 `cmap` 表的 TrueType 字体，发布前在目标 Windows 环境中核对 GDI 实际渲染效果与字体许可说明。
