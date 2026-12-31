# 如何判断一步工作已经完成

项目初始化时用 `--evidence-policy strict` 或 `--evidence-policy trust-ai`。已有 v2 工程可以在项目清单的 `project.evidence_policy` 中明确选择，缺省为 strict。改完先运行 `project_manifest.py verify --manifest work/project.json`。只读检查会列出需要补证的阶段。切换选项不会替你改阶段状态。

- **strict** 在登记完成和复查时都读证据。例子见仓库中的 `scripts/run_example.py`。
- **trust-ai** 跳过新增的阶段检查。仍要登记证据文件，依赖、哈希、原有 OP 检查、写回冲突保护照常生效。结果中的 `stage_checks_skipped` 列出未逐项核验的阶段。不用补写 AI 说明。
- 独立审校由 `require_independent_review` 单独控制。跳过校对、允许自校、采用 trust-ai 是三个不同的选择。信任模式不会自动打开其中任何一项。

## 严格模式需要哪些文件

下表中的名称是登记文件用的角色。写入阶段时，每个直接证据各传一次 `--evidence`。报告用到的文件登记为它的 `--source`。工具会自动检查上游版本。

| 阶段 | 直接证据和内容 |
|---|---|
| baseline | 原始文件 baseline、original_disk、original_executable 或 source_inventory |
| unpack、engine_spec | 分别交 unpacked_executable、engine_spec |
| extract | source_inventory、source_text_manifest、extraction_coverage，详见下文 |
| terminology | terminology，使用现有术语表格式，批准的译名不能冲突 |
| translate、polish | text_manifest，分别检查初稿、用户另选的第二遍译文。无后续校对和查漏时也检查终稿 |
| review | text_manifest、terminology、review_ledger。重查每条终稿指纹、质量结论、术语和所选的独立审校、全文阅读要求 |
| translation_gaps | text_manifest 和 translation_gaps。后者为 scan 的 JSON 报告。保留疑似漏译时，向报告添加 decisions 对象，用 ID 对应原因 |
| font | font、font_map、font_report，分别对应 glyphs.bin、码表、glyphs.json。也支持下文的项目自有格式 |
| pack、parser_verify、op_verify | op_static_report。沿用最终字节检查，报告中的覆盖层必须与项目一致 |
| playtest、native_verify、release 和其他内置资源阶段 | 各自的阶段报告，见下文 |

有覆盖层时按应用顺序登记为 `override:0`、`override:1` 等，并在使用 text_manifest 的翻译阶段一并传入。自定义阶段沿用原来的依赖和证据规则，不能只拿 OP 报告代替自己的证据。

登记 engine_spec 时选 OP 报告实际使用的规格文件或适配器。最终打包文件用 pack 登记。多脚本封包要通过来源关联每条重建流，可以登记成打包输入，也可以登记成从 pack 解出的读回文件。HDI 和交付文件同样要关联实际构建的版本。相同文件可直接用一致的哈希核对。

## 证明原文提取范围

先把原始脚本逐个登记。source_inventory 形如 `{"format":"pc98-source-inventory-v1","streams":{"A.BIN":"original_a"}}`，用所有原始脚本角色作来源。source_text_manifest 使用冻结的原文主清单。

extraction_coverage 的来源至少包含 source_inventory、source_text_manifest、engine_spec。由游戏适配器写出以下内容。示例中的省略号要换成真实的小写 SHA-256。

```json
{
  "format": "pc98-extraction-coverage-v1",
  "ok": true,
  "inputs": {"source_inventory":"…","source_text_manifest":"…","engine_spec":"…"},
  "unresolved": [],
  "roundtrip_sha256": {"A.BIN":"…"},
  "non_text": {}
}
```

roundtrip_sha256 来自实际无编辑重建。每段 unknown 都要在 non_text 中按记录 ID 说明为何不含文本。工具会对照原件检查全套文件。目录外遗漏的脚本、菜单图片等仍需按游戏逐一盘点。

## 游戏自有格式与实测结果

以 playtest 为例，先登记 playtest_plan，内容如 `{"开场":"出现菜单","读档":"第二章教室"}`。将 playtest_report 的来源设为 playtest_plan 和实际运行的 pack。每个计划项都要写出观察到的结果，缺一项或与预期不同都会停下。

```json
{
  "format":"pc98-stage-checks-v1", "stage":"playtest", "ok":true,
  "inputs":{"playtest_plan":"…","pack":"…"},
  "executed":true, "environment":"模拟器名称及版本", "exit_code":0,
  "observed":{"开场":"出现菜单","读档":"第二章教室"}
}
```

其他阶段同样使用 `阶段名_plan` 和 `阶段名_report`。inputs 逐个列出报告所有来源及哈希。playtest 和 native_verify 要提供真实运行环境、执行标记和退出码。静态检查省略这三项。报告只能证明所记录的路线，不能鉴定填写者身份。

- 试玩 HDI 时使用 hdi_build，图像工作流使用 image_rebuild。release 使用实际交付文件 deliverable。
- font_verify、audio_verify、cg_verify、image_verify、native_verify、disk_verify、hdi_verify 分别检查 font、music_rebuild、cg_extract、image_rebuild、image_rebuild、disk_pack、hdi_build。
- 其他内置资源阶段使用与阶段同名的产物角色，如 font_np2。计划中写明本次要核对的字码、文件或场景等具体对象。
