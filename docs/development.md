# Development and verification

Use Git commits for each completed change and the existing installer for deployment. The skill names, flat layout, CLI paths and manifest versions remain public compatibility boundaries. Implementations of text/project manifests, options, project history and OP audits now live in `skills/pc98-runtime/pc98_toolkit`; their historical scripts delegate to that package. Add `skills/pc98-runtime` to the Python search path once when using the package directly, and use a fresh interpreter for each different deployment.

## Local checks

Install `requirements-dev.txt` in an isolated Python 3.11+ environment, then run:

```sh
python scripts/check_quality.py
python scripts/check.py --coverage --report .artifacts/checks/report.json
python -m pip check
```

Ruff covers all owned Python code, including the native differential harness, example adapter and tests. The configured rules are `E9`, `F`, `B023`, `B904`, `B905`, `UP006`, `UP007` and `UP035`. The optional Git submodule is outside the toolkit lint scope. Mypy runs in strict mode on every `pc98_toolkit` module. Separate runs check bodies in flat tools, tests, the adapter and the differential harness. Public record types live in `pc98_toolkit.contracts`. Validate external data once at the loader and reuse the parsed records.

The unittest runner discovers tests under `tests/`. Structured counts must show at least one executed test and zero errors, failures and skips. Self-tests, deployment smoke checks and native differential checks have separate results.

With `--coverage`, branch coverage JSON and XML are written under the report directory's `coverage/` folder. Coverage measures shared runtime code imported by unittest runners; native game execution is separate. CI retains these reports on Windows/Linux with Python 3.11/3.13.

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
