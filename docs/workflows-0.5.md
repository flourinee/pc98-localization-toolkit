# 0.5.0 按任务读取与增量构建

在源码根目录运行下列步骤。安装后用实际技能目录替换 skills，示例文件仍在源码库中。使用新的输出目录。下列命令只处理工具链的合成数据，不需要游戏、翻译模型或模拟器。

## 从既有 CSV 读取上下文

```sh
python scripts/run_example.py --out .artifacts/05/sample
python skills/translate-pc98-text/scripts/csv_context.py --csv .artifacts/05/sample/text.csv --manifest .artifacts/05/sample/text-manifest.initial.json --id line:2 --context-mode window --window-before 1 --window-after 1
```

示例的 CSV 从 text-manifest.initial.json 导出，必须与导出时的版本配对，不能用回写之后的清单替代。查看器沿用 CSV 列及场景，按主清单顺序读取；同一条语义组保持完整。单独的旧版上下文 CSV 可直接定位。五列视图须携带原有身份侧车和清单或补译批次。工具会读取整张表建索引；窗口限制回显与推理输入，不代表文件只读了几行。

翻译后端仍默认 agent。使用 local-openai 时，生成默认保留 full，可显式选择 scene 或 window。先用 `--preflight` 查看批次数和字符预算。预检不请求模型。阅读窗口、命中缓存或通过机器校验都不能单独证明已完成全文审读。见[读取模式与恢复规则](../skills/translate-pc98-text/references/csv-window.md)。

## 选择要看的日志和正文

```sh
python skills/build-pc98-text-toolchain/scripts/static_interpreter.py explore --spec examples/static-interpreter/op-spec.json --input examples/static-interpreter/SCENE.BIN --plan examples/production/routes.json --text-mode address --output .artifacts/05/routes.json --log-dir .artifacts/05/trace
python skills/pc98-runtime/report_view.py --log-dir .artifacts/05/trace
python skills/pc98-runtime/report_view.py --log-dir .artifacts/05/trace --view detail --channel events --kind text --route 0
```

run 和 explore 默认输出 original。placeholder 用 `<text>` 替代正文，address 显示流名和偏移；两者均在真实执行、溢出和角色样本检查后投影。投影视图不充当新的绘字输入，精简显示也不是对任意游戏元数据的隐私脱敏。保留真实逐字节审计，默认先看摘要，只有异常才展开记录。

[分类日志与五种视图](../skills/pc98-runtime/report-views.md) · [执行与路径](../skills/build-pc98-text-toolchain/references/state-exploration.md)

## 查看影响后再构建

```sh
python skills/pc98-runtime/plan_tools.py build --plan examples/production/plan.json --out .artifacts/05/before
python skills/pc98-runtime/plan_tools.py impact --plan examples/production/plan.json --baseline .artifacts/05/before --out .artifacts/05/impact.json --log-dir .artifacts/05/impact
python skills/pc98-runtime/report_view.py --log-dir .artifacts/05/impact --view detail --channel changes --id dos
python skills/pc98-runtime/plan_tools.py build --plan examples/production/plan.json --baseline .artifacts/05/before --out .artifacts/05/after
```

示例中未改译文，两份目标均可通过回读后复用。预览仅作参考。真实构建会重查旧目标身份、文件、映射与语义。未知输入保守重建，证据损坏须先修正。内容、指令位置和媒体证据需要分开判断，项目专用存档及外部映射须由对应适配器复核。

[批量登记文件](../skills/build-pc98-release/references/batch-registration.md) · [影响与回退](../skills/build-pc98-release/references/build-impact.md) · [配置一致性](shared-options.md)

## 谁负责核听

默认把录音交给人。工具可验证来源、分配工作单、记录未处理项并导出人工确认的映射。它不会自动播放或把声音发给模型。既有片段的核听笔记可复用，另一个分支的说话人和情境仍须单独确认。见[人工核听流程](../skills/rebuild-pc98-music/references/human-listening.md)。

## 升级与回退

- 沿用原 CSV、清单、CLI 及安装目录。已有完整输出的调用方不用添加新开关。命令行旧行为和技能说明中建议的摘要读取方式分别保持。
- 关闭局部模式时显式使用 full。去掉构建的 `--baseline` 可在独立目录做全量对照。省略 `--log-dir` 与 `--summary` 恢复旧命令行输出。
- [按需部署](skill-selection.md)中的安装预览说明直接选择、自动依赖、预计文件量和现有扩展处理。只试用独立计划时，含 pc98-runtime 的安装即可。