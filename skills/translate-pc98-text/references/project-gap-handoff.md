# 单个项目的未翻译项交接

新交接包含 translation_contract：正文／控制分离始终必需，控制在构建时合并，allow_localized_adaptation 保留 null／false／true 及开发者问题。未回答时先询问再翻译，导出本身可以先完成。允许调整时另交源／目标多对多映射、目标顺序、增补说明与控制计划；通用 CSV 仍保持固定 ID，实际重排及控制回写由项目适配器和相应静态验收处理。见[调整契约](translation-contract.md#localized-adaptation)。

每次 `translation_gaps.py export` 自动生成该批次的 HANDOFF.md，不需要另外开关。它从实际主清单、术语表、扫描结果和导出设置生成，包含来源指纹、适配器、覆盖数量、待处理与锁定项、回写字段、CSV 编辑规则、全文／术语阅读、审校要求、返回产物和回导步骤。

项目名称只是阅读标签，源身份仍由主清单和批次指纹确定。不同项目或批次的 CSV 不能混合。未提供名称时，以主清单文件名和源身份标识，不从目录名猜测游戏名称；未提供运行配置时，说明明确要求复用项目已有选择，不伪称已选择代理或跳过校对。

## 命令

在技能目录执行，或从仓库根给脚本补 skills/translate-pc98-text/ 前缀：

```sh
python scripts/translation_gaps.py export --manifest work/game/text-manifest.json --terminology work/game/terms.json --out-dir work/game/gaps-001 --project-name "游戏名称与版本" --handoff-notes work/game/handoff-notes.md
```

项目备注是可选的非空 UTF-8 文本文件，支持 BOM；它按原字节复制为 project-notes.md 并记录哈希。可写本项目版本、人物与语气证据、特殊称谓、范围账本位置、仍待确认事项、所选运行限制及返回要求；不要在备注中复制不允许交接的内容，也不要把推测写成已确认事实。

说明总会保留全量提取前置条件。缺少或过期的证据继续导致 blocked / full-source-extraction-incomplete；生成文件、恢复条目、主清单无缺项或补充备注都不能自动解除翻译阻塞。受限内容的范围取证与译文校对分别记录，见[分支范围审核](../../localize-game-text-two-pass/references/restricted-content-scope-review.md)。普通导出会生成全部已提供记录的全文快照，不能用它为已确认不可复制的记录制作交接；这类项目需自己的引用型适配器，并如实说明覆盖范围。

## 配置与总控复用

翻译和发行总控均支持 options.gap_project_name；项目索引可统一设置：

```json
"translation_options": {
  "gap_project_name": "游戏名称与版本"
}
```

若提供项目备注，在翻译模块配置中登记同一文件。例如配置位于 work/options/translate-pc98-text.json：

```json
"context": {
  "handoff_notes": "../game/handoff-notes.md"
}
```

命令仍显式传 --handoff-notes work/game/handoff-notes.md，并追加 --config work/options/project.json --confirmation work/options/confirmed.json。context 路径相对该技能配置文件，CLI 路径相对工作目录；两者须解析到同一文件。内容哈希进入确认快照，备注变化后应重新导出并核对变化，复用当前会话已明确的选择。

配置执行时，HANDOFF.md 记录目标语言、后端、子代理／跳过校对／动态检查选项、编码和字节预算等有关设置，不复制 API 密钥或模型端点。跳过校对时明确 draft-only/unreviewed；关闭子代理时不要求独立代理。项目名称可由总控传入，备注文件在翻译模块单独绑定。

## 输出与接收

每批包含 HANDOFF.md、translations.csv、batch.json、full-context.json 和 scan.json；提供备注时另含 project-notes.md。零条导出也生成说明，明确空批次及剩余阻塞／排除项，不宣称全游戏完成。

交接说明保留输入文件名与内容身份，不自动写入主执行者的绝对机器路径。接收方从本批次目录阅读文件；实际主清单、术语表、覆盖层和技能目录由主执行者按项目提供。说明中的回写命令使用显式占位路径，替换为本项目路径后执行，不能从交接文件推断可以写入其他项目。

默认 full 布局只编辑 CSV 的 translation、decision、comment，保留全部 ID 与冻结列。选择 text_csv_layout=minimal 时，CSV 仅有 id、offset 和三个译文阶段；只编辑三个阶段，采用决定与评论放在配套 decisions.json。HANDOFF.md 会随布局给出正确规则，见[五列 CSV](../../build-pc98-text-toolchain/references/minimal-csv.md)。返回同一批次 CSV（minimal 还需 decisions.json），以及实际产生的审校账本和引用的上下文证据。HANDOFF.md、scan.json 和可选项目备注由 batch.json 指纹绑定，不应就地修改；说明要求改变时重新导出。CSV 译文编辑不改变其允许的回导语义。

导入依旧先核对源、术语、覆盖层和接受行基线；--check 只读，import 只写 accept 行。交接说明不新增审批步骤，不执行翻译、不发送给任何外部接收方，也不自动修改主线。旧的 v1 批次没有 handoff 元数据仍可读取；需要新交接说明时从当前主线重新导出。
