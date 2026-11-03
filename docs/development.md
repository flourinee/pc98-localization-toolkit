# Development and verification

Use Git commits for each completed change and the existing installer for deployment. The skill names, flat layout, CLI paths and manifest versions remain public compatibility boundaries. Implementations of text/project manifests, options, project history and OP audits now live in `skills/pc98-runtime/pc98_toolkit`; their historical scripts delegate to that package. Add `skills/pc98-runtime` to the Python search path once when using the package directly, and use a fresh interpreter for each different deployment.

## Local checks

Install `requirements-dev.txt` in an isolated Python 3.11+ environment, then run:

```sh
python scripts/check_quality.py
python scripts/check.py --coverage --report .artifacts/checks/report.json
python -m pip check
```

The static check covers fatal Python diagnostics in owned code. I/O, errors, public contracts and the adapter are strictly typed. All shared runtime bodies are type-checked; existing dynamic serialization/CLI signatures may remain unannotated. Public nested types are in `pc98_toolkit.contracts`; domain errors retain ValueError/RuntimeError compatibility. Ordinary operations trust these contracts; explicit loaders and validators establish them. Avoid defensive type/default guards inside core operations. Preserve real optional-field defaults and domain validation.

Required unittest suites emit structured counts and fail if zero tests execute, or if a test fails, errors or is skipped. Self-check commands remain separate. Manifest tests compare the published schemas with runtime shape validation; semantic coverage, hashes and references still require runtime checks beyond JSON schema.

With `--coverage`, branch coverage JSON and XML are written under the report directory's `coverage/` folder. Coverage measures shared runtime code imported by unittest runners; separately isolated OP worker processes and native game execution are not included in that number. The report is an initial baseline, not a claim of full branch or game coverage. Behavioral tests independently exercise worker isolation and failure recovery. CI retains these reports on Windows/Linux with Python 3.11/3.13.

## Dependency locks

The root `requirements.in` and `requirements-dev.in` describe direct toolkit requirements. `components/ida-mcp/requirements.in` describes the independent gateway environment. Their `.lock` files include transitive dependencies, environment markers and distribution SHA-256 values; the existing `.txt` entry points install those locks. Keep the toolkit and gateway in separate environments.

Regenerate locks with the pinned uv version installed by the development lock:

```sh
python scripts/lock_dependencies.py
```

Existing versions are retained when constraints permit. To intentionally update within the input constraints, use `--upgrade`, or edit explicit pins in the `.in` files first. `--component toolkit` and `--component ida-mcp` limit regeneration. The universal resolver targets Python 3.11+ and retains platform-specific dependencies; the CI matrix verifies Windows/Linux and Python 3.11/3.13. Review and commit both input and lock changes after tests pass.

Verify the independent component with:

```sh
python -m pip install --require-hashes -r components/ida-mcp/requirements.txt
python components/ida-mcp/run_offline_tests.py --report .artifacts/ida-mcp-check/report.json
python -m pip check
```

Source release construction requires committed tracked files, or an explicit hashed inventory for a tree without Git. See [release procedure](releasing.md). Release tests use disposable source snapshots; ordinary edits and deployments do not create persistent source archives.

check_quality.py also type-checks owned script groups and font asset code in separate invocations, preserving flat import names. Legacy dynamic function signatures are allowed, but their bodies and declared types are checked. JSON/profile extension data may remain dynamic at loaders; nested manifest, font-map and parsed CSV types describe established core inputs. CLI main functions present all uncaught implementation failures once, while expected domain checks and transaction cleanup retain their own responsibilities.
