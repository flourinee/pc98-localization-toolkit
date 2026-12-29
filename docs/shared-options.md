# 共享配置的一致性检查

从源码根目录运行 `python scripts/validate.py`。校验器使用当前检查目录里的
[项目选项表](../skills/pc98-runtime/pc98_toolkit/project_options.json)、
[运行库配置解析器](../skills/pc98-runtime/pc98_toolkit/options.py)和每个
PC-98 技能的 `config/options.json`、`config/defaults.json`。检查不改写项目或部署目录。

| 范围 | 检查内容 |
|---|---|
| 项目键名 | 与解析器公开的运行和翻译选项一致，每个项目键至少在一个技能目录声明 |
| 项目与技能同一共享键 | 比较类型、默认值、可空性、路径解释、枚举成员、最小值及最大值 |
| 枚举 | 允许展示顺序不同，拒绝空枚举、重复成员和无效成员 |
| 技能默认配置 | 与该技能选项表的默认值逐项一致，保留 JSON 类型，区分 1 与 true |

项目级字段的说明和使用位置可以依技能调整。未在项目选项表登记的字段仍由各技能单独负责。
例如 DOS 磁盘的 `allocation_policy` 选择簇链策略，Win16 的同名字段选择资源分配方式。
调试截图和图像重建的 `png_compress_level` 也可以有不同的默认值。

新增共享键时，先在解析器与项目选项表明确用途、类型和范围，再只给会用到它的技能增加
选项定义、默认值与命令绑定。遇到 `differs from project catalog` 时按技能名、字段名
和报告中的约束定位差异。若两处语义本来就不同，应将模块专属概念独立命名并提供迁移说明。

```sh
python -m unittest discover -s tests -p test_shared_options.py
python -m unittest discover -s tests -p test_run_options.py
python scripts/validate.py
```

配置优先级和使用示例见[运行选项](run-options.md)。本项检查仅作用于随仓库发布的声明，
不会以某个用户的本地选项覆盖默认设置。
