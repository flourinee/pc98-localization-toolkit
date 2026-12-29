# 工具验证

在源码仓库根目录使用已安装 `requirements-dev.txt` 的解释器。

```sh
python scripts/check_quality.py
python scripts/check.py --coverage --report .artifacts/checks/report.json
python scripts/run_example.py --out .artifacts/example
```

`tests/` 集中保存测试、合成项目与固定字体夹具。报告列出执行数、失败、错误和跳过数，另列编解码、字库和部署检查。测试覆盖清单迁移、结构引用、补译、审校、字体、磁盘扩容、NE、音频及源码包重建。部署目录保留工具自检，测试套件在源码仓库运行。

原生扩展的构建、差分和性能检查见 [原生扩展说明](../../../docs/cpp-migration.md)。内置字库按[项目验收矩阵](../../build-pc98-fonts/references/embedded-fonts.md#验收与交付)核验。

## 0.4.0 覆盖率验收

`python scripts/check.py --require-full` 统计脚本、共享运行库、示例、测试与可选原生组件中的 Python 文件，检查行和分支缺口的整数计数。用 `--merge-coverage` 合并同版本的 SVN 实测和原生差分测试数据，完整流程见源码仓库 docs/development.md。对 C++ 核心、绑定和原生测试另跑 scripts/coverage_native.py，main 的反射需要带有 `<meta>` 的编译器和独立 CTest 验证。
