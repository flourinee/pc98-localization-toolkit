# 五列最小翻译 CSV

text_csv_layout=minimal 生成且只生成以下五列；full 保留完整视图，默认仍是 full：

| CSV 列 | 内容 |
|---|---|
| id | 不变的稳定 ID |
| offset | 不变的原始偏移量 |
| translation_draft | 一次完整翻译的提交文本 |
| translation_second | 历史兼容字段；仅存实际进行的额外翻译，现行流程不新增值 |
| translation_final | 最终采用文本 |

最小视图不包含原文、文件名、注释、状态或指纹列。它不是独立翻译材料；全文、术语和源身份仍从主清单、上下文及配套元数据取得。现行流程一次翻译后由校对逐项验收，最终文本保存必要修正后的采用值，也可以与提交译文相同。二次字段不自动复制初翻或校对结果，既有历史值保留；是否完成审校取决于匹配的真实证据。

主清单和正常回导视图保存恢复结构后的文本。翻译／语言校对使用另外生成的纯文本视图与结构侧录，正文校对后按[保存偏移回插](../../localize-game-text-two-pass/references/text-structure-roundtrip.md)，越界追加句末；然后才使用最小 CSV 导入。表中的原始 offset 仍是文件定位，不是句内回插偏移。

## 整份主清单视图

在文本技能目录执行：

```sh
python scripts/text_manifest.py export --manifest work/text-manifest.json --csv work/text.min.csv --controls work/controls.json --csv-layout minimal
python scripts/text_manifest.py import --manifest work/text-manifest.json --csv work/text.min.csv --out work/text-manifest.json --csv-layout minimal
```

导出同时产生 text.min.csv.identity.json，保存完整源身份、ID／偏移及导出时的译文指纹。回导必须保留此文件和全部导出 ID，只能编辑三个译文字段；改偏移、漏行、重复 ID、错项目、源或当前译文变化都会拒绝。未编辑时保留原数据，非编辑／锁定记录仍不可改。原游戏控制记录不通过 CSV 暴露为可编辑文字。

旧主清单缺少 translation_second 时按未填写处理，不制造第二遍成果。旧完整 CSV 在身份与基线吻合时仍可导入；重新导出会提供新字段。最终编码仍以 translation_final 为准，空终稿继续保留原字节且在漏译／完整性审计中报告，不把二次翻译偷偷当最终文本。

## 未翻译项批次

在翻译技能目录执行：

```sh
python scripts/translation_gaps.py export --manifest work/text-manifest.json --terminology work/terms.json --out-dir work/gaps --csv-layout minimal
python scripts/translation_gaps.py import --manifest work/text-manifest.json --terminology work/terms.json --batch work/gaps --csv work/returned/translations.csv --check
python scripts/translation_gaps.py import --manifest work/text-manifest.json --terminology work/terms.json --batch work/gaps --csv work/returned/translations.csv
```

translations.csv 仍只有五列。冻结身份、基线和源上下文位于 batch.json / full-context.json；采用决定及评论另放 decisions.json。只编辑 decisions.json 中各 ID 的 decision 和 comment，保留 batch_id 和完整 ID 集；默认全部 pending。返回 CSV 时把同批 decisions.json 放在同一目录（上例为 work/returned）。始终先阅读全文与术语，按所选审校范围完成实际审校后再标注 accept。

import 会读取批次格式，不需要另选布局；只有 accept 行回写三个译文字段，pending/skip 保持主线。任一接受行冲突或控制／占位符丢失，整批不写；同批同结果重入保持幂等。明确清空某个阶段字段只清空该阶段，不删除原始游戏字节。当前备注及范围信息不在五列中编辑。

本地模型保持相同五列输出，并生成配套 decisions.json；只填写 gap_target_field 选择的候选阶段，仍为 pending，不自动填满其余阶段或批准终稿。gap_target_field 支持 translation_draft、translation_second、translation_final。校对快照保留候选阶段信息，HANDOFF.md 按最小布局说明如何返回和回写。

## 配置与验证

文本、翻译和发行模块均支持 `options.text_csv_layout`；项目索引可通过 `translation_options.text_csv_layout` 统一选择。通过 `--config` 提供默认配置，命令行显式参数优先覆盖。

最小格式只减少 CSV 列数，保留全量提取前置条件、编码预算、OP 回放和控制符一致性检查；全文／术语阅读仅在明确选用时要求。配套身份文件和 decisions.json 是协议元数据，不是旧文件备份。启用项目版本管理时，各阶段修改由 Git／SVN 提交追踪。
