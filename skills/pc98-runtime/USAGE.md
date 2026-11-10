# PC-98 执行契约与配置

十个 PC-98 技能维护独立的配置和参数表，四个共享技能复用调用者的相关设置。执行者根据用户目标、当前项目和有效上游交接完成工作，自主安排常规参数、工具、阅读、批次与工作顺序。

## 三项强制要求

1. **开工询问关键契约。** 每个新任务开始业务工作前，集中询问用户主要关键契约项：目标交付、工作范围与输入基线，以及会影响结果的翻译／审校和运行方式。当前会话已经明确确认的项直接沿用，只补问缺项；常规实现参数由执行者自行决定。确认可留在会话中，不要求生成确认文件。
2. **翻译忠实可靠。** 交付保持源文事实、否定、数量、人物关系、语气和歧义，使用适用术语并覆盖约定范围。未解决的问题明确记录，不靠猜测补全。
3. **打包前静态通过。** 正式打包采用已经通过适用静态检查的当前候选产物。文本包含编码／OP／控制和指针语义；磁盘、图像、字库及源码包采用各自的格式、容量、覆盖和来源检查。检查绑定实际待打包输入，变化后重验受影响部分。未通过时继续修复，不产出声称可交付的正式包。

## 职责与交接

- 用户明确的任务范围、选择和关闭选项优先；会话中已有授权持续有效。默认值可用于常规决策，开工先确认关键契约；执行中仅补问无法从任务和项目推断、且会实质影响结果的问题。
- 上游负责建立输入与阶段结论，下游复用当前有效的交接。已接受结论无需在每层重新证明；源版本、适配器或相关内容变化，以及出现实际矛盾时，重新核验受影响部分。
- 交付包含实际产物、版本／来源、验证覆盖和未决事项。方法记录描述实际工作，未执行的检查保持未执行，不根据列值、模型返回或文件存在推断完成。
- 配置控制已授权任务中的操作范围；配置本身不增加任务授权。关闭动态验证、代理或可选资源构建时遵守选择。

全游戏原文完整提取是翻译的输入契约。文本模块负责源清单、原文索引和覆盖结论；翻译与总控引用其有效交接。结论缺失、过期或有缺口时继续相关提取工作，见[完整提取契约](../build-pc98-text-toolchain/references/full-extraction-gate.md)。原始输入保全、控制语义、稳定码表、容量和最终产物验证仍属于各模块的产物契约。

## 八项运行开关

`run_options` 中的八项布尔开关与一个字库模式枚举如下。默认值是可直接采用的起点，具体动作仍由任务范围决定。

| 配置键 | 默认值 | 含义 |
|---|---|---|
| `build_both_emulator_fonts` | false | 构建 NP2 与 DOSBox-X 两份字库；否则使用项目目标 |
| `translation_subagents` | true | 允许按需使用翻译／校对子代理；false 由主执行者工作 |
| `skip_second_pass_and_review` | false | true 只交付初翻与静态检查，语义审校保持未执行 |
| `allow_runtime_checks` | true | 允许任务范围内的动态验证；false 只做静态检查或复用已有证据 |
| `build_music` | false | 将音乐重建纳入任务 |
| `extract_cg` | false | 将 CG 导出纳入任务 |
| `build_hdi_image` | false | 将 HDI 模板、构建及读回验证纳入发行 |
| `enable_project_vcs` | false | 使用项目 Git/SVN 管理文件版本 |
| `font_deployment` | emulator | emulator 或 embedded；embedded 与双模拟器字库互斥 |

关闭音乐／CG 构建仍可检查已有产物。静态验证不因关闭运行检查或跳过审校而取消。`embedded` 的资源、加载和取字接口见[内置字库契约](../build-pc98-fonts/references/embedded-fonts.md)。工程版本管理见[项目 VCS](../build-pc98-release/references/project-version-control.md)。

## 正文分离与开发者选择

所有翻译先由项目适配器分离正文与控制符，仅把分离后的正文交给翻译；控制字节、参数、位置和变量绑定留在结构层，构建时依据映射合并。控制的显示效果可作为只读上下文，分离不等于删除，通用工具不猜测未知控制语法。

翻译前向开发者（项目负责人）明确询问：是否允许在准确反映原意的基础上调整文本出现顺序、语序，补充符合语境的俚语或短注释，并相应调整控制符，即使原文与译文不再逐条对应？复用当前项目／范围已明确的回答。

`translation_options.allow_localized_adaptation` 和文本、翻译、发行模块的同名选项采用 null / false / true，默认 null。null 表示尚未选择，不能作为拒绝或许可；false 保持来源对应与呈现／控制语义，true 允许准确可靠的本地化调整。执行计划的 translation_contract 和批次交接保留这个区别；配置化 draft／polish 在 null 时提示先询问，准备、导出和只读审计可继续。

此选项不提供通用结构编辑能力。实际重排、拆分合并和控制改写由项目适配器按源／目标映射及控制变更计划实现，并接入与该计划对应的静态验收；通用 CSV 和 OP 工具继续执行原有固定对应契约。见[分离接口](../build-pc98-text-toolchain/references/extractor-packer-contract.md#text-and-control-separation)和[调整交接](../translate-pc98-text/references/translation-contract.md#localized-adaptation)。

## 质量与可选方法

审校完成依据当前原文与译文指纹、交付范围覆盖、质量结论和未决事项。执行者选择适当上下文与复核方法；`translation_subagents=true` 仅开放一种执行方式。

`translation_options` 可统一设置以下布尔项，默认均为 false：

| 配置键 | 明确启用后的要求 |
|---|---|
| `require_two_pass` | 记录真实完成的两遍翻译／复核 |
| `require_independent_review` | 实际审阅者与翻译者不同 |
| `require_full_read` | 完整源文与术语表的阅读记录绑定当前上下文 |

用户明确要求相应方法时，执行者设置对应选项。它们与 `skip_second_pass_and_review=true` 冲突。记录中的独立性、两遍和全文阅读信息仍可单独检查；缺少未选方法的记录不降低已完成的质量覆盖。配置化新项目仅在选用两遍时加入 polish 阶段；旧项目图保持原约定，需要改变时显式更新图。

## 创建与使用配置

以下命令在仓库根目录运行；部署后将 skills 替换为安装目录。

```sh
python skills/pc98-runtime/pc98_options.py init --out-dir work/options
python skills/pc98-runtime/pc98_options.py init --skill rebuild-pc98-images --out-dir work/image-options
python skills/pc98-runtime/pc98_options.py show --config work/options/project.json
python skills/rebuild-pc98-images/scripts/indexed_compare.py before.png after.png --out-dir work/comparison --config work/image-options/project.json
```

init 写入新目录，产生独立技能配置和项目索引。仅在项目中修改配置，安装模板是部署资源。工具的 `--show-options` 预览实际调用后退出，不创建业务产物；它需要该调用的输入／输出参数，单独查看配置使用 show。

配置解析负责格式、键名、类型、枚举和范围检查，支持 UTF-8 BOM 并拒绝重复 JSON 键。路径相对各技能配置文件解析；CLI 产物路径相对当前工作目录。覆盖层数组保留顺序，不执行字符串插值。

## 可选选择快照

普通执行、inherit 和 check-action 可不传 `--confirmation`。显式传入时验证配置、上下文和目录定义是否与记录一致；不匹配时更新记录或在新的明确调用中不使用该快照。不会自动写入用户选择声明。

```sh
python skills/pc98-runtime/pc98_options.py confirm --config work/options/project.json --confirmation work/options/confirmed.json --decision "引用已有的真实用户选择"
python skills/pc98-runtime/pc98_options.py verify --config work/options/project.json --confirmation work/options/confirmed.json
```

confirm 只创建新记录；verify 保持只读且要求记录。二者保留原格式。快照用于固定选择，并非执行授权。更改一个模块的参数或上下文只使相关模块的旧记录失效。未使用记录的交接不含 decision，不伪造确认。

## 优先级、计划与兼容

优先级为参数表默认值 → 技能配置 options → 项目索引中明确的 run_options／translation_options。实际 plan/profile 的明确值按各工具契约覆盖对应默认值，context 绑定其路径和指纹。显式 CLI 与配置绑定值冲突时拒绝，修改配置即可；配置没有绑定的输入输出参数仍由 CLI 提供。

旧 CLI、Python 入口和数据版本保持可用。Python 运算接口接收符合其契约的数据；加载、解析和显式验证接口承担检查职责。内部编程错误传播到 CLI／worker 顶层统一报告；文件事务先清理或回滚。

## 翻译后端与补译配置

translation_options 同时承载 translation_backend、目标语言、本地模型及预算、补译目标和 text_csv_layout。agent 使用当前执行者，local-openai 使用项目指定的本地兼容服务。服务响应是候选；最终审校以当前交付文本为准。全量上下文请求属于现有本地后端的输入格式，相关预算见[本地模型用法](../translate-pc98-text/references/gap-exchange-and-local-model.md)。

最小 CSV 为 id、offset、translation_draft、translation_second、translation_final；源身份和采用决定由配套文件保留。列有值不证明执行过相应方法。导入仍核对源、术语、覆盖层和当前行基线后原子写回。OP 静态报告绑定最终消费者字节流，完整性要求与所选审校方法独立。

## 四个共享技能继承

```sh
python skills/pc98-runtime/pc98_options.py inherit --config work/options/project.json --skill translate-pc98-text --shared localize-game-text-two-pass
python skills/pc98-runtime/pc98_options.py check-action --config work/options/project.json --skill debug-pc98-dosbox-x --action runtime-check
```

inherit 返回相关设置、上下文及其指纹；可选传入确认记录。Python 调用保持 `inherit(entries, receipt_path, skill, shared)`，receipt_path=None 表示无快照交接。共享技能独立用于其他平台时采用当地任务契约，不要求 PC-98 配置。

## 按技能查阅

- [build-pc98-disk-toolchain](../build-pc98-disk-toolchain/references/options.md)
- [build-pc98-fonts](../build-pc98-fonts/references/options.md)
- [build-pc98-ne-toolchain](../build-pc98-ne-toolchain/references/options.md)
- [build-pc98-release](../build-pc98-release/references/options.md)
- [build-pc98-text-toolchain](../build-pc98-text-toolchain/references/options.md)
- [debug-pc98-dosbox-x](../debug-pc98-dosbox-x/references/options.md)
- [rebuild-pc98-images](../rebuild-pc98-images/references/options.md)
- [rebuild-pc98-music](../rebuild-pc98-music/references/options.md)
- [reverse-pc98-ida](../reverse-pc98-ida/references/options.md)
- [translate-pc98-text](../translate-pc98-text/references/options.md)
