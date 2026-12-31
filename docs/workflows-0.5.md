# 小项目快速流程与 0.5.0 常用工作流

下方命令以仓库根目录为准；如果已通过 `scripts/install.py` 安装到技能目录，把 `skills` 替换为实际安装目录即可（自带的合成示例文件仍位于源码仓库中）。运行每一节时请指定独立的新输出目录，原始游戏镜像与文件始终保持只读。

## 小项目快速流程

如果目标游戏使用标准 PC-98 FAT12/16 磁盘镜像（HDI/FDI），并且已经有现成的脚本适配器（或操作码规格 `op-spec.json`），不需要先通读全部 14 个模块的文档，按下面 6 步即可走完提取、译校、字库生成和写回镜像：

1. **提取磁盘镜像中的游戏文件**（并顺手用 `--no-edit` 验证不改文件时能原样打包还原）：
   ```sh
   python skills/build-pc98-disk-toolchain/scripts/pc98_disk.py inspect --image orig/GAME.HDI --out work/disk-info.json
   python skills/build-pc98-disk-toolchain/scripts/pc98_disk.py extract --image orig/GAME.HDI --out-dir work/disk
   python skills/build-pc98-disk-toolchain/scripts/pc98_disk.py pack --image orig/GAME.HDI --workspace work/disk --out work/no-edit.hdi --no-edit
   ```
2. **导出文本主清单与可编辑 CSV**：
   ```sh
   python skills/build-pc98-text-toolchain/scripts/export_stream_records.py --adapter project/adapter.py --source-root work/disk/files --manifest work/text-manifest.json --csv work/text.csv --controls work/controls.json
   ```
3. **分离控制符、完成一遍翻译与独立校对（默认 `require_independent_review=true`），再还原控制符导回主清单**：
   ```sh
   python skills/translate-pc98-text/scripts/prepare_context.py --manifest work/text-manifest.json --out work/context.json
   python skills/translate-pc98-text/scripts/restore_text_structure.py --structure work/structures.json --reviewed-csv work/reviewed-plain.csv --out-dir work/restored
   python skills/build-pc98-text-toolchain/scripts/text_manifest.py import-csv --manifest work/text-manifest.json --csv work/restored/translations.csv --out work/text-manifest.json
   ```
4. **收集生效字符并生成无冲突的自定义点阵字库**：
   ```sh
   python skills/build-pc98-fonts/assets/common/fontmap_tool.py collect --csv work/restored/translations.csv --field translation_final --out work/required_chars.json
   python skills/build-pc98-fonts/assets/common/fontmap_tool.py build-map --chars work/required_chars.json --profile project/font-layout.json --out work/font-map.json
   python skills/build-pc98-fonts/scripts/build_wqy_interchange.py --map work/font-map.json --out-dir work/font
   ```
5. **重建脚本并执行操作码与译文静态校验**：
   ```sh
   python skills/build-pc98-text-toolchain/scripts/audit_ops.py --manifest work/text-manifest.json --source-root work/disk/files --rebuilt-root work/rebuilt --profile project/op-profile.json --report work/op-audit.json
   python skills/translate-pc98-text/scripts/audit_translation.py --manifest work/text-manifest.json --terminology project/terminology.json --ledger work/reviews.jsonl --map work/font-map.json --op-report work/op-audit.json --report work/translation-audit.json
   ```
6. **写回新磁盘镜像并进模拟器试玩**（文件增长需要重新分簇时开启 `--allocation resize-chain`，末尾 FAT 分区空间不够时配合 `--capacity grow-hdi`）：
   ```sh
   python skills/build-pc98-disk-toolchain/scripts/pc98_disk.py pack --image orig/GAME.HDI --workspace work/disk --out dist/GAME_CN.HDI --allocation resize-chain
   ```

还没有脚本解析器时先看 [`reverse-pc98-ida`](../skills/reverse-pc98-ida/SKILL.md) 与 [`static-interpreter.md`](../skills/build-pc98-text-toolchain/references/static-interpreter.md)；Windows 3.x（Win16 NE）游戏改走 [`build-pc98-ne-toolchain`](../skills/build-pc98-ne-toolchain/SKILL.md)；压缩封包与索引 CG 按需查阅 [`game-compression-codecs`](../skills/game-compression-codecs/SKILL.md) 和 [`rebuild-pc98-images`](../skills/rebuild-pc98-images/SKILL.md)。

## 从既有 CSV 按窗口读取上下文

以下命令使用工具链自带的合成数据，不需要游戏原盘、翻译模型或模拟器：

```sh
python scripts/run_example.py --out .artifacts/05/sample
python skills/translate-pc98-text/scripts/csv_context.py --csv .artifacts/05/sample/text.csv --manifest .artifacts/05/sample/text-manifest.initial.json --id line:2 --context-mode window --window-before 1 --window-after 1
```

示例中的 CSV 是从 `text-manifest.initial.json` 导出的，查询时必须与导出时那一份主清单配对（不要传导回修改之后的新清单）。工具沿用 CSV 的列与场景划分，按主清单顺序抽取前后窗口，同一语义组会保持完整；五列精简 CSV 需携带配套的身份指纹文件和主清单（或补译批次目录）。

翻译后端默认仍为 `agent`；切到 `local-openai` 时，上下文默认采用 `full`，也可按需改为 `scene` 或 `window`，正式请求前可先加 `--preflight` 预估批次数和字符开销（预检不会发出网络请求）。注意局部窗口查看或命中本地缓存都不等同于完成了全文通读，详见[滑动窗口读取说明](../skills/translate-pc98-text/references/csv-window.md)。

## 按需查看分类日志与精简轨迹

```sh
python skills/build-pc98-text-toolchain/scripts/static_interpreter.py explore --spec examples/static-interpreter/op-spec.json --input examples/static-interpreter/SCENE.BIN --plan examples/production/routes.json --text-mode address --output .artifacts/05/routes.json --log-dir .artifacts/05/trace
python skills/pc98-runtime/report_view.py --log-dir .artifacts/05/trace
python skills/pc98-runtime/report_view.py --log-dir .artifacts/05/trace --view detail --channel events --kind text --route 0
```

`run` 和 `explore` 默认输出完整原文（`original`）；`placeholder` 会把正文替换成 `<text>`，`address` 则显示流名称和偏移，两者都是在真实执行完排版越界和变量检查之后再做显示替换（不能反过来拿占位符视图当作整屏绘字检查的输入）。日常排查先看默认摘要，发现报错再按通道和 ID 展开明细。

[分类日志与五种视图](../skills/pc98-runtime/report-views.md) · [路径与状态遍历](../skills/build-pc98-text-toolchain/references/state-exploration.md)

## 先看改稿影响再增量构建

```sh
python skills/pc98-runtime/plan_tools.py build --plan examples/production/plan.json --out .artifacts/05/before
python skills/pc98-runtime/plan_tools.py impact --plan examples/production/plan.json --baseline .artifacts/05/before --out .artifacts/05/impact.json --log-dir .artifacts/05/impact
python skills/pc98-runtime/report_view.py --log-dir .artifacts/05/impact --view detail --channel changes --id dos
python skills/pc98-runtime/plan_tools.py build --plan examples/production/plan.json --baseline .artifacts/05/before --out .artifacts/05/after
```

上面两次构建之间未修改译文，因此两个目标在核对过旧输出文件与校验结果后均可直接复用。`impact` 只用来提前看影响范围；正式加 `--baseline` 增量构建时，工具仍会逐项复核旧输出的哈希、映射和字节完整性，遇到无法确认的改动自动回退为全量重建。

[批量产物登记](../skills/build-pc98-release/references/batch-registration.md) · [增量构建与回退规则](../skills/build-pc98-release/references/build-impact.md) · [共享选项一致性](shared-options.md)

## 音频与语音由人工核听

语音匹配默认分发给人工试听确认：工具负责校验音频文件哈希、生成待听工单、跟踪待办状态并导出经人工确认的绑定表，不会自动后台播放或把音频喂给模型。同一段录音在重复引用时可复用既有试听记录，但不同剧情分支下的说话人归属和语境仍需分别确认，详见[人工核听流程](../skills/rebuild-pc98-music/references/human-listening.md)。

## 兼容与回退提示

- 原有 CSV、主清单、命令行参数和安装目录结构全部保持兼容；不传 `--baseline` 即做干净全量构建，不传 `--log-dir` 与 `--summary` 即恢复原有的标准输出格式。
- 按任务裁剪安装体积见[按任务选择技能与裁剪下载](skill-selection.md)；只跑独立计划命令时，只要所装技能组合里包含 `pc98-runtime` 即可直接调用 `plan_tools.py`。

## Small-project fast path

For a standard PC-98 FAT12/16 disk image (HDI/FDI) with an existing script adapter:
1. Inspect and extract the disk image with `pc98_disk.py inspect` / `extract`, and run a `--no-edit` repack check on a read-only copy.
2. Export `text-manifest.json`, `text.csv`, and `controls.json` with `export_stream_records.py`.
3. Run `prepare_context.py`, complete one translation pass plus independent review (`require_independent_review=true` by default), reinsert inline controls via `restore_text_structure.py`, and merge back with `text_manifest.py import-csv`.
4. Collect effective characters and build a collision-free bitmap font via `fontmap_tool.py collect` / `build-map` and `build_wqy_interchange.py` (or `build_font_interchange.py`).
5. Rebuild the script binaries, then verify encoded bytes, jump targets, terminology, and review records with `audit_ops.py` and `audit_translation.py`.
6. Repack the rebuilt files into a new disk image with `pc98_disk.py pack` (`--allocation resize-chain`, plus `--capacity grow-hdi` when trailing FAT expansion is needed) and playtest in DOSBox-X or NP21/W.
