# Development and verification

Use Git commits for each completed change and the existing installer for deployment. The skill names, flat layout, CLI paths and manifest versions remain public compatibility boundaries. Implementations of text/project manifests, options, project history and OP audits now live in `skills/pc98-runtime/pc98_toolkit`; their historical scripts delegate to that package. Add `skills/pc98-runtime` to the Python search path once when using the package directly, and use a fresh interpreter for each different deployment.

## Local checks

For a quick edit cycle, run `python scripts/check.py --tier fast`. One test interpreter runs the modules and classes selected in [fast_suite.py](../tests/fast_suite.py). These cover parsers, the VM, data contracts, text and binary transformations, and small local fixtures. Keep child processes, listening sockets and deployment checks out of this selection. Its report goes to `.artifacts/checks/fast/report.json`. The normal suite still discovers every `test_*.py` once. A regression test checks that the fast selection stays a nonempty subset without duplicate IDs.

Use `python scripts/check.py --tier integration` for all discovered tests, bundle validation, self-tests and a real temporary install, verification, example and uninstall. This includes the fast cases, CLI processes, filesystem workflows and local HTTP listeners. The explicit integration tier uses up to four test interpreters by default, capped at the logical CPU count. Use `--jobs 1` to reproduce a problem serially. The original `python scripts/check.py` keeps its single process for the suite and its original report location.

Each worker discovers the complete suite and runs its assigned modules in discovery order. Module and class fixtures stay in the same interpreter. The combined result checks for missing or repeated test IDs against every worker's discovery fingerprint. Worker logs and JSON results are under `logs/` beside the tier report. The combined `logs/unittests.json` records the executed IDs on success. Wall times in `elapsed_seconds` include process startup. Parallel workers overlap, so use the overall time for comparisons.

For full local acceptance, install `requirements-dev.txt` and the [native build prerequisites](cpp-migration.md) in a Python 3.11+ development environment. Commit tracked changes first. Run `python scripts/check.py --tier full` to collect coverage during integration and then run static checks, dependency checks, the standalone example, native build, CTest, differential and rollback checks, and source ZIP construction and verification. The build, install and release outputs use disposable directories. A checkout revision change during acceptance fails the run.

Use `.artifacts/checks/<tier>/report.json` or supply `--report` in a dedicated directory. Full acceptance produces Python coverage JSON and XML. The separate `--require-full` switch enforces exact coverage after any requested merges. For the Python checks without a native toolchain, the original commands remain available.

```sh
python scripts/check_quality.py
python scripts/check.py --coverage --report .artifacts/checks/report.json
python -m pip check
```

Ruff covers all owned Python code, including the native differential harness, example adapter and tests. The configured rules are `E9`, `E701`, `E702`, `F`, `I`, `B023`, `B904`, `B905`, `UP006`, `UP007` and `UP035`. The test import order in [tests/ruff.toml](../tests/ruff.toml) loads fixtures before the modules that depend on their flat paths. The optional Git submodule is outside the toolkit lint scope.

The quality runner also applies Ruff `C901` to option binding, verification commands and their regression tests. See [check_quality.py](../scripts/check_quality.py) for the module list. Extend this check as individual modules are refactored and tested.

Mypy runs in strict mode on every `pc98_toolkit` module. One additional mypy pass checks the flat tools, tests, adapter and differential harness together so that callers see the actual signatures. It rejects partial annotations, missing internal imports and untyped values returned by annotated functions. Fully typed modules are listed in pyproject.toml. The remaining tools allow unannotated functions and calls while still checking their bodies. Only named external libraries and the compiled extension have import exceptions. Public record types live in `pc98_toolkit.contracts`. Validate external data once at the loader and reuse the parsed records.

The unittest runner discovers tests under `tests/`. Structured counts must show at least one executed test and zero errors, failures and skips. Self-tests, deployment smoke checks and native differential checks have separate results.

With `--coverage`, JSON and XML under the report directory's `coverage/` folder include the shared runtime, flat scripts, examples, tests and optional native component's Python harness. Child Python interpreters are instrumented. `--require-full` additionally rejects any missing executable Python statement or source branch, using counts before rounding. The ordinary unit, self-test and deployment gates also apply. Type-only declarations and protocol stubs follow Coverage.py defaults.

## Full verification across environments

Use the same revision of every measured source. Run in a clean directory per revision. Archive the coverage data outside the output directory before another invocation. Do not combine reports across edits or different source trees. To exercise both sides of the SVN availability check, run on systems with and without `svn` and `svnadmin`. The additional database can be scoped to the SVN test and implementation. Run from the repository root and retain relative file names.

```sh
python -m coverage run --data-file .artifacts/svn -m unittest discover -s tests -p test_project_vcs.py
python -m coverage combine --data-file .artifacts/svn .artifacts
```

For a C++ branch, build and install the matching extension into an isolated skills directory as described in [the build guide](cpp-migration.md). Then exercise its actual Python differential harness. Use the corresponding SVN database from the other environment. Use a separate database per branch.

```sh
python -m coverage run --data-file .artifacts/bridge components/pc98-native/differential.py .artifacts/accelerated
python -m coverage combine --data-file .artifacts/bridge .artifacts
python scripts/check.py --require-full --merge-coverage .artifacts/bridge --merge-coverage .artifacts/svn
```

On the Python branch, omit the bridge run and its merge argument. A nonzero exit with all unit tests passing still requires inspection of `full_python_coverage` and `coverage/coverage.json`. Report missing lines and missing branches separately. Keep the C++ result separate from Python. Use `scripts/coverage_native.py` with the appropriate Clang/LLVM suffix to check the C++ source units, bindings and tests. On main, validate GCC reflection independently as described in the build guide. Unsupported compiler probes must not count as a successful reflection test.

## Configured CLI entry points

Use `ConfiguredParser` from `pc98_toolkit.options` or `pc98_options` for tools calling `configured_args`. It retains the actions returned by public argument and subparser registration. Bind configurable options directly on the parser or its subparser. The shared resolver lets argparse choose the command, applies temporary defaults, and restores the declarations even on a parse error. Repeated CLI flags replace configured lists. Only existing callers that supply a plain `argparse.ArgumentParser` need the compatibility lookup in `cli_options.py`. Keep execution policy in the tool, after the non-executing `--show-options` path.

## Dependency locks

The root `requirements.in` and `requirements-dev.in` describe toolkit dependencies. The corresponding lock files include transitive dependencies, environment markers and distribution SHA-256 values. The [upstream IDA-MCP submodule](ida-mcp.md) manages its own dependencies and tests.

Regenerate the native build lock with `python scripts/lock_dependencies.py --component native`. The tool uses the selected environment’s uv module or an executable on PATH. Keep the portable font source pins synchronized with the root requirements. The bundle validator checks both sets.

Regenerate locks with the pinned uv version installed by the development lock:

```sh
python scripts/lock_dependencies.py
```

Existing versions are retained when constraints permit. To intentionally update within the input constraints, use `--upgrade`, or edit explicit pins in the `.in` files first. Use `--component toolkit` or `--component native` to update one group. The universal resolver targets Python 3.11+ and retains platform-specific dependencies; the CI matrix verifies Windows/Linux and Python 3.11/3.13. Review and commit both input and lock changes after tests pass.

Source release construction requires committed tracked files, or an explicit hashed inventory for a tree without Git. See [release procedure](releasing.md). Release tests use disposable source snapshots; ordinary edits and deployments do not create persistent source archives.

## Maintenance decisions

Record changes to Ruff rules, mypy scope and CI enforcement in the same change as their regression evidence. Check the flat installation and both supported Python versions before changing compatibility requirements. Keep game project questionnaires focused on project choices.
