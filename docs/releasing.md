# Release procedure

Git commits and version tags are the source-history record. Each GitHub Release automatically offers `Source code (zip)` and `Source code (tar.gz)` for its tag; a separately uploaded source ZIP is optional. Record the tag and commit in the release notes. Runnable assets still need their required scripts, resources, dependency instructions and licenses; binary distributions must meet the corresponding-source requirements of the applicable GPL licenses.

## Publish a version

1. Update VERSION, toolkit.json and CHANGELOG.md together.
2. Install requirements-dev.txt in a clean environment.
3. Run python scripts/check.py. Required font fixtures must not be missing or skipped.
4. Run python scripts/run_example.py with a new output directory.
5. Review the tracked files and third_party.json, commit the source, and create the intended Git tag.
6. If distributing a custom source ZIP, complete the optional archive workflow below from that tagged checkout before publishing.
7. Push the release commit and tag to GitHub, publish the release notes, and attach any prepared assets. Attach the custom ZIP and SHA256SUMS only when you chose to build them.

## Optional reproducible source ZIP

Source archives include `.gitmodules` and record submodule commits in `SOURCE_MANIFEST.json` under `gitlinks`. They omit the source trees of [IDA-MCP](ida-mcp.md) and [GARbro](../skills/rebuild-pc98-images/references/garbro.md) even after initialization.

From a Git checkout, release collection uses only tracked files and requires all tracked changes to be committed. Untracked files are never release inputs. `SOURCE_MANIFEST.json` records the source commit as well as each member's size and SHA-256. Build output does not make a dirty checkout eligible for release.

Without Git, rebuilding a custom source ZIP requires its existing `SOURCE_MANIFEST.json`, or an explicit `--source-manifest FILE` with the same `pc98-toolkit-source-v1` format and hashed `files` inventory. The builder verifies every listed input and rejects changed, missing, duplicate or unsafe paths. GitHub automatic archives remain usable by the validator, installer and examples; to create a custom ZIP from one, provide a reviewed inventory or use the corresponding Git checkout.

Use this workflow for offline delivery, a per-file manifest and separate checksums, or release-tool verification. Routine edits, skill installation and version recovery use Git and do not require a source archive.

1. Build two archives into separate directories and compare their SHA-256 values.
2. Build and verify the final ZIP.
3. Extract it into a path containing spaces/non-ASCII characters, then run its checks, example and installer with a new target.

```sh
python scripts/build_release.py --out .artifacts/release-a
python scripts/build_release.py --out .artifacts/release-b
python scripts/build_release.py --out dist
python scripts/build_release.py --verify-dir dist
```

build_release.py accepts only the public source layout, validates skill metadata/links and third-party hashes, excludes development outputs, and creates a SOURCE_MANIFEST.json listing every source member. The external SHA256SUMS identifies the finished ZIP. Stored ZIP members, fixed order, timestamps and permissions make archives independent of zlib version.

GitHub's automatic source archives do not contain these extra manifests and cannot be checked with build_release.py --verify. Extract them and use scripts/validate.py or scripts/check.py to validate the source tree instead.

CI runs the same checks on Windows/Linux, checks repeated archive builds and uploads build artifacts. The workflow uses read-only repository permissions and does not create a GitHub release or push commits automatically.

The README links to the public upstream repository. For a fork, configure your own remote and update the repository/release links as needed. Local preparation does not require publishing to GitHub.

Do not commit config.local.json, .env, virtual environments, local backups, IDBs, game inputs or run outputs. Licensed fonts and the original synthetic binary fixture are deliberate source inputs; their provenance is documented.

Native IDA/emulator/game validation remains a separate project activity. Public CI does not include proprietary native applications or real game data.
