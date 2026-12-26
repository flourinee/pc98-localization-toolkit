# 工具验证

在源码仓库根目录使用已安装 `requirements-dev.txt` 的解释器。

```sh
python scripts/check_quality.py
python scripts/check.py --coverage --report .artifacts/checks/report.json
python scripts/run_example.py --out .artifacts/example
```

`tests/` 集中保存测试、合成项目与固定字体夹具。报告列出执行数、失败、错误和跳过数，另列编解码、字库和部署检查。测试覆盖清单迁移、结构引用、补译、审校、字体、磁盘扩容、NE、音频及源码包重建。部署目录保留工具自检，测试套件在源码仓库运行。

原生扩展的构建、差分和性能检查见 [C++26 说明](../../../docs/cpp-migration.md)。内置字库按[项目验收矩阵](../../build-pc98-fonts/references/embedded-fonts.md#验收与交付)核验。
